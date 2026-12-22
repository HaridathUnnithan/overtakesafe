"""Run the whole engine for one route.

Usage: python -m engine.run NH744 [--refresh] [--out results]

Downloads what is missing, builds the profile, works out the sight distances and writes
<out>/<route_id>_segments.geojson and <out>/<route_id>_summary.json.
"""
import argparse
import csv
import subprocess
import sys
from collections import Counter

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


def analyse(points, route_id, name, cfg, table, out_dir):
    """Profile rows in, contract files out. Returns (segments, summary)."""
    longest = table["rows"][-1]["osd_m"]
    if cfg["max_sight_m"] <= longest:
        raise ValueError(f"max_sight_m in config.yaml must be more than {longest} m, the largest OSD in irc_table.json")
    seen = trim_unknown_ends(add_sight(points, cfg, table["rows"][-1]["ssd_m"]))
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
    return classify_route(seen, route_id, name, cfg, table, out_dir, limitations)


def main():
    parser = argparse.ArgumentParser(description="Run the whole engine for one route.")
    parser.add_argument("route_id")
    parser.add_argument("--refresh", action="store_true", help="download the current road line again")
    parser.add_argument("--out", default=ROOT / "results", help="output folder")
    args = parser.parse_args()

    cfg, table = load_config(args.route_id), load_table()
    step("fetch_data", args.route_id, *(["--refresh"] if args.refresh else []))
    step("profile", args.route_id)
    segments, summary = analyse(read_profile(args.route_id), args.route_id, cfg["route"]["name"], cfg, table, args.out)

    statuses = Counter(f["properties"]["status"] for f in segments["features"])
    print(f"\n{summary['route_name']}: {summary['length_km']} km at {cfg['design_speed_kmph']} km/h, "
          f"{len(segments['features'])} segments")
    for status in ("overtake_ok", "no_overtaking", "ssd_deficit"):
        print(f"  {status:14}{statuses[status]:5}  {100 * statuses[status] / len(segments['features']):5.1f}%")
    if not table["values_verified"]:
        print("The IRC distances are not verified (values_verified is false in irc_table.json).")
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()
