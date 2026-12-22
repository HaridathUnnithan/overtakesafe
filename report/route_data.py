"""Shared helpers: load and check a route, and work with its segments."""
import json
import math
from pathlib import Path

from engine.validate_contract import check

STATUS_LABEL = {
    "overtake_ok": "Overtaking OK",
    "no_overtaking": "No overtaking",
    "ssd_deficit": "Stopping sight deficit",
}


class ContractError(ValueError):
    """The input files do not follow the team's data contract."""


def load_route(folder, route_id):
    """Return (summary, segments). Each segment is its properties plus 'coords'."""
    folder = Path(folder)
    summary = json.loads((folder / f"{route_id}_summary.json").read_text(encoding="utf-8"))
    collection = json.loads((folder / f"{route_id}_segments.geojson").read_text(encoding="utf-8"))
    problems = check(collection, summary)
    if problems:
        raise ContractError(f"{route_id} files break CONTRACT.md:\n" + "\n".join(problems))
    return summary, [{**f["properties"], "coords": f["geometry"]["coordinates"]}
                     for f in collection["features"]]


def length_m(segments):
    return sum(s["chainage_end_m"] - s["chainage_start_m"] for s in segments)


def runs(segments, wanted):
    """Group touching segments for which wanted(segment) is true."""
    groups, current = [], []
    for seg in segments:
        touches = current and seg["chainage_start_m"] <= current[-1]["chainage_end_m"]
        if current and not (wanted(seg) and touches):
            groups.append(current)
            current = []
        if wanted(seg):
            current.append(seg)
    if current:
        groups.append(current)
    return groups


def midpoint(seg):
    """Return (lat, lon) halfway along the segment line."""
    coords = seg["coords"]
    legs = [math.dist(a, b) for a, b in zip(coords, coords[1:])]
    left = sum(legs) / 2
    for (x1, y1), (x2, y2), leg in zip(coords, coords[1:], legs):
        if leg and left <= leg:
            t = left / leg
            return y1 + t * (y2 - y1), x1 + t * (x2 - x1)
        left -= leg
    return coords[-1][1], coords[-1][0]


def bearing(seg):
    """Compass direction of travel along the segment (increasing chainage), 0-359."""
    (x1, y1), (x2, y2) = seg["coords"][0], seg["coords"][-1]
    east = (x2 - x1) * math.cos(math.radians((y1 + y2) / 2))
    return round(math.degrees(math.atan2(east, y2 - y1))) % 360


def street_view_url(seg, backward=False):
    lat, lon = midpoint(seg)
    heading = (bearing(seg) + (180 if backward else 0)) % 360
    return ("https://www.google.com/maps/@?api=1&map_action=pano"
            f"&viewpoint={lat:.6f},{lon:.6f}&heading={heading}&pitch=0&fov=80")
