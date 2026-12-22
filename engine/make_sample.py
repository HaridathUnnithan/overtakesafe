"""Write the FAKE sample files in sample_results/. The road here is invented, not the real NH 744."""
import json
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "engine" / "config.yaml").read_text(encoding="utf-8"))
IRC_ROWS = json.loads((ROOT / "engine" / "irc_table.json").read_text(encoding="utf-8"))["rows"]
ROUTE_ID = "NH744"
FIRST_INDEX = 123  # the contract's example segment is NH744_0123 at chainage 12300
START_LON, START_LAT = 77.0700, 8.9600
START_HEADING_DEG = 80
SEG_M = CFG["segment_length_m"]
STRAIGHT = 9999
MAX_SD_M = 1000

# (radius m, turn: +1 left / -1 right / 0 straight, grade %, vertical sight distance m, confidence)
ROAD = [
    (STRAIGHT, 0, 1.2, 900, "high"),
    (STRAIGHT, 0, 1.5, 820, "high"),
    (STRAIGHT, 0, 2.0, 640, "high"),
    (900, 1, 2.8, 520, "high"),
    (420, 1, 3.5, 410, "medium"),
    (180, -1, 4.5, 350, "medium"),
    (90, -1, 5.2, 300, "medium"),
    (240, 1, 4.8, 320, "medium"),
    (600, 1, 4.0, 380, "medium"),
    (STRAIGHT, 0, 3.6, 260, "medium"),
    (STRAIGHT, 0, 2.4, 95, "low"),
    (STRAIGHT, 0, -1.8, 210, "low"),
    (700, -1, -3.0, 450, "medium"),
    (STRAIGHT, 0, -2.2, 610, "high"),
    (STRAIGHT, 0, -1.6, 760, "high"),
    (380, 1, -3.4, 430, "medium"),
    (120, 1, -5.0, 280, "medium"),
    (60, -1, -5.8, 240, "low"),
    (450, -1, -3.2, 390, "medium"),
    (STRAIGHT, 0, -1.0, 700, "high"),
]


def horizontal_sd(radius):
    """Sight line across a long circular curve: S = 2R * acos(1 - m/R)."""
    if radius >= STRAIGHT:
        return MAX_SD_M
    return min(MAX_SD_M, round(2 * radius * math.acos(1 - CFG["lateral_clearance_m"] / radius)))


def required(speed, key):
    """Required distance at a speed, interpolated between table rows. key is "ssd_m" or "osd_m"."""
    for a, b in zip(IRC_ROWS, IRC_ROWS[1:]):
        if a["speed_kmph"] <= speed <= b["speed_kmph"]:
            share = (speed - a["speed_kmph"]) / (b["speed_kmph"] - a["speed_kmph"])
            return a[key] + share * (b[key] - a[key])
    raise ValueError(f"{speed} km/h is outside the IRC table")


def advisory_speed(available):
    """Highest speed whose stopping distance fits, in steps of 5 km/h."""
    lowest, highest = IRC_ROWS[0]["speed_kmph"], IRC_ROWS[-1]["speed_kmph"]
    return max(v for v in range(lowest, highest + 1, 5) if required(v, "ssd_m") <= available)


def segment_line(lon, lat, heading, radius, turn):
    """100 m of road in 10 m steps. Heading is degrees anticlockwise from east."""
    coords = [[round(lon, 6), round(lat, 6)]]
    step = 10
    bend = turn * math.degrees(step / radius)
    for _ in range(SEG_M // step):
        heading += bend / 2
        lat += step * math.sin(math.radians(heading)) / 111_320
        lon += step * math.cos(math.radians(heading)) / (111_320 * math.cos(math.radians(lat)))
        heading += bend / 2
        coords.append([round(lon, 6), round(lat, 6)])
    return coords, lon, lat, heading


def count_spots(flags):
    """Number of runs of neighbouring True values."""
    return sum(1 for i, f in enumerate(flags) if f and (i == 0 or not flags[i - 1]))


def main():
    speed = CFG["design_speed_kmph"]
    osd, ssd = round(required(speed, "osd_m")), round(required(speed, "ssd_m"))
    lon, lat, heading = START_LON, START_LAT, START_HEADING_DEG
    features = []
    for i, (radius, turn, grade, vertical, confidence) in enumerate(ROAD):
        coords, lon, lat, heading = segment_line(lon, lat, heading, radius, turn)
        horizontal = horizontal_sd(radius)
        available = min(vertical, horizontal)
        advisory = None
        if available >= osd:
            status, advice = "overtake_ok", "No action needed"
        else:
            status, advice = "no_overtaking", "Double yellow centre line + No Overtaking sign"
        if available < ssd:
            status = "ssd_deficit"
            advisory = advisory_speed(available)
            advice += f" + Advisory speed sign ({advisory} km/h)"
            if horizontal <= vertical:
                advice += " + Chevrons"
        index = FIRST_INDEX + i
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {
                "seg_id": f"{ROUTE_ID}_{index:04d}",
                "chainage_start_m": index * SEG_M,
                "chainage_end_m": (index + 1) * SEG_M,
                "design_speed_kmph": speed,
                "vertical_sd_m": vertical,
                "horizontal_sd_m": horizontal,
                "available_sd_m": available,
                "required_osd_m": osd,
                "required_ssd_m": ssd,
                "curve_radius_m": radius,
                "grade_pct": grade,
                "status": status,
                "advisory_speed_kmph": advisory,
                "recommendation": advice,
                "confidence": confidence,
            },
        })

    props = [f["properties"] for f in features]
    summary = {
        "route_id": ROUTE_ID,
        "route_name": "NH 744 Kollam–Aryankavu",
        "length_km": len(props) * SEG_M / 1000,
        "pct_no_overtaking": round(100 * sum(p["status"] != "overtake_ok" for p in props) / len(props), 1),
        "n_ssd_deficit_spots": count_spots([p["status"] == "ssd_deficit" for p in props]),
        "n_advisory_speed_spots": count_spots([p["advisory_speed_kmph"] is not None for p in props]),
        "assumptions": {
            "eye_height_m": CFG["eye_height_m"],
            "object_height_m": CFG["object_height_m"],
            "lateral_clearance_m": CFG["lateral_clearance_m"],
            "design_speed_kmph": speed,
        },
        "data_sources": ["OpenStreetMap (ODbL)", "Copernicus DEM GLO-30"],
        "validation": {"segments_checked": 0, "matches": 0, "notes": "FAKE SAMPLE DATA, not real results"},
        "limitations": [
            "FAKE SAMPLE DATA: invented road shape and values, for development only",
            "30 m DEM misses small crests",
            "trees/buildings blocking view not modelled",
        ],
    }

    out = ROOT / "sample_results"
    out.mkdir(exist_ok=True)
    for name, data in ((f"{ROUTE_ID}_segments.geojson", {"type": "FeatureCollection", "features": features}),
                       (f"{ROUTE_ID}_summary.json", summary)):
        (out / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
