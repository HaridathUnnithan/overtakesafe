import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import alerts  # noqa: E402
import routes  # noqa: E402

RESULTS = Path(__file__).resolve().parents[2] / "results"


class DriverAlert(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes = {name: routes.load_route(RESULTS / f"{name}_summary.json") for name in ("NH744", "NH183")}

    def test_countdown_targets_are_exactly_the_red_road(self):
        for name, route in self.routes.items():
            zones = alerts.red_stretches(route)
            for seg in route.segments.itertuples():
                inside = any(z["start"] <= seg.chainage_start_m and seg.chainage_end_m <= z["end"] for z in zones)
                self.assertEqual(inside, seg.status == "ssd_deficit", f"{name} {seg.seg_id}")

    def test_jump_buttons_leave_out_likely_false_alarms(self):
        route = self.routes["NH744"]
        self.assertTrue(routes.false_alarms(route))
        wrong = route.segments[route.segments["seg_id"].isin(routes.false_alarms(route))]["chainage_start_m"]
        jumps = alerts.short_view_jumps(route)
        self.assertEqual(len(jumps), 5)
        self.assertFalse({j["start"] for j in jumps} & set(wrong.astype(int)))

    def test_fix_lengths_stay_within_the_route(self):
        for route in self.routes.values():
            red = route.segments.loc[route.segments["status"] == "ssd_deficit", "length_m"].sum() / 1000
            lengths = routes.fix_lengths(route)
            self.assertAlmostEqual(lengths["speed"], red)
            self.assertLessEqual(max(lengths.values()), route.segments["length_m"].sum() / 1000 + 1e-9)


if __name__ == "__main__":
    unittest.main()
