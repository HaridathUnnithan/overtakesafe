"""Check a pair of output files against CONTRACT.md.

Usage: python -m engine.validate_contract <folder> <route_id>
"""
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

NUM = {"type": "number"}
POSITIVE = {"type": "number", "minimum": 0}
TEXT = {"type": "string", "minLength": 1}


def exact(properties):
    """An object with exactly these keys."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


SEGMENTS = {
    "type": "object",
    "required": ["type", "features"],
    "properties": {
        "type": {"const": "FeatureCollection"},
        "features": {"type": "array", "minItems": 1, "items": {
            "type": "object",
            "required": ["type", "geometry", "properties"],
            "properties": {
                "type": {"const": "Feature"},
                "geometry": exact({
                    "type": {"const": "LineString"},
                    "coordinates": {"type": "array", "minItems": 2, "items": {
                        "type": "array", "minItems": 2, "maxItems": 2, "items": NUM}},
                }),
                "properties": exact({
                    "seg_id": {"type": "string", "pattern": r"^[A-Z0-9]+_\d{4,}$"},
                    "chainage_start_m": POSITIVE, "chainage_end_m": POSITIVE,
                    "design_speed_kmph": POSITIVE,
                    "vertical_sd_m": POSITIVE, "horizontal_sd_m": POSITIVE, "available_sd_m": POSITIVE,
                    "required_osd_m": POSITIVE, "required_ssd_m": POSITIVE,
                    "curve_radius_m": POSITIVE, "grade_pct": NUM,
                    "status": {"enum": ["overtake_ok", "no_overtaking", "ssd_deficit"]},
                    "advisory_speed_kmph": {"type": ["number", "null"]},
                    "recommendation": TEXT,
                    "confidence": {"enum": ["high", "medium", "low"]},
                }),
            }}},
    },
}

SUMMARY = exact({
    "route_id": TEXT, "route_name": TEXT, "length_km": POSITIVE,
    "pct_no_overtaking": {"type": "number", "minimum": 0, "maximum": 100},
    "n_ssd_deficit_spots": {"type": "integer", "minimum": 0},
    "n_advisory_speed_spots": {"type": "integer", "minimum": 0},
    "assumptions": exact({k: NUM for k in
                          ("eye_height_m", "object_height_m", "lateral_clearance_m", "design_speed_kmph")}),
    "data_sources": {"type": "array", "minItems": 1, "items": TEXT},
    "validation": exact({"segments_checked": {"type": "integer"}, "matches": {"type": "integer"},
                         "notes": {"type": "string"}}),
    "limitations": {"type": "array", "items": TEXT},
})


def expected_status(p):
    if p["available_sd_m"] >= p["required_osd_m"]:
        return "overtake_ok"
    return "no_overtaking" if p["available_sd_m"] >= p["required_ssd_m"] else "ssd_deficit"


def count_spots(flags):
    return sum(1 for i, f in enumerate(flags) if f and (i == 0 or not flags[i - 1]))


def check(segments, summary):
    """Return a list of problems. An empty list means the files are valid."""
    problems = [f"{name} {'/'.join(map(str, e.absolute_path))}: {e.message}"
                for name, schema, data in (("segments", SEGMENTS, segments), ("summary", SUMMARY, summary))
                for e in Draft202012Validator(schema).iter_errors(data)]
    if problems:
        return problems

    features = segments["features"]
    props = [f["properties"] for f in features]
    if len({p["seg_id"] for p in props}) != len(props):
        problems.append("seg_id values are not unique")
    for f, p in zip(features, props):
        sid = p["seg_id"]
        if not sid.startswith(summary["route_id"] + "_"):
            problems.append(f"{sid}: does not start with the route id")
        if p["chainage_end_m"] <= p["chainage_start_m"]:
            problems.append(f"{sid}: chainage does not increase")
        if p["available_sd_m"] != min(p["vertical_sd_m"], p["horizontal_sd_m"]):
            problems.append(f"{sid}: available_sd_m is not the smaller of vertical and horizontal")
        if p["status"] != expected_status(p):
            problems.append(f"{sid}: status should be {expected_status(p)}")
        if not all(68 <= x <= 98 and 6 <= y <= 38 for x, y in f["geometry"]["coordinates"]):
            problems.append(f"{sid}: coordinates are outside India (order is longitude, latitude)")
    for a, b in zip(features, features[1:]):
        pa, pb = a["properties"], b["properties"]
        if pa["chainage_end_m"] != pb["chainage_start_m"]:
            problems.append(f"{pb['seg_id']}: chainage gap or overlap")
        if a["geometry"]["coordinates"][-1] != b["geometry"]["coordinates"][0]:
            problems.append(f"{pb['seg_id']}: line does not join the previous segment")

    lengths = [p["chainage_end_m"] - p["chainage_start_m"] for p in props]
    banned = sum(n for n, p in zip(lengths, props) if p["status"] != "overtake_ok")
    if abs(summary["length_km"] - sum(lengths) / 1000) > 0.1:
        problems.append("length_km does not match the segments")
    if sum(lengths) > 0 and abs(summary["pct_no_overtaking"] - 100 * banned / sum(lengths)) > 0.1:
        problems.append("pct_no_overtaking does not match the segments")
    if summary["n_ssd_deficit_spots"] != count_spots([p["status"] == "ssd_deficit" for p in props]):
        problems.append("n_ssd_deficit_spots does not match the segments")
    if summary["n_advisory_speed_spots"] != count_spots([p["advisory_speed_kmph"] is not None for p in props]):
        problems.append("n_advisory_speed_spots does not match the segments")
    return problems


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    folder, route = Path(sys.argv[1]), sys.argv[2]
    segments = json.loads((folder / f"{route}_segments.geojson").read_text(encoding="utf-8"))
    summary = json.loads((folder / f"{route}_summary.json").read_text(encoding="utf-8"))
    problems = check(segments, summary)
    if problems:
        sys.exit("\n".join(["INVALID"] + problems))
    counts = {}
    for f in segments["features"]:
        counts[f["properties"]["status"]] = counts.get(f["properties"]["status"], 0) + 1
    print(f"VALID: {len(segments['features'])} segments, {counts}")


if __name__ == "__main__":
    main()
