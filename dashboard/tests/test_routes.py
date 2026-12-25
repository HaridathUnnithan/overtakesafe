"""Run from the repo root: python -m unittest discover dashboard/tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import alerts  # noqa: E402
import routes  # noqa: E402


def write_route(folder, statuses=("overtake_ok", "no_overtaking", "no_overtaking", "ssd_deficit"),
                pct=75.0, **overrides):
    features = [{
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": [[76 + i / 1000, 9], [76 + (i + 1) / 1000, 9]]},
        "properties": {
            "seg_id": f"T_{i}", "chainage_start_m": i * 100, "chainage_end_m": (i + 1) * 100,
            "design_speed_kmph": 80, "vertical_sd_m": 350, "horizontal_sd_m": 210, "available_sd_m": 210,
            "required_osd_m": 470, "required_ssd_m": 120, "curve_radius_m": None, "grade_pct": 4.5,
            "status": status, "advisory_speed_kmph": None, "recommendation": "x", "confidence": "low",
        } | overrides} for i, status in enumerate(statuses)]
    summary = {"route_id": "T", "route_name": "Test", "length_km": len(statuses) / 10,
               "pct_no_overtaking": pct, "n_ssd_deficit_spots": 1, "n_advisory_speed_spots": 0}
    path = Path(folder) / "T_summary.json"
    path.write_text(json.dumps(summary), encoding="utf-8")
    routes.segments_path(path).write_text(
        json.dumps({"type": "FeatureCollection", "features": features[::-1]}), encoding="utf-8")
    return path


class RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_loads_in_chainage_order_and_joins_stretches(self):
        route = routes.load_route(write_route(self.dir))
        self.assertEqual(route.segments["seg_id"].tolist(), ["T_0", "T_1", "T_2", "T_3"])
        self.assertEqual(routes.status_runs(route)["end_m"].tolist(), [100, 300, 400])
        self.assertEqual(routes.status_breakdown(route)["pct"].tolist(), [25, 50, 25])
        self.assertEqual(route.warnings, [])

    def test_accepts_either_meaning_of_pct_and_flags_a_mismatch(self):
        self.assertIn("red", routes.pct_meaning(routes.load_route(write_route(self.dir, pct=75))))
        self.assertIn("only", routes.pct_meaning(routes.load_route(write_route(self.dir, pct=50))))
        self.assertEqual(len(routes.load_route(write_route(self.dir, pct=10)).warnings), 1)

    def test_worst_spots_ranks_by_shortfall_and_skips_neighbours(self):
        route = routes.load_route(write_route(self.dir, statuses=["no_overtaking"] * 9 + ["overtake_ok"], pct=90))
        route.segments["available_sd_m"] = [300, 100, 90, 110, 300, 200, 300, 300, 300, 10]
        worst = routes.worst_spots(route, count=2)
        self.assertEqual(worst["seg_id"].tolist(), ["T_2", "T_5"])
        self.assertEqual(worst["shortfall_m"].tolist(), [380, 270])
        self.assertEqual(worst["stop_shortfall_m"].tolist(), [30, 0])

    def test_profile_adds_up_grades_and_stops_at_gaps(self):
        route = routes.load_route(write_route(self.dir))
        route.segments["grade_pct"] = [5.0, 2.0, -3.0, None]
        profile = routes.estimated_profile(route, "T_1", 500, 500)
        self.assertEqual(profile["distance_m"].tolist(), [0, 100, 200, 300])
        self.assertEqual(profile["height_m"].round(6).tolist(), [-5, 0, 2, -1])
        self.assertIsNone(routes.estimated_profile(route, "T_3", 500, 500))

    def test_alert_zones(self):
        ok, no, red = "overtake_ok", "no_overtaking", "ssd_deficit"
        route = routes.load_route(write_route(self.dir, statuses=[no, ok, red, no, red, ok, ok, no]))
        route.segments["advisory_speed_kmph"] = [None, None, 50, None, 40, None, None, None]
        route.segments["vertical_sd_m"] = [350, 350, 90, 350, 60, 350, 350, 350]
        route.segments["available_sd_m"] = [210, 210, 90, 210, 60, 210, 210, 210]
        # No-overtaking zones stop at every green stretch, however short.
        self.assertEqual(alerts.no_overtaking_zones(route), [
            {"start": 0, "end": 100}, {"start": 200, "end": 500}, {"start": 700, "end": 800}])
        # Slow-downs 100 m apart become one.
        self.assertEqual(alerts.slow_zones(route), [{"start": 200, "end": 500}])
        # Each segment keeps its own speed and reason inside the zone.
        told = [(s["slow"], s["advisory"], s["crest"]) for s in alerts.simulation_data(route)["segments"]]
        self.assertEqual(told[2:5], [(True, 50, True), (False, None, False), (True, 40, True)])
        path = alerts.drive_path(route)
        self.assertEqual((path[0][2], path[-1][2]), (0, 800))

    def test_route_without_danger_has_no_zones(self):
        route = routes.load_route(write_route(self.dir, statuses=["overtake_ok"] * 3, pct=0))
        self.assertEqual((alerts.no_overtaking_zones(route), alerts.slow_zones(route)), ([], []))

    def test_bad_files_give_a_readable_error(self):
        with self.assertRaisesRegex(routes.RouteError, "unknown status"):
            routes.load_route(write_route(self.dir, statuses=("purple",)))
        with self.assertRaisesRegex(routes.RouteError, "non-number in grade_pct"):
            routes.load_route(write_route(self.dir, grade_pct="steep"))
        path = write_route(self.dir)
        routes.segments_path(path).unlink()
        with self.assertRaisesRegex(routes.RouteError, "is missing"):
            routes.load_route(path)

    def test_real_results_replace_samples(self):
        real, sample = self.dir / "results", self.dir / "sample"
        real.mkdir(), sample.mkdir()
        old = routes.RESULTS_DIR, routes.SAMPLE_DIR
        self.addCleanup(lambda: (setattr(routes, "RESULTS_DIR", old[0]), setattr(routes, "SAMPLE_DIR", old[1])))
        routes.RESULTS_DIR, routes.SAMPLE_DIR = real, sample
        self.assertEqual(routes.find_routes(), {})
        write_route(sample)
        self.assertTrue(routes.find_routes()["T"][1])
        write_route(real)
        self.assertFalse(routes.find_routes()["T"][1])
        for name in ("NH183", "NH744", "NH85"):
            (real / f"{name}_summary.json").touch()
        self.assertEqual(list(routes.find_routes()), ["NH744", "NH183", "NH85", "T"])

    def test_check_progress_counts_this_route_and_keeps_ai_apart(self):
        route = routes.load_route(write_route(self.dir))
        old = routes.CHECK_SHEET
        self.addCleanup(lambda: setattr(routes, "CHECK_SHEET", old))
        routes.CHECK_SHEET = self.dir / "validation.csv"
        self.assertEqual(routes.check_progress(route), (0, 0, 0))
        routes.CHECK_SHEET.write_text(
            "seg_id,match,checked_by\nT_0,,\nT_1,no,Claude (AI)\nT_2,yes,Asha\nT2_0,yes,Asha\n", encoding="utf-8")
        self.assertEqual(routes.check_progress(route), (3, 1, 1))

    def test_street_view_looks_are_for_this_route_and_never_for_samples(self):
        route = routes.load_route(write_route(self.dir))
        old = routes.WORST_TEN_SHEET
        self.addCleanup(lambda: setattr(routes, "WORST_TEN_SHEET", old))
        routes.WORST_TEN_SHEET = self.dir / "worst_ten_check.csv"
        self.assertEqual(routes.street_view_looks(route), {})
        routes.WORST_TEN_SHEET.write_text(
            "seg_id,chainage_km,view,seen,checked_by\nT_1,0.1,open,Field,Claude (AI)\nT2_0,0.0,blocked,Tree,Asha\n", encoding="utf-8")
        self.assertEqual(routes.street_view_looks(route), {"T_1": ("open", "Field")})
        summary = routes.street_view_summary(route)
        self.assertTrue(summary.startswith("Claude (AI) also looked at the 1 worst spots"))
        self.assertIn("false alarm: 1 (km 0.1)", summary)
        route.is_sample = True
        self.assertEqual(routes.street_view_looks(route), {})
        self.assertIsNone(routes.street_view_summary(route))

    def test_committed_samples_match_the_contract(self):
        paths = sorted(routes.SAMPLE_DIR.glob("*_summary.json"))
        self.assertTrue(paths)
        for path in paths:
            with self.subTest(path.name):
                self.assertEqual(routes.load_route(path, True).warnings, [])


if __name__ == "__main__":
    unittest.main()
