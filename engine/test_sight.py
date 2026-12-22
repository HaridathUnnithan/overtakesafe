"""Tests for sight.py and run.py on made-up roads with known answers. Run: python -m unittest engine.test_sight"""
import math
import tempfile
import unittest

from engine.run import analyse
from engine.sight import add_sight, trim_unknown_ends
from engine.test_classify import LINE_LIMITS, TABLE

CFG = {"point_spacing_m": 10, "eye_height_m": 1.2, "object_height_m": 1.2, "lateral_clearance_m": 5,
       "max_sight_m": 700, "directions": "forward", "design_speed_kmph": 80, "segment_length_m": 100, "line_limits": LINE_LIMITS}


def road(turn_at=lambda s: 0.0, height_at=lambda s: 0.0, length=3000):
    """Points every 10 m. turn_at gives the curvature (1 / radius, left positive) at a chainage."""
    points, x, y, heading = [], 0.0, 0.0, 0.0
    for s in range(0, length + 1, 10):
        k = turn_at(s)
        points.append({"chainage_m": s, "lat": 9 + y / 110_000, "lon": 77 + x / 110_000, "x_m": x, "y_m": y,
                       "elev_m": height_at(s), "grade_pct": 0, "curve_radius_m": 1 / abs(k) if k else 9999,
                       "elev_quality": 0.5})
        chord = 10 if k == 0 else 2 / k * math.sin(5 * k)
        x, y, heading = x + chord * math.cos(heading + 5 * k), y + chord * math.sin(heading + 5 * k), heading + 10 * k
    return points


def sight(points, **changes):
    return {p["chainage_m"]: p for p in add_sight(points, CFG | changes)}


class Sight(unittest.TestCase):
    def test_straight_flat_or_steadily_sloping_road_is_clear(self):
        for slope in (0, 0.08, -0.08):
            p = sight(road(height_at=lambda s: slope * s))[1000]
            self.assertEqual((p["vertical_sd_m"], p["horizontal_sd_m"], p["sight_known"]), (700, 700, True))

    def test_long_bend_matches_the_textbook_formula(self):
        for radius in (25, 50, 100, 300):
            for side in (1, -1):
                got = sight(road(lambda s: side / radius, length=int(4 * radius)))[0]["horizontal_sd_m"]
                expected = 2 * radius * math.acos(1 - 5 / radius)
                self.assertLess(abs(got - expected) / expected, 0.03, radius)

    def test_long_crest_matches_the_exact_answer(self):
        # On the parabola -x^2 / (2 r) a sight line between two 1.2 m heights touches the ground at 2 sqrt(2 r 1.2).
        for r in (1000, 3000, 10000):
            got = sight(road(height_at=lambda s: -(s - 1500) ** 2 / (2 * r)))[1400]["vertical_sd_m"]
            self.assertAlmostEqual(got, 2 * math.sqrt(2 * r * 1.2), delta=6)

    def test_valley_does_not_block(self):
        self.assertEqual(sight(road(height_at=lambda s: (s - 1500) ** 2 / 4000))[1200]["vertical_sd_m"], 700)

    def test_lower_object_disappears_sooner(self):
        points = road(height_at=lambda s: -(s - 1500) ** 2 / 4000)
        self.assertLess(sight(points, object_height_m=0.15)[1400]["vertical_sd_m"],
                        sight(points)[1400]["vertical_sd_m"] - 20)

    def test_a_bend_ahead_limits_the_straight_before_it(self):
        points = road(lambda s: 1 / 40 if 1000 <= s < 1100 else 0)
        ahead = sight(points)
        self.assertEqual(ahead[1200]["horizontal_sd_m"], 700)
        self.assertTrue(100 < ahead[900]["horizontal_sd_m"] < 160, ahead[900])

    def test_both_directions_take_the_worse_one(self):
        points = road(lambda s: 1 / 40 if 1500 <= s < 1600 else 0)
        # Just after the bend the way ahead is clear, but a driver coming the other way sees only the bend.
        self.assertEqual(sight(points)[1650]["horizontal_sd_m"], 700)
        self.assertLess(sight(points, directions="both")[1650]["horizontal_sd_m"], 130)
        with self.assertRaises(ValueError):
            sight(points, directions="Both")

    def test_unknown_view_at_the_end_is_dropped(self):
        kept = trim_unknown_ends(add_sight(road(), CFG))
        self.assertEqual((kept[0]["chainage_m"], kept[-1]["chainage_m"]), (0, 2300))
        kept = trim_unknown_ends(add_sight(road(), CFG | {"directions": "both"}))
        self.assertEqual((kept[0]["chainage_m"], kept[-1]["chainage_m"]), (700, 2300))
        with self.assertRaises(ValueError):
            trim_unknown_ends(add_sight(road(length=300), CFG))


class WholeEngine(unittest.TestCase):
    def analyse(self, points, **changes):
        with tempfile.TemporaryDirectory() as folder:
            return analyse(points, "T1", "Test road", CFG | changes, TABLE, folder)

    def test_straight_flat_road_is_green(self):
        segments, summary = self.analyse(road())
        self.assertEqual({f["properties"]["status"] for f in segments["features"]}, {"overtake_ok"})
        self.assertTrue(any("700 m at the ends" in text for text in summary["limitations"]))

    def test_sharp_bend_is_red_with_a_low_advisory_speed(self):
        segments, _ = self.analyse(road(lambda s: 1 / 30 if 1000 <= s < 1090 else 0))
        bend = [f["properties"] for f in segments["features"] if f["properties"]["chainage_start_m"] == 1000][0]
        self.assertEqual(bend["status"], "ssd_deficit")
        self.assertLessEqual(bend["advisory_speed_kmph"], 35)
        self.assertIn("Chevrons", bend["recommendation"])

    def test_looking_too_short_a_distance_is_refused(self):
        with self.assertRaisesRegex(ValueError, "max_sight_m"):
            self.analyse(road(), max_sight_m=600)


if __name__ == "__main__":
    unittest.main()
