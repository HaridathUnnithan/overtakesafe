"""Turn a route's segments into the zones a driver would be warned about."""
import math

import pandas as pd

from routes import false_alarms, worst_spots

# The countdown to the next red stretch starts this far ahead. Our own choice, not an IRC distance.
COUNTDOWN_M = 300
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


def needs_slowing(df):
    return (df["status"] == "ssd_deficit") | df["advisory_speed_kmph"].notna()


def slow_zones(route):
    """Stretches needing a lower speed. The speed itself changes from bend to bend inside a zone."""
    df = route.segments[needs_slowing(route.segments)]
    return [{"start": int(z["chainage_start_m"].min()), "end": int(z["chainage_end_m"].max())}
            for _, z in _joined(df, JOIN_GAP_M)]


def red_stretches(route):
    """Unbroken red road, exactly as the map shows it. The countdown runs to the start of the next one."""
    df = route.segments[route.segments["status"] == "ssd_deficit"]
    return [{"start": int(z["chainage_start_m"].min()), "end": int(z["chainage_end_m"].max())}
            for _, z in _joined(df, 0)]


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


def short_view_jumps(route, count=5):
    """The spots with the shortest view, for the jump buttons. Likely false alarms are left out."""
    wrong = false_alarms(route)
    spots = [s for s in worst_spots(route, count + len(wrong)).itertuples() if s.seg_id not in wrong]
    return [{"start": int(s.chainage_start_m), "see": int(s.available_sd_m)} for s in spots[:count]]


def simulation_data(route):
    df = route.segments

    def whole(value):
        return None if pd.isna(value) else int(value)

    return {
        "path": drive_path(route),
        "segments": [{"start": int(s.chainage_start_m), "end": int(s.chainage_end_m), "status": s.status,
                      "see": whole(s.available_sd_m), "design": whole(s.design_speed_kmph),
                      "slow": bool(slow), "advisory": whole(s.advisory_speed_kmph),
                      "crest": bool(s.vertical_sd_m < s.horizontal_sd_m)}
                     for s, slow in zip(df.itertuples(), needs_slowing(df))],
        "noOvertaking": no_overtaking_zones(route),
        "red": red_stretches(route),
        "slow": slow_zones(route),
        "jumps": short_view_jumps(route),
        "countdown": COUNTDOWN_M,
        "shortClear": SHORT_CLEAR_M,
    }
