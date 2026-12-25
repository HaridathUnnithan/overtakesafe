"""Find, read and check the route files written by engine/ (no Streamlit in here)."""
import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO / "results"
SAMPLE_DIR = REPO / "sample_results"
CHECK_SHEET = REPO / "report" / "validation.csv"
WORST_TEN_SHEET = REPO / "report" / "worst_ten_check.csv"
FIRST_ROUTE = "NH744"       # the route the dashboard opens on, if it is there

SEGMENT_FIELDS = [
    "seg_id", "chainage_start_m", "chainage_end_m", "design_speed_kmph",
    "vertical_sd_m", "horizontal_sd_m", "available_sd_m", "required_osd_m", "required_ssd_m",
    "curve_radius_m", "grade_pct", "status", "advisory_speed_kmph", "recommendation", "confidence",
]
TEXT_FIELDS = {"seg_id", "status", "recommendation", "confidence"}
SUMMARY_FIELDS = [
    "route_id", "route_name", "length_km", "pct_no_overtaking",
    "n_ssd_deficit_spots", "n_advisory_speed_spots",
]

# Least to most severe. Colour, icon and words always travel together, so the
# meaning never depends on telling amber from green.
STATUS = {
    "overtake_ok": dict(label="Overtaking OK", color="#16a34a", icon="✓"),
    "no_overtaking": dict(label="No overtaking", color="#f59e0b", icon="✕"),
    "ssd_deficit": dict(label="Cannot stop in time", color="#dc2626", icon="!"),
}


class RouteError(ValueError):
    """A route file does not match the team contract."""


@dataclass
class Route:
    summary: dict
    segments: pd.DataFrame          # one row per segment, in chainage order
    is_sample: bool
    warnings: list = field(default_factory=list)

    @property
    def id(self):
        return self.summary["route_id"]

    @property
    def name(self):
        return self.summary["route_name"]


def find_routes():
    """{route_id: (summary_path, is_sample)}. FIRST_ROUTE comes first, then by name.
    Real results replace the samples entirely."""
    for folder, is_sample in ((RESULTS_DIR, False), (SAMPLE_DIR, True)):
        paths = sorted(folder.glob("*_summary.json"),
                       key=lambda p: (p.name != f"{FIRST_ROUTE}_summary.json", p.name))
        if paths:
            return {p.name.removesuffix("_summary.json"): (p, is_sample) for p in paths}
    return {}


def _sheet_rows(path, route):
    """The rows of a check sheet that belong to this route."""
    if route.is_sample or not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [row for row in csv.DictReader(f) if (row.get("seg_id") or "").startswith(f"{route.id}_")]


def check_progress(route):
    """(rows in report/validation.csv, rows a person has answered, rows an AI has answered)."""
    rows = _sheet_rows(CHECK_SHEET, route)
    answered = [row for row in rows if (row.get("match") or "").strip()]
    by_ai = sum("(AI)" in (row.get("checked_by") or "") for row in answered)
    return len(rows), len(answered) - by_ai, by_ai


def street_view_summary(route):
    """One paragraph on the look by eye at the worst spots and who did it, or None."""
    rows = _sheet_rows(WORST_TEN_SHEET, route)
    if not rows:
        return None

    def places(view):
        found = sorted((row["chainage_km"] for row in rows if row["view"] == view), key=float)
        return f"{len(found)} (km {', '.join(found)})" if found else "0"

    who = " and ".join(dict.fromkeys(row["checked_by"] for row in rows))
    return (f"{who} also looked at the {len(rows)} worst spots by eye in Google Street View, on blurry, undated images. "
            "They are the worst spots, not a random sample, and nothing was measured, so this is not an accuracy figure. "
            f"All are real bends. View clearly blocked: {places('blocked')}. Partly open: {places('partly open')}. "
            f"Unclear: {places('unclear')}. Open, so a likely false alarm: {places('open')}.")


def street_view_looks(route):
    """{seg_id: (view, what was seen)} from the look by eye at the worst spots. Nothing was measured."""
    return {row["seg_id"]: (row["view"], row["seen"]) for row in _sheet_rows(WORST_TEN_SHEET, route)}


def segments_path(summary_path):
    return summary_path.with_name(summary_path.name.removesuffix("_summary.json") + "_segments.geojson")


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RouteError(f"{path.name} is missing") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as err:
        raise RouteError(f"{path.name} is not valid JSON: {err}") from None


def load_route(summary_path, is_sample=False):
    summary = _read_json(summary_path)
    missing = [k for k in SUMMARY_FIELDS if k not in summary]
    if missing:
        raise RouteError(f"{summary_path.name} is missing: {', '.join(missing)}")

    geo_path = segments_path(summary_path)
    rows = []
    for n, feature in enumerate(_read_json(geo_path).get("features") or []):
        props, geometry = feature.get("properties") or {}, feature.get("geometry") or {}
        name = props.get("seg_id", f"feature {n}")
        missing = [k for k in SEGMENT_FIELDS if k not in props]
        if missing:
            raise RouteError(f"{geo_path.name}, {name} is missing: {', '.join(missing)}")
        if props["status"] not in STATUS:
            raise RouteError(f"{geo_path.name}, {name} has unknown status {props['status']!r}")
        if geometry.get("type") != "LineString" or len(geometry.get("coordinates") or []) < 2:
            raise RouteError(f"{geo_path.name}, {name} is not a LineString")
        rows.append({k: props[k] for k in SEGMENT_FIELDS} | {"coordinates": geometry["coordinates"]})
    if not rows:
        raise RouteError(f"{geo_path.name} has no segments")

    df = pd.DataFrame(rows)
    for col in set(SEGMENT_FIELDS) - TEXT_FIELDS:
        try:
            df[col] = pd.to_numeric(df[col])
        except (ValueError, TypeError):
            raise RouteError(f"{geo_path.name} has a non-number in {col}") from None
    df = df.sort_values("chainage_start_m", ignore_index=True)
    df["length_m"] = df["chainage_end_m"] - df["chainage_start_m"]
    df["advisory_text"] = ["Not needed" if pd.isna(v) else f"{v:.0f} km/h" for v in df["advisory_speed_kmph"]]

    route = Route(summary, df, is_sample)
    route.warnings = check_consistency(route)
    return route


