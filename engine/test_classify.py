"""Run from the repo root: python -m unittest engine.test_classify"""
import json
import tempfile
import unittest
from pathlib import Path

import yaml

from engine import classify as c

# Fixed copy, so that these tests do not depend on irc_table.json.
TABLE = {
    "rows": [{"speed_kmph": v, "ssd_m": s, "osd_m": o} for v, s, o in
             ((40, 45, 165), (50, 60, 235), (60, 80, 300), (80, 130, 470), (100, 180, 640))],
    "source": "test", "values_verified": False,
}
LINE_LIMITS = [{"max_speed_kmph": v, "sight_m": s} for v, s in ((50, 75), (65, 120), (80, 170), (float("inf"), 240))]
CFG = {"design_speed_kmph": 80, "segment_length_m": 100,
       "eye_height_m": 1.2, "object_height_m": 1.2, "lateral_clearance_m": 5, "line_limits": LINE_LIMITS}


def road(length, step=10, **changes):
    """A straight flat road. `changes` maps a field to a function of chainage."""
    points = []
    for s in range(0, length + 1, step):
        p = {"chainage_m": s, "lat": 9.0, "lon": 77.0 + s / 110_000, "grade_pct": 0, "curve_radius_m": 9999,
             "vertical_sd_m": 1000, "horizontal_sd_m": 1000, "elev_quality": 0.5}
        p.update({k: f(s) for k, f in changes.items()})
        points.append(p)
    return points


class Rules(unittest.TestCase):
    def test_table_rows_and_interpolation(self):
        self.assertEqual(c.required_distances(TABLE, 40), (45, 165))
        self.assertEqual(c.required_distances(TABLE, 80), (130, 470))
        self.assertEqual(c.required_distances(TABLE, 100), (180, 640))
        self.assertEqual(c.required_distances(TABLE, 70), (105, 385))
        self.assertEqual(c.required_distances(TABLE, 45), (52.5, 200))
        for speed in (39, 101):
            with self.assertRaises(ValueError):
                c.required_distances(TABLE, speed)

    def test_status_boundaries(self):
        for available, expected in ((129, "ssd_deficit"), (130, "no_overtaking"),
                                    (469, "no_overtaking"), (470, "overtake_ok")):
            self.assertEqual(c.status_for(available, 130, 470), expected)

    def test_advisory_speed(self):
        for available, expected in ((500, 100), (180, 100), (179, 95), (130, 80), (129, 75), (80, 60),
                                    (79, 55), (45, 40), (44, 35), (30, 25), (0, 5)):
            self.assertEqual(c.advisory_speed(TABLE, available), expected, available)

    def test_bad_tables_are_refused(self):
        def swapped(t): t["rows"].reverse()
        def osd_too_small(t): t["rows"][0]["osd_m"] = 40
        def text_flag(t): t["values_verified"] = "false"
        for spoil in (swapped, osd_too_small, text_flag):
            table = json.loads(json.dumps(TABLE))
            spoil(table)
            with tempfile.TemporaryDirectory() as d, self.assertRaises(ValueError):
                path = Path(d) / "t.json"
                path.write_text(json.dumps(table))
                c.load_table(path)

    def test_shared_table_file_loads(self):
        c.load_table()


class Routes(unittest.TestCase):
    def run_route(self, points, table=TABLE, **cfg):
        with tempfile.TemporaryDirectory() as d:
            segments, summary = c.classify_route(points, "TEST1", "Test road", CFG | cfg, table, d)
            self.assertEqual(json.loads((Path(d) / "TEST1_segments.geojson").read_text(encoding="utf-8")), segments)
            self.assertEqual(json.loads((Path(d) / "TEST1_summary.json").read_text(encoding="utf-8")), summary)
        return [f["properties"] for f in segments["features"]], summary

    def test_straight_flat_road_is_green(self):
        props, summary = self.run_route(road(1000))
        self.assertEqual([p["status"] for p in props], ["overtake_ok"] * 10)
        self.assertEqual(summary["pct_no_overtaking"], 0)

    def test_sharp_curve_is_red_with_chevrons(self):
        props, summary = self.run_route(road(1000, horizontal_sd_m=lambda s: 49.9 if 420 <= s <= 580 else 1000))
        self.assertEqual([i for i, p in enumerate(props) if p["status"] == "ssd_deficit"], [4, 5])
        self.assertEqual(props[4]["available_sd_m"], 49)
        self.assertEqual(props[4]["advisory_speed_kmph"], 40)
        self.assertIn("Chevrons", props[4]["recommendation"])
        self.assertEqual((summary["pct_no_overtaking"], summary["n_ssd_deficit_spots"]), (20, 1))

    def test_blind_crest_has_no_chevrons(self):
        props, _ = self.run_route(road(300, vertical_sd_m=lambda s: 90 if s == 150 else 1000))
        self.assertEqual([p["status"] for p in props], ["overtake_ok", "ssd_deficit", "overtake_ok"])
        self.assertNotIn("Chevrons", props[1]["recommendation"])

    def test_line_is_advised_only_below_its_own_limit(self):
        for speed, limit in ((50, 75), (51, 120), (65, 120), (66, 170), (80, 170), (81, 240)):
            self.assertEqual(c.line_limit(CFG, speed), limit)
        sign_only, both = (self.run_route(road(100, horizontal_sd_m=lambda s: sd))[0][0] for sd in (170, 169))
        self.assertEqual({p["status"] for p in (sign_only, both)}, {"no_overtaking"})
        self.assertEqual(sign_only["recommendation"], "No Overtaking sign")
        self.assertEqual(both["recommendation"], "Continuous no-overtaking centre line + No Overtaking sign")

    def test_every_red_segment_gets_the_line(self):
        # In both shipped files, so that a change to either one is caught.
        cfg = yaml.safe_load((c.ROOT / "engine" / "config.yaml").read_text(encoding="utf-8"))
        for speed in range(40, 101):
            self.assertLessEqual(c.required_distances(c.load_table(), speed)[0], c.line_limit(cfg, speed), speed)

    def test_design_speed_changes_the_result(self):
        points = road(300, vertical_sd_m=lambda s: 350)
        self.assertEqual(self.run_route(points)[0][0]["status"], "no_overtaking")
        self.assertEqual(self.run_route(points, design_speed_kmph=60)[0][0]["status"], "overtake_ok")

    def test_leftover_length(self):
        ends = lambda n: [p["chainage_end_m"] for p in self.run_route(road(n))[0]]
        self.assertEqual(ends(230), [100, 230])
        self.assertEqual(ends(270), [100, 200, 270])
        self.assertEqual(ends(30), [30])

    def test_unverified_values_are_declared(self):
        declared = lambda t: any("not yet verified" in x for x in self.run_route(road(200), t)[1]["limitations"])
        self.assertTrue(declared(TABLE))
        self.assertFalse(declared(TABLE | {"values_verified": True}))

    def test_validation_note_comes_from_the_route(self):
        checked = lambda **cfg: self.run_route(road(200), **cfg)[1]["validation"]
        self.assertEqual(checked()["notes"], "Not validated yet")
        self.assertEqual(checked(route={"validation_note": "Looked at"}),
                         {"segments_checked": 0, "matches": 0, "notes": "Looked at"})

    def test_missing_sight_value_stops_the_run(self):
        with self.assertRaises(ValueError):
            self.run_route(road(200, vertical_sd_m=lambda s: float("nan") if s == 50 else 500))


if __name__ == "__main__":
    unittest.main()
