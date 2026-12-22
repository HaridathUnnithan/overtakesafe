"""Run the whole engine for one route.

Usage: python -m engine.run NH744 [--refresh] [--out results]

Downloads what is missing, builds the profile, works out the sight distances and writes
<out>/<route_id>_segments.geojson and <out>/<route_id>_summary.json. These are the main results.

It then repeats the run with compare_clearance_m from config.yaml, on the same segments, and writes:

    <out>/clearance_<n>m/<route_id>_...   the same two files for that clearance, for comparison only
    <out>/<route_id>_clearance.csv        one row per segment with both results side by side
"""
import argparse
import csv
import subprocess
import sys
from collections import Counter
from pathlib import Path

from engine.classify import ROOT, classify_route, load_table
from engine.fetch_data import load_config
from engine.profile import profile_path
from engine.sight import add_sight, trim_unknown_ends

TEXT_COLUMNS = ("curve_dir", "structure")


def step(module, *args):
    """Run another engine script, and stop here if it fails."""
    done = subprocess.run([sys.executable, "-m", f"engine.{module}", *args], cwd=ROOT)
    if done.returncode:
        raise SystemExit(f"engine.{module} failed, so nothing was written.")


def read_profile(route_id):
    with open(profile_path(route_id), newline="", encoding="utf-8") as f:
        return [{k: v if k in TEXT_COLUMNS else float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def analyse(points, route_id, name, cfg, table, out_dir, keep=None):
    """Profile rows in, contract files out. Returns (segments, summary).

    keep is the (first, last) chainage of an earlier run, to get the same segments again.
    """
    longest = table["rows"][-1]["osd_m"]
    if cfg["max_sight_m"] <= longest:
        raise ValueError(f"max_sight_m in config.yaml must be more than {longest} m, the largest OSD in irc_table.json")
    seen = add_sight(points, cfg, table["rows"][-1]["ssd_m"])
    if keep:
        seen = [p for p in seen if keep[0] <= p["chainage_m"] <= keep[1]]
    else:
        seen = trim_unknown_ends(seen)
    limitations = [f"Bends assume a clear view up to {cfg['lateral_clearance_m']} m from the centreline everywhere, "
                   "not measured on site",
                   f"Crests are checked with a {cfg['stopping_object_height_m']} m object for stopping and a "
                   f"{cfg['object_height_m']} m one for overtaking. Where the low object limits the view, its shorter "
                   "distance is used for both"]
    if "note" in cfg.get("route", {}):
        limitations.insert(0, cfg["route"]["note"])
    if cfg["directions"] == "forward":
        limitations.append("Checked in one direction of travel only, from the start of the route to its end")
    cut = len(points) - len(seen)
    if cut:
        limitations.append(f"{cut * cfg['point_spacing_m']} m at the ends of the route left out: "
                           "the view there goes past the end of the data")
    unknown = sum(not p["sight_known"] for p in seen)
    if unknown:
        limitations.append(f"At {unknown} points near the ends the view goes past the end of the data, so the distance "
                           "there is a minimum")
    return classify_route(seen, route_id, name, cfg, table, out_dir, limitations)


def compare_clearance(points, route_id, name, cfg, table, out_dir, main_segments):
    """Repeat the run with the second clearance. Returns the rows of the side-by-side table."""
    first, second = cfg["lateral_clearance_m"], cfg["compare_clearance_m"]
    main_rows = [f["properties"] for f in main_segments["features"]]
    keep = main_rows[0]["chainage_start_m"], main_rows[-1]["chainage_end_m"]
    other, _ = analyse(points, route_id, f"{name} ({second} m clearance, comparison only)",
                       cfg | {"lateral_clearance_m": second}, table, Path(out_dir) / f"clearance_{second}m", keep)
    rows = []
    for feature, a, b in zip(main_segments["features"], main_rows, (f["properties"] for f in other["features"]),
                             strict=True):
        lon, lat = feature["geometry"]["coordinates"][len(feature["geometry"]["coordinates"]) // 2]
        rows.append({
            "seg_id": a["seg_id"], "chainage_start_m": a["chainage_start_m"], "chainage_end_m": a["chainage_end_m"],
            "lat": lat, "lon": lon,
            f"available_sd_{first}m": a["available_sd_m"], f"status_{first}m": a["status"],
            f"available_sd_{second}m": b["available_sd_m"], f"status_{second}m": b["status"],
            "red_at_both": "yes" if a["status"] == b["status"] == "ssd_deficit" else "no"})
    with open(Path(out_dir) / f"{route_id}_clearance.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description="Run the whole engine for one route.")
    parser.add_argument("route_id")
    parser.add_argument("--refresh", action="store_true", help="download the current road line again")
    parser.add_argument("--out", default=ROOT / "results", help="output folder")
    args = parser.parse_args()

    cfg, table = load_config(args.route_id), load_table()
    step("fetch_data", args.route_id, *(["--refresh"] if args.refresh else []))
    step("profile", args.route_id)
    points, name = read_profile(args.route_id), cfg["route"]["name"]
    segments, summary = analyse(points, args.route_id, name, cfg, table, args.out)
    rows = compare_clearance(points, args.route_id, name, cfg, table, args.out, segments)

    statuses = Counter(f["properties"]["status"] for f in segments["features"])
    print(f"\n{summary['route_name']}: {summary['length_km']} km at {cfg['design_speed_kmph']} km/h, "
          f"{len(segments['features'])} segments")
    for status in ("overtake_ok", "no_overtaking", "ssd_deficit"):
        print(f"  {status:14}{statuses[status]:5}  {100 * statuses[status] / len(segments['features']):5.1f}%")
    red, both = statuses["ssd_deficit"], sum(r["red_at_both"] == "yes" for r in rows)
    print(f"{both} of the {red} red segments stay red with {cfg['compare_clearance_m']} m clearance instead of "
          f"{cfg['lateral_clearance_m']} m")
    if not table["values_verified"]:
        print("The IRC distances are not verified (values_verified is false in irc_table.json).")
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()
