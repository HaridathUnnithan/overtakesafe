"""Tests for the report and validation numbers. Run: python -m unittest report.test_report"""
import copy
import csv
import tempfile
import unittest
from pathlib import Path

from engine.classify import load_table
from report import make_report, validation
from report.route_data import load_route

SAMPLE = Path(__file__).resolve().parent.parent / "sample_results"


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.summary, self.segments = load_route(SAMPLE, "NH744")

    def test_red_spots_rank_first_and_touching_segments_join(self):
        spots = make_report.dangerous_spots(self.segments)
        reds = [s["worst"]["status"] == "ssd_deficit" for s in spots]
        self.assertEqual(reds, sorted(reds, reverse=True))
        self.assertEqual(sum(reds), self.summary["n_ssd_deficit_spots"])

    def test_cost_quantities(self):
        seg = {"chainage_start_m": 0, "chainage_end_m": 120,
               "recommendation": "Double yellow centre line + No Overtaking sign"}
        self.assertEqual(make_report.quantities([seg]),
                         {"marking": 36, "stud": 20, "sign": 2, "chevron": 0})

    def test_results_older_than_the_table_are_reported(self):
        table = load_table()
        table["values_verified"] = True
        self.assertEqual(make_report.check_table(self.segments, [], table), [])
        table["rows"][3]["osd_m"] = 480
        self.assertIn("Run the engine again", make_report.check_table(self.segments, [], table)[0])

    def test_too_fast_advisory_is_reported(self):
        segments = copy.deepcopy(self.segments)
        next(s for s in segments if s["status"] == "ssd_deficit")["advisory_speed_kmph"] = 80
        notes = make_report.check_table(segments, ["not yet verified"], load_table())
        self.assertEqual(len(notes), 1)
        self.assertIn("too fast", notes[0])


class ValidationTest(unittest.TestCase):
    def test_score_skips_blank_and_unclear_and_questions_odd_answers(self):
        _, segments = load_route(SAMPLE, "NH744")
        rows = [dict.fromkeys(validation.COLUMNS, "") | r
                for r in validation.make_sheet(segments, 25, 10, 1)]
        rows[0]["match"] = "unclear"
        green = next(r for r in rows[1:] if r["predicted_status"] == "overtake_ok")
        green.update(match="yes", visible_forward_m="100")  # too short for a yes
        rows[-1].update(match="no") if rows[-1] is not green else rows[-2].update(match="no")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sheet.csv"
            validation.write_sheet(rows, path)
            result = validation.score_sheet(path)
        self.assertEqual((result["checked"], result["matches"], result["unclear"]), (2, 1, 1))
        self.assertEqual(result["blank"], len(rows) - 3)
        self.assertEqual(len(result["warnings"]), 1)


if __name__ == "__main__":
    unittest.main()
