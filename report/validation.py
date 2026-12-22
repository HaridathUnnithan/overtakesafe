"""Make the Street View validation sheet, then score it once it is filled in.

    python -m report.validation make  --route NH744 --data results
    python -m report.validation refresh --route NH744 --data results
    python -m report.validation score
"""
import argparse
import csv
import random
import sys
from pathlib import Path

from report.route_data import ContractError, load_route, midpoint, street_view_url

SHEET = Path(__file__).resolve().parent / "validation.csv"
WORST_TEN = Path(__file__).resolve().parent / "worst_ten_check.csv"
PREDICTION = ["predicted_status", "available_sd_m", "required_ssd_m", "required_osd_m"]
COLUMNS = [
    "seg_id", "chainage_km", "lat", "lon", "predicted_status",
    "available_sd_m", "required_ssd_m", "required_osd_m",
    "street_view_forward", "street_view_backward",
    # everything below is filled in by the person checking
    "source", "imagery_date", "visible_forward_m", "visible_backward_m",
    "curve_or_crest_visible", "continuous_centre_line", "warning_sign", "match", "notes",
    "checked_by", "saw_prediction",
]
TOLERANCE = 0.15  # distances measured from imagery are rough


def pick(segments, count, rng, min_gap_m=300):
    """Pick random segments, keeping them apart where the route is long enough."""
    pool, chosen = segments[:], []
    rng.shuffle(pool)
    for gap in (min_gap_m, 0):
        for seg in pool:
            if len(chosen) == count:
                return chosen
            if seg not in chosen and all(
                    abs(seg["chainage_start_m"] - c["chainage_start_m"]) >= gap for c in chosen):
                chosen.append(seg)
    return chosen


