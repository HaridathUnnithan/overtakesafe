"""Write three FAKE routes to sample_results/ in the team's contract format.

    python dashboard/make_sample_routes.py

Nothing here is a road measurement. The lines are wiggly paths drawn between
approximate town positions, so they do NOT follow the real highway, and the
sight distances come from simple curve formulas on that invented shape. Their
only job is to let the dashboard and report be built before engine/ has output.
"""
import json
import math
from pathlib import Path

import numpy as np

from speed_rule import BACKUP, parse_table

OUT = Path(__file__).resolve().parent.parent / "sample_results"
STEP_M = 10          # spacing of the invented centre line
SEG_M = 100          # segment length in the output
SD_CAP_M = 800       # stop looking further than this
EYE_M = OBJECT_M = 1.2
CLEARANCE_M = 5

# Always the backup table, so the samples come out the same on every computer.
TABLE = parse_table(BACKUP)
# Design speed -> sight distance below which a continuous centre line is advised (see CONTRACT.md).
LINE_LIMIT = {50: 75, 65: 120, 80: 170}

# waypoints: lat, lon, elevation (m), hilliness 0-1
ROUTES = [
    dict(route_id="NH744SAMPLE", route_name="NH 744 Kollam–Aryankavu (sample)",
         speed=80, seed=744, waypoints=[
             (8.893, 76.614, 10, 0.05), (8.960, 76.690, 35, 0.15), (9.000, 76.775, 50, 0.25),
             (9.017, 76.926, 60, 0.45), (8.963, 77.060, 130, 0.85), (8.975, 77.150, 270, 1.0)]),
    dict(route_id="NH183SAMPLE", route_name="NH 183 Mundakayam–Kumily (sample)",
         speed=65, seed=183, waypoints=[
             (9.537, 76.888, 60, 0.4), (9.560, 76.940, 330, 1.0), (9.577, 76.977, 620, 0.9),
             (9.570, 77.030, 850, 0.6), (9.572, 77.090, 800, 0.4), (9.604, 77.170, 880, 0.5)]),
    dict(route_id="NH85SAMPLE", route_name="NH 85 Adimali–Munnar (sample)",
         speed=50, seed=85, waypoints=[
             (10.012, 76.953, 520, 0.6), (10.035, 76.990, 780, 0.9),
             (10.060, 77.030, 1090, 0.9), (10.089, 77.060, 1370, 0.6)]),
]


def smooth(values, window):
    pad = window // 2
    kernel = np.hanning(window + 2)[1:-1]
    return np.convolve(np.pad(values, pad, mode="edge"), kernel / kernel.sum(), "valid")


def waves(rng, s, wavelengths):
    """Sum of sine waves with random phase, roughly within +-1."""
    return sum(np.sin(2 * np.pi * s / w + rng.uniform(0, 6.28)) for w in wavelengths) / len(wavelengths)


def resample(s_old, s_new, *columns):
    return [np.interp(s_new, s_old, c) for c in columns]


def cumulative(x, y):
    return np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])


