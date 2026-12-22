"""Turn a route's segments into the zones a driver would be warned about."""
import math

import pandas as pd

# Two slow-downs this close together are announced as one.
JOIN_GAP_M = 200
# With this much clear road left, or less, the driver is told not to start overtaking.
SHORT_CLEAR_M = 200


def _joined(df, max_gap_m):
    """Group flagged segments into zones, bridging gaps up to max_gap_m."""
    gap = df["chainage_start_m"] - df["chainage_end_m"].shift()
    return df.groupby((gap > max_gap_m).cumsum())


def no_overtaking_zones(route):
    """Ends exactly where the map turns green, so the banner and the map always agree."""
    df = route.segments[route.segments["status"] != "overtake_ok"]
    return [{"start": int(z["chainage_start_m"].min()), "end": int(z["chainage_end_m"].max())}
            for _, z in _joined(df, 0)]


def slow_zones(route):
    """Stretches needing a lower speed, with the reason and the lowest advisory speed."""
    df = route.segments
    df = df[(df["status"] == "ssd_deficit") | df["advisory_speed_kmph"].notna()]
    zones = []
    for _, z in _joined(df, JOIN_GAP_M):
        worst = z.loc[z["available_sd_m"].idxmin()] if z["available_sd_m"].notna().any() else z.iloc[0]
        speed = z["advisory_speed_kmph"].min()
        zones.append({
            "start": int(z["chainage_start_m"].min()), "end": int(z["chainage_end_m"].max()),
            "reason": "crest" if worst["vertical_sd_m"] < worst["horizontal_sd_m"] else "bend",
            "speed": None if pd.isna(speed) else int(speed),
        })
    return zones


def drive_path(route):
    """[lat, lon, chainage] along the route, with chainage spread evenly inside each segment."""
    path = []
    for seg in route.segments.itertuples():
        points = seg.coordinates
        shrink = math.cos(math.radians(points[0][1]))
        along = [0.0]
        for a, b in zip(points, points[1:]):
            along.append(along[-1] + math.hypot((b[0] - a[0]) * shrink, b[1] - a[1]))
        total = along[-1] or 1
        path += [[p[1], p[0], round(seg.chainage_start_m + seg.length_m * d / total, 1)]
                 for p, d in zip(points, along)]
    return path


def simulation_data(route):
    def whole(value):
        return None if pd.isna(value) else int(value)

    return {
        "path": drive_path(route),
        "segments": [{"start": int(s.chainage_start_m), "end": int(s.chainage_end_m), "status": s.status,
                      "see": whole(s.available_sd_m), "design": whole(s.design_speed_kmph)}
                     for s in route.segments.itertuples()],
        "noOvertaking": no_overtaking_zones(route),
        "slow": slow_zones(route),
        "shortClear": SHORT_CLEAR_M,
    }
