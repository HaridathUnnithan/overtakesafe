"""Turn 10 m sight-distance points into the two contract files (see CONTRACT.md).

Required distances come from engine/irc_table.json. Speeds between its rows are interpolated linearly.
Call classify_route() with one dict per point, in chainage order:

    chainage_m, lat, lon, grade_pct, curve_radius_m, vertical_sd_m, horizontal_sd_m,
    elev_quality   (metres between the raw and the cleaned terrain height)
"""
import json
import math
from pathlib import Path

from engine.validate_contract import check, count_spots

ROOT = Path(__file__).resolve().parent.parent
TABLE_PATH = ROOT / "engine" / "irc_table.json"

SIGN_STEP_KMPH = 5  # advisory speeds are rounded down to a multiple of this
# Our own cut-offs, not from a standard: the published GLO-30 relative error is 2 m on gentle slopes, 4 m on steep.
HIGH_CONFIDENCE_M, MEDIUM_CONFIDENCE_M = 2, 4

POINT_KEYS = ("chainage_m", "lat", "lon", "grade_pct", "curve_radius_m",
              "vertical_sd_m", "horizontal_sd_m", "elev_quality")


def load_table(path=TABLE_PATH):
    """Read the shared IRC table and refuse one that would give wrong flags without any error."""
    table = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = table["rows"]
    if len(rows) < 2:
        raise ValueError(f"{path}: needs at least two rows")
    for key in ("speed_kmph", "ssd_m", "osd_m"):
        values = [r[key] for r in rows]
        if values[0] <= 0 or any(b <= a for a, b in zip(values, values[1:])):
            raise ValueError(f"{path}: {key} must be positive and increase from row to row")
    if any(r["osd_m"] <= r["ssd_m"] for r in rows):
        raise ValueError(f"{path}: osd_m must be larger than ssd_m in every row")
    if not isinstance(table["values_verified"], bool):
        raise ValueError(f"{path}: values_verified must be true or false")
    return table


def required_distances(table, speed):
    """(SSD, OSD) in metres at any speed the table covers."""
    rows = table["rows"]
    for a, b in zip(rows, rows[1:]):
        if a["speed_kmph"] <= speed <= b["speed_kmph"]:
            t = (speed - a["speed_kmph"]) / (b["speed_kmph"] - a["speed_kmph"])
            return tuple(round(a[k] + t * (b[k] - a[k]), 1) for k in ("ssd_m", "osd_m"))
    raise ValueError(f"{speed} km/h is outside the IRC table "
                     f"({rows[0]['speed_kmph']} to {rows[-1]['speed_kmph']} km/h)")


def status_for(available, ssd, osd):
    """The shared status rule."""
    if available < ssd:
        return "ssd_deficit"
    return "no_overtaking" if available < osd else "overtake_ok"


