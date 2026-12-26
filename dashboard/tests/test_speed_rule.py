import math
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import routes  # noqa: E402
import speed_rule  # noqa: E402
from test_routes import write_route  # noqa: E402

TABLE = speed_rule.parse_table(speed_rule.BACKUP)


class SpeedRuleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_interpolates_between_rows(self):
        self.assertEqual((TABLE.ssd_at(80), TABLE.osd_at(80)), (130, 470))
        self.assertEqual((TABLE.ssd_at(70), TABLE.osd_at(70)), (105, 385))

    def test_slowing_to_the_advisory_speed_always_fits_the_view(self):
        self.assertEqual((TABLE.stop_at(20), TABLE.stop_at(40), TABLE.stop_at(50)), (22.5, 45, 60))
        for see in range(10, 181):
            self.assertLessEqual(math.ceil(TABLE.stop_at(TABLE.advisory(see)) - 1e-9), see)

    def test_advisory_is_highest_speed_that_can_stop(self):
        self.assertEqual([float(TABLE.advisory(m)) for m in (0, 30, 45, 79.9, 80, 105, 500)],
                         [5, 25, 40, 55, 60, 70, 100])

    def test_status_at_boundaries_and_other_speeds(self):
        route = routes.load_route(write_route(self.dir))
        route.segments["available_sd_m"] = [129, 130, 469, 470]
        at80 = speed_rule.at_speed(route, 80, TABLE).segments
        self.assertEqual(at80["status"].tolist(), ["ssd_deficit", "no_overtaking", "no_overtaking", "overtake_ok"])
        self.assertEqual(at80["advisory_text"].tolist()[:2], ["75 km/h", "80 km/h (not needed)"])
        at40 = speed_rule.at_speed(route, 40, TABLE).segments
        self.assertEqual(at40["status"].tolist(), ["no_overtaking"] * 2 + ["overtake_ok"] * 2)
        self.assertEqual(route.segments["status"].iloc[0], "overtake_ok")   # original left alone

    def test_table_file_is_used_and_bad_or_missing_files_fall_back(self):
        path = self.dir / "irc_table.json"
        self.assertIn("missing", speed_rule.load_table(path).problem)
        rows = [{"speed_kmph": 100, "ssd_m": 200, "osd_m": 700}, {"speed_kmph": 40, "ssd_m": 50, "osd_m": 170}]
        path.write_text(json.dumps({"rows": rows, "source": "IRC:66", "values_verified": True}))
        table = speed_rule.load_table(path)
        self.assertEqual((table.ssd_at(40), table.verified, table.problem), (50, True, ""))
        for bad in ("{", "[]", '{"rows": []}', '{"rows": [{"speed_kmph": 40}]}'):
            path.write_text(bad)
            table = speed_rule.load_table(path)
            self.assertIn("could not be read", table.problem)
            self.assertEqual(table.ssd, TABLE.ssd)

    def test_samples_agree_with_the_rule_at_design_speed(self):
        for path in routes.SAMPLE_DIR.glob("*SAMPLE_summary.json"):
            route = routes.load_route(path, True)
            again = speed_rule.at_speed(route, route.segments["design_speed_kmph"].iloc[0], TABLE)
            self.assertEqual(route.segments["status"].tolist(), again.segments["status"].tolist())


if __name__ == "__main__":
    unittest.main()
