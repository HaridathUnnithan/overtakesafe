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
RESULTS = SAMPLE.parent / "results"


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.summary, self.segments = load_route(SAMPLE, "NH744")

    def test_spots_rank_red_first_and_stay_apart_and_short(self):
        spots = make_report.dangerous_spots(self.segments)
        reds = [s["worst"]["status"] == "ssd_deficit" for s in spots]
        self.assertEqual(reds, sorted(reds, reverse=True))
        starts = sorted(s["worst"]["chainage_start_m"] for s in spots)
        self.assertTrue(all(b - a >= make_report.SPOT_GAP_M for a, b in zip(starts, starts[1:])))
        self.assertTrue(all(len(s["segments"]) <= 3 for s in spots))

    def test_design_speed_gives_the_same_red_length_as_the_file(self):
        speed = self.segments[0]["design_speed_kmph"]
        lengths = make_report.lengths_at_speed(self.segments, load_table(), speed)
        red = sum(s["chainage_end_m"] - s["chainage_start_m"] for s in self.segments
                  if s["status"] == "ssd_deficit")
        self.assertEqual(lengths["ssd_deficit"], red)

    def test_clearance_runs_that_do_not_fit_the_results_are_left_out(self):
        extra = make_report.HERE / "clearance_runs.csv"
        found = dict(make_report.load_clearance_runs(RESULTS, extra, "NH744", 5, 18_200))
        self.assertEqual(sorted(found), [3, 5, 8])
        self.assertAlmostEqual(found[8], 11.1)
        self.assertEqual(make_report.load_clearance_runs(RESULTS, extra, "NH744", 5, 12_000), [])
        self.assertEqual(make_report.load_clearance_runs(RESULTS, extra, "NH999", 5, 12_000), [])

    def test_open_spot_is_marked_and_left_out_of_the_cost(self):
        _, segments = load_route(RESULTS, "NH744")
        spots, looks = make_report.dangerous_spots(segments), validation.load_worst_ten()
        self.assertEqual({s["worst"]["seg_id"] for s in spots}, set(looks))
        self.assertEqual([s["worst"]["seg_id"] for s in spots if make_report.false_alarm(s, looks)],
                         ["NH744_0176"])
        text = make_report.worst_ten_text(spots, looks)
        self.assertTrue(text.startswith("Claude (AI) also looked at all 10"))
        self.assertIn("clearly blocked at 7", text)
        self.assertIn("false alarm, at km 17.7", text)

    def test_short_green_gap_is_not_an_overtaking_zone(self):
        def road(length):
            return [{"chainage_start_m": 0, "chainage_end_m": length, "required_osd_m": 235,
                     "status": "overtake_ok"}]
        self.assertEqual(len(make_report.overtaking_zones(road(700))), 0)
        self.assertEqual(len(make_report.overtaking_zones(road(705))), 1)

    def test_cost_quantities(self):
        seg = {"chainage_start_m": 0, "chainage_end_m": 1000,
               "recommendation": "Continuous no-overtaking centre line + No Overtaking sign"}
        self.assertEqual(make_report.quantities([seg]),
                         {"marking": 150, "stud": 167, "sign": 6, "chevron": 0})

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

    def test_refresh_updates_the_prediction_and_keeps_the_answers(self):
        _, segments = load_route(SAMPLE, "NH744")
        row = dict.fromkeys(validation.COLUMNS, "") | validation.make_sheet(segments, 25, 10, 1)[0]
        seg = next(s for s in segments if s["seg_id"] == row["seg_id"])
        row.update(predicted_status="overtake_ok", available_sd_m="700", match="no",
                   visible_forward_m=str(seg["required_ssd_m"] / 2), notes="bend")
        self.assertEqual(validation.refresh_sheet([row], segments), [row["seg_id"]])
        self.assertEqual((row["predicted_status"], row["notes"]), (seg["status"], "bend"))
        self.assertEqual(row["match"], validation.expected_match(row))


if __name__ == "__main__":
    unittest.main()