def advisory_speed(table, available):
    """Highest speed, in steps of 5 km/h, whose SSD fits within the available distance.

    Below the first row the SSD is taken on a straight line down to 0 m at 0 km/h. Real stopping distance
    curves below that line, so this gives a slightly lower speed than the true one, never a higher one.
    """
    first, last = table["rows"][0], table["rows"][-1]
    for speed in range(int(last["speed_kmph"]) // SIGN_STEP_KMPH * SIGN_STEP_KMPH, SIGN_STEP_KMPH, -SIGN_STEP_KMPH):
        if speed < first["speed_kmph"]:
            ssd = first["ssd_m"] * speed / first["speed_kmph"]
        else:
            ssd = required_distances(table, speed)[0]
        if ssd <= available:
            return speed
    return SIGN_STEP_KMPH


def line_limit(cfg, speed):
    """Sight distance below which IRC:35-2015 calls for a continuous no-overtaking centre line."""
    return next(row["sight_m"] for row in cfg["line_limits"] if speed <= row["max_speed_kmph"])


def recommend(status, available, limit, advisory, curve_limited):
    """The cheapest fix. The line has a shorter limit than the sign, so some amber segments get only the sign."""
    if status == "overtake_ok":
        return "No action needed"
    advice = "No Overtaking sign"
    if available < limit:
        advice = "Continuous no-overtaking centre line + " + advice
    if status == "ssd_deficit":
        advice += f" + Advisory speed sign ({advisory} km/h)"
        if curve_limited:
            advice += " + Chevrons"
    return advice


def confidence_for(elev_quality):
    if elev_quality <= HIGH_CONFIDENCE_M:
        return "high"
    return "medium" if elev_quality <= MEDIUM_CONFIDENCE_M else "low"


def check_points(points):
    if len(points) < 2:
        raise ValueError("need at least two points")
    for p in points:
        for key in POINT_KEYS:
            if not math.isfinite(p[key]):
                raise ValueError(f"{key} at chainage {p['chainage_m']} is {p[key]}")
    if any(b["chainage_m"] <= a["chainage_m"] for a, b in zip(points, points[1:])):
        raise ValueError("chainage_m must increase from point to point")


def split_points(points, length):
    """Cut the route into segments of about `length` metres. Neighbours share their boundary point."""
    cuts = [0]
    for i, p in enumerate(points):
        if p["chainage_m"] - points[cuts[-1]]["chainage_m"] >= length:
            cuts.append(i)
    last = len(points) - 1
    if cuts[-1] != last:
        tail = points[last]["chainage_m"] - points[cuts[-1]]["chainage_m"]
        if len(cuts) > 1 and tail < length / 2:
            cuts.pop()  # a short leftover joins the segment before it
        cuts.append(last)
    return [points[a:b + 1] for a, b in zip(cuts, cuts[1:])]


def tidy(value, digits=1):
    """Round, and write whole numbers without a decimal point."""
    value = round(value, digits)
    return int(value) if value == int(value) else value


def make_segment(route_id, index, points, cfg, table):
    """One contract feature. The worst point in the segment decides its sight distances."""
    speed = cfg["design_speed_kmph"]
    ssd, osd = required_distances(table, speed)
    # Rounded down before classifying, so the status always agrees with the numbers in the file.
    vertical = math.floor(min(p["vertical_sd_m"] for p in points))
    horizontal = math.floor(min(p["horizontal_sd_m"] for p in points))
    available = min(vertical, horizontal)
    status = status_for(available, ssd, osd)
    advisory = advisory_speed(table, available) if status == "ssd_deficit" else None
    return {
        "type": "Feature",
        "geometry": {"type": "LineString",
                     "coordinates": [[round(p["lon"], 6), round(p["lat"], 6)] for p in points]},
        "properties": {
            "seg_id": f"{route_id}_{index:04d}",
            "chainage_start_m": tidy(points[0]["chainage_m"]),
            "chainage_end_m": tidy(points[-1]["chainage_m"]),
            "design_speed_kmph": speed,
            "vertical_sd_m": vertical,
            "horizontal_sd_m": horizontal,
            "available_sd_m": available,
            "required_osd_m": tidy(osd),
            "required_ssd_m": tidy(ssd),
            "curve_radius_m": tidy(min(p["curve_radius_m"] for p in points)),
            "grade_pct": tidy(sum(p["grade_pct"] for p in points) / len(points)),
            "status": status,
            "advisory_speed_kmph": advisory,
            "recommendation": recommend(status, available, line_limit(cfg, speed), advisory, horizontal <= vertical),
            "confidence": confidence_for(max(p["elev_quality"] for p in points)),
        },
    }


def make_summary(route_id, route_name, features, cfg, table, extra_limitations=()):
    props = [f["properties"] for f in features]
    lengths = [p["chainage_end_m"] - p["chainage_start_m"] for p in props]
    banned = sum(n for n, p in zip(lengths, props) if p["status"] != "overtake_ok")
    limitations = ["30 m DEM misses small crests", "trees/buildings blocking view not modelled", *extra_limitations]
    if not table["values_verified"]:
        limitations.insert(0, "Required sight distances not yet verified against IRC")
    return {
        "route_id": route_id,
        "route_name": route_name,
        "length_km": round(sum(lengths) / 1000, 2),
        "pct_no_overtaking": round(100 * banned / sum(lengths), 1),
        "n_ssd_deficit_spots": count_spots([p["status"] == "ssd_deficit" for p in props]),
        "n_advisory_speed_spots": count_spots([p["advisory_speed_kmph"] is not None for p in props]),
        "assumptions": {k: cfg[k] for k in
                        ("eye_height_m", "object_height_m", "lateral_clearance_m", "design_speed_kmph")},
        "data_sources": ["OpenStreetMap (ODbL), via Overture Maps", "Copernicus DEM GLO-30"],
        "validation": {"segments_checked": 0, "matches": 0,
                       "notes": cfg.get("route", {}).get("validation_note", "Not validated yet")},
        "limitations": limitations,
    }


def classify_route(points, route_id, route_name, cfg, table=None, out_dir=ROOT / "results",
                   extra_limitations=()):
    """Write <route_id>_segments.geojson and <route_id>_summary.json. Returns (segments, summary)."""
    table = table or load_table()
    check_points(points)
    features = [make_segment(route_id, i, part, cfg, table)
                for i, part in enumerate(split_points(points, cfg["segment_length_m"]))]
    segments = {"type": "FeatureCollection", "features": features}
    summary = make_summary(route_id, route_name, features, cfg, table, extra_limitations)
    problems = check(segments, summary)
    if problems:
        raise ValueError("output breaks the contract, nothing written:\n" + "\n".join(problems))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in ((f"{route_id}_segments.geojson", segments), (f"{route_id}_summary.json", summary)):
        (out_dir / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return segments, summary