def build_centreline(route):
    """Return x, y, z (metres) every STEP_M plus a function back to lon/lat."""
    rng = np.random.default_rng(route["seed"])
    lat, lon, z, hill = map(np.array, zip(*route["waypoints"]))
    lat0, lon0 = lat[0], lon[0]
    mx, my = 111_320 * math.cos(math.radians(lat0)), 110_570
    x, y = (lon - lon0) * mx, (lat - lat0) * my

    s = cumulative(x, y)
    grid = np.arange(0, s[-1], STEP_M)
    x, y, z, hill = (smooth(c, 121) for c in resample(s, grid, x, y, z, hill))

    # Stretches of bends and crests alternate with calmer stretches.
    def gate(lengths):
        return np.clip(0.15 + 0.6 * hill + 1.6 * waves(rng, grid, lengths), 0, 1)

    # Push the line sideways to make bends; more and tighter bends where hilly.
    heading = np.arctan2(np.gradient(y), np.gradient(x))
    taper = np.minimum(1, np.minimum(grid, grid[-1] - grid) / 500)
    offset = taper * (60 * waves(rng, grid, [4300, 6100])
                      + 85 * hill ** 1.5 * gate([2300, 3700]) * waves(rng, grid, [370, 520, 910]))
    x, y = x - offset * np.sin(heading), y + offset * np.cos(heading)

    z = z + 8 * (0.1 + hill) * gate([1900, 3100]) * waves(rng, grid, [430, 710, 1300])

    s = cumulative(x, y)
    grid = np.arange(0, s[-1] // SEG_M * SEG_M + 1, STEP_M)
    x, y, z, hill = resample(s, grid, x, y, z, hill)
    return grid, x, y, z, hill, lambda px, py: [round(px / mx + lon0, 6), round(py / my + lat0, 6)]


def recommend(status, available, limit, advisory, curve_limited):
    """Same wording as engine/classify.py."""
    if status == "overtake_ok":
        return "No action needed"
    advice = "No Overtaking sign"
    if available < limit:
        advice = "Continuous no-overtaking centre line + " + advice
    if status == "ssd_deficit":
        advice += f" + Advisory speed sign ({advisory} km/h)" + (" + Chevrons" if curve_limited else "")
    return advice


def count_spots(flags):
    """Neighbouring flagged segments count as one spot."""
    return sum(1 for i, f in enumerate(flags) if f and not (i and flags[i - 1]))


def build(route):
    s, x, y, z, hill, to_lonlat = build_centreline(route)
    dx, dy = np.gradient(x, STEP_M), np.gradient(y, STEP_M)
    bend = np.abs(dx * np.gradient(dy, STEP_M) - dy * np.gradient(dx, STEP_M)) / (dx**2 + dy**2) ** 1.5
    radius = 1 / np.maximum(smooth(bend, 5), 1e-5)
    slope = np.gradient(z, STEP_M)
    crest_radius = 1 / np.maximum(-smooth(np.gradient(slope, STEP_M), 5), 1e-6)
    horizontal = np.minimum(np.sqrt(8 * radius * CLEARANCE_M), SD_CAP_M)
    vertical = np.minimum(np.sqrt(8 * EYE_M * crest_radius), SD_CAP_M)

    design, features = route["speed"], []
    ssd, osd = TABLE.ssd_at(design), TABLE.osd_at(design)
    per_seg = SEG_M // STEP_M
    for i in range((len(s) - 1) // per_seg):
        part = slice(i * per_seg, (i + 1) * per_seg + 1)
        h, v, r = (int(round(c[part].min())) for c in (horizontal, vertical, radius))
        available = min(h, v)
        status = ("ssd_deficit" if available < ssd
                  else "no_overtaking" if available < osd else "overtake_ok")
        advisory = int(TABLE.advisory(available)) if status == "ssd_deficit" else None
        steep = hill[part].mean()
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString",
                         "coordinates": [to_lonlat(px, py) for px, py in zip(x[part][::2], y[part][::2])]},
            "properties": {
                "seg_id": f"{route['route_id']}_{i:04d}",
                "chainage_start_m": i * SEG_M, "chainage_end_m": (i + 1) * SEG_M,
                "design_speed_kmph": design,
                "vertical_sd_m": v, "horizontal_sd_m": h, "available_sd_m": available,
                "required_osd_m": osd, "required_ssd_m": ssd,
                "curve_radius_m": min(r, 9999),   # 9999 = straight
                "grade_pct": round(float(slope[part].mean()) * 100, 1),
                "status": status, "advisory_speed_kmph": advisory,
                "recommendation": recommend(status, available, LINE_LIMIT[design], advisory, h <= v),
                "confidence": "high" if steep < 0.3 else "medium" if steep < 0.8 else "low",
            }})

    props = [f["properties"] for f in features]
    unsafe = [p["status"] != "overtake_ok" for p in props]
    summary = {
        "route_id": route["route_id"], "route_name": route["route_name"],
        "length_km": round(len(props) * SEG_M / 1000, 1),
        "pct_no_overtaking": round(100 * sum(unsafe) / len(props), 1),
        "n_ssd_deficit_spots": count_spots([p["status"] == "ssd_deficit" for p in props]),
        "n_advisory_speed_spots": count_spots([p["advisory_speed_kmph"] is not None for p in props]),
        "assumptions": {"eye_height_m": EYE_M, "object_height_m": OBJECT_M,
                        "lateral_clearance_m": CLEARANCE_M, "design_speed_kmph": design},
        "data_sources": ["FAKE sample data from dashboard/make_sample_routes.py"],
        "validation": {"segments_checked": 0, "matches": 0, "notes": "Sample data, nothing to validate"},
        "limitations": ["Invented geometry and values, not a real road assessment",
                        "The line does not follow the real highway"],
    }
    return {"type": "FeatureCollection", "features": features}, summary


def main():
    OUT.mkdir(exist_ok=True)
    for route in ROUTES:
        segments, summary = build(route)
        stem = OUT / route["route_id"]
        Path(f"{stem}_segments.geojson").write_text(json.dumps(segments), encoding="utf-8")
        Path(f"{stem}_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{route['route_id']}: {summary['length_km']} km, {len(segments['features'])} segments, "
              f"{summary['pct_no_overtaking']}% no overtaking, "
              f"{summary['n_ssd_deficit_spots']} SSD spots, {summary['n_advisory_speed_spots']} advisory spots")


if __name__ == "__main__":
    main()