def status_breakdown(route):
    """Kilometres and percent of the route in each status, least severe first."""
    metres = route.segments.groupby("status")["length_m"].sum().reindex(STATUS, fill_value=0)
    return pd.DataFrame({"km": metres / 1000, "pct": 100 * metres / metres.sum()})


def status_runs(route):
    """Join neighbouring segments of equal status into continuous stretches."""
    df = route.segments
    gap = df["chainage_start_m"] != df["chainage_end_m"].shift()
    run = ((df["status"] != df["status"].shift()) | gap).cumsum()
    return df.groupby(run, as_index=False).agg(
        status=("status", "first"), start_m=("chainage_start_m", "first"),
        end_m=("chainage_end_m", "last"))


def pct_meaning(route):
    """Does pct_no_overtaking count red stretches too? The contract does not say."""
    pct, claimed = status_breakdown(route)["pct"], route.summary["pct_no_overtaking"]
    if abs(claimed - pct["no_overtaking"] - pct["ssd_deficit"]) <= 1:
        return "amber and red stretches"
    if abs(claimed - pct["no_overtaking"]) <= 1:
        return "amber stretches only"
    return None


def check_consistency(route):
    """Places where the summary and the segments disagree."""
    found = []
    seg_km = route.segments["length_m"].sum() / 1000
    if abs(seg_km - route.summary["length_km"]) > max(0.2, 0.02 * seg_km):
        found.append(f"Summary length is {route.summary['length_km']} km but the segments add up to {seg_km:.1f} km.")
    if pct_meaning(route) is None:
        found.append(f"Summary says {route.summary['pct_no_overtaking']}% no-overtaking, "
                     "which does not match the segment statuses.")
    return found


def worst_spots(route, count=10, min_gap_m=300):
    """Segments furthest short of overtaking sight distance, worst first.

    One sharp bend covers several segments, so a segment closer than min_gap_m
    to a worse one is left out: it is the same spot.
    """
    df = route.segments[route.segments["status"] != "overtake_ok"].copy()
    df["shortfall_m"] = df["required_osd_m"] - df["available_sd_m"]
    df["stop_shortfall_m"] = (df["required_ssd_m"] - df["available_sd_m"]).clip(lower=0)
    df = df.dropna(subset=["shortfall_m"]).sort_values(
        ["shortfall_m", "chainage_start_m"], ascending=[False, True])
    picked = []
    for seg in df.itertuples():
        if all(abs(seg.chainage_start_m - df.at[i, "chainage_start_m"]) >= min_gap_m for i in picked):
            picked.append(seg.Index)
        if len(picked) == count:
            break
    return df.loc[picked].reset_index(drop=True)


def false_alarms(route):
    """seg_ids where Street View shows open ground, so the short view worked out there is likely wrong."""
    return {seg_id for seg_id, (view, _) in street_view_looks(route).items() if view == "open"}


def fix_lengths(route):
    """Kilometres of road whose suggested fix includes each measure. Read from the engine's own text."""
    text = route.segments["recommendation"].fillna("").str.lower()
    return {name: route.segments.loc[text.str.contains(words, regex=False), "length_m"].sum() / 1000
            for name, words in (("sign", "no overtaking sign"), ("line", "centre line"),
                                ("speed", "advisory speed"), ("chevron", "chevron"))}


def estimated_profile(route, seg_id, before_m, after_m):
    """Relative height around a segment, added up from grade_pct (0 = segment start).

    The contract has no elevation field. Returns distance_m / height_m, or None
    when the segment has no grade. Stops at gaps in the route or missing grades.
    """
    df = route.segments
    at = df.index[df["seg_id"] == seg_id][0]
    if pd.isna(df.at[at, "grade_pct"]):
        return None
    origin = df.at[at, "chainage_start_m"]
    points = [(origin, 0.0)]
    i = at
    while i in df.index and df.at[i, "chainage_start_m"] == points[-1][0] \
            and pd.notna(df.at[i, "grade_pct"]) and points[-1][0] < origin + after_m:
        points.append((df.at[i, "chainage_end_m"],
                       points[-1][1] + df.at[i, "length_m"] * df.at[i, "grade_pct"] / 100))
        i += 1
    i = at - 1
    while i in df.index and df.at[i, "chainage_end_m"] == points[0][0] \
            and pd.notna(df.at[i, "grade_pct"]) and points[0][0] > origin - before_m:
        points.insert(0, (df.at[i, "chainage_start_m"],
                          points[0][1] - df.at[i, "length_m"] * df.at[i, "grade_pct"] / 100))
        i -= 1
    return pd.DataFrame(points, columns=["distance_m", "height_m"])