def make_sheet(segments, n_flagged, n_ok, seed):
    rng = random.Random(seed)
    by_status = {s: [x for x in segments if x["status"] == s]
                 for s in ("ssd_deficit", "no_overtaking", "overtake_ok")}
    # half red, half amber; if one colour runs short the other fills the gap
    n_red = min(len(by_status["ssd_deficit"]),
                max(n_flagged // 2, n_flagged - len(by_status["no_overtaking"])))
    chosen = (pick(by_status["ssd_deficit"], n_red, rng)
              + pick(by_status["no_overtaking"], n_flagged - n_red, rng)
              + pick(by_status["overtake_ok"], n_ok, rng))
    # hill roads can have almost no green, so also check the amber segments with the longest view
    spare = [s for s in by_status["no_overtaking"] if s not in chosen]
    spare.sort(key=lambda s: s["available_sd_m"], reverse=True)
    extra = spare[:max(0, n_ok - len(by_status["overtake_ok"]))]
    chosen = sorted(chosen + extra, key=lambda s: s["chainage_start_m"])
    rows = []
    for seg in chosen:
        lat, lon = midpoint(seg)
        rows.append({
            "seg_id": seg["seg_id"],
            "chainage_km": f"{(seg['chainage_start_m'] + seg['chainage_end_m']) / 2000:.2f}",
            "lat": f"{lat:.6f}", "lon": f"{lon:.6f}",
            "predicted_status": seg["status"],
            "available_sd_m": seg["available_sd_m"],
            "required_ssd_m": seg["required_ssd_m"], "required_osd_m": seg["required_osd_m"],
            "street_view_forward": street_view_url(seg),
            "street_view_backward": street_view_url(seg, backward=True),
            "notes": "Longest amber view, too few green segments" if seg in extra else "",
        })
    return rows


def write_sheet(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, COLUMNS, restval="")
        writer.writeheader()
        writer.writerows(rows)


def read_sheet(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def refresh_sheet(rows, segments):
    """Put the current predictions next to the answers. Returns the seg_ids that changed.

    The answers describe the road, so they stay. Only a match that no longer fits is worked out again.
    """
    now, changed = {s["seg_id"]: s for s in segments}, []
    for row in rows:
        seg = now[row["seg_id"]]
        new = dict(zip(PREDICTION, (seg["status"], *(str(seg[k]) for k in PREDICTION[1:]))))
        if any(row[k] != new[k] for k in PREDICTION):
            changed.append(row["seg_id"])
            row.update(new)
            if row["match"].strip().lower() in ("yes", "no"):
                row["match"] = expected_match(row) or row["match"]
    return changed


def load_worst_ten(path=WORST_TEN):
    """Quick look at the worst spots by eye, {seg_id: row}. Kept apart from the match %."""
    return {r["seg_id"]: r for r in read_sheet(path)}


def expected_match(row, tolerance=TOLERANCE):
    """Apply the README rule to the measured distances. None if not measured."""
    seen = [float(row[c]) for c in ("visible_forward_m", "visible_backward_m") if row[c].strip()]
    if not seen:
        return None
    seen, ssd, osd = min(seen), float(row["required_ssd_m"]), float(row["required_osd_m"])
    low, high = 1 - tolerance, 1 + tolerance
    ok = {"ssd_deficit": seen < ssd * high,
          "no_overtaking": ssd * low <= seen < osd * high,
          "overtake_ok": seen >= osd * low}[row["predicted_status"]]
    return "yes" if ok else "no"


def score_sheet(path=SHEET):
    """Return counts for the report. Rows with match 'unclear' or blank are not counted."""
    rows = read_sheet(path)
    result = {"rows": len(rows), "blank": 0, "unclear": 0, "checked": 0, "matches": 0,
              "by_status": {}, "by_checker": {}, "blind": [0, 0], "blind_km": [], "strict": {}, "warnings": [], "seg_ids": [r["seg_id"] for r in rows]}
    for row in rows:
        match = row["match"].strip().lower()
        blind = match != "" and row.get("saw_prediction") == "no"
        if blind:
            result["blind_km"].append(float(row["chainage_km"]))
        if match in ("", "unclear"):
            result["unclear" if match else "blank"] += 1
            continue
        if match not in ("yes", "no"):
            raise ValueError(f"{row['seg_id']}: match must be yes, no or unclear, not {match!r}")
        result["checked"] += 1
        result["matches"] += match == "yes"
        tally = result["by_status"].setdefault(row["predicted_status"], [0, 0])
        tally[0] += match == "yes"
        tally[1] += 1
        if blind:
            result["blind"][0] += match == "yes"
            result["blind"][1] += 1
        checker = row.get("checked_by") or "not named"
        result["by_checker"][checker] = result["by_checker"].get(checker, 0) + 1
        exact = result["strict"].setdefault(row["predicted_status"], [0, 0])
        exact[0] += match == "yes" and expected_match(row, 0) != "no"
        exact[1] += 1
        expected = expected_match(row)
        if expected and expected != match:
            result["warnings"].append(
                f"{row['seg_id']}: you wrote {match}, the measured distances suggest {expected}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("make", help="write a new sheet to fill in")
    make.add_argument("--route", required=True)
    make.add_argument("--data", type=Path, default=Path("results"))
    make.add_argument("--flagged", type=int, default=25)
    make.add_argument("--ok", type=int, default=10)
    make.add_argument("--seed", type=int, default=1)
    make.add_argument("--force", action="store_true", help="replace a sheet that has answers in it")
    refresh = sub.add_parser("refresh", help="update the predictions, keep the answers")
    refresh.add_argument("--route", required=True)
    refresh.add_argument("--data", type=Path, default=Path("results"))
    score = sub.add_parser("score", help="count matches in the filled sheet")
    for p in (make, refresh, score):
        p.add_argument("--sheet", type=Path, default=SHEET)
    args = parser.parse_args()

    if args.command == "refresh":
        rows = read_sheet(args.sheet)
        changed = refresh_sheet(rows, load_route(args.data, args.route)[1])
        write_sheet(rows, args.sheet)
        print(f"{len(changed)} prediction(s) changed: {', '.join(changed) or 'none'}")
        return
    if args.command == "make":
        if args.sheet.exists() and not args.force:
            old = score_sheet(args.sheet)
            if old["blank"] < old["rows"]:
                sys.exit(f"{args.sheet} already has answers in it. Use --force to replace it.")
        _, segments = load_route(args.data, args.route)
        rows = make_sheet(segments, args.flagged, args.ok, args.seed)
        write_sheet(rows, args.sheet)
        print(f"Wrote {len(rows)} segments to {args.sheet}")
        return

    result = score_sheet(args.sheet)
    print(f"Checked {result['checked']} of {result['rows']} "
          f"({result['unclear']} unclear, {result['blank']} not done yet)")
    if result["checked"]:
        print(f"Match: {result['matches']}/{result['checked']} "
              f"= {100 * result['matches'] / result['checked']:.0f}%")
    for status, (yes, total) in result["by_status"].items():
        print(f"  {status}: {yes}/{total}")
    for status, (yes, total) in result["strict"].items():
        print(f"  {status} without the {TOLERANCE:.0%} tolerance: {yes}/{total}")
    if result["blind_km"]:
        print("  checked without seeing the prediction: {}/{}".format(*result["blind"]))
    for warning in result["warnings"]:
        print("CHECK", warning)


if __name__ == "__main__":
    try:
        main()
    except (ContractError, FileNotFoundError, ValueError) as error:
        sys.exit(f"Error: {error}")
