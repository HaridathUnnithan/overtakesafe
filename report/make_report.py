"""Make the PDF sight-distance audit report for one route.

    python -m report.make_report --route NH744 --data sample_results
    python -m report.make_report --route NH744 --data results --basemap

Reads <route>_summary.json and <route>_segments.geojson (see CONTRACT.md).
"""
import argparse
import csv
import io
import math
import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import patheffects
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from engine.classify import advisory_speed, load_table, required_distances, status_for
from report.route_data import (STATUS_LABEL, ContractError, length_m, load_route, midpoint, runs,
                               street_view_url)
from report.validation import SHEET, TOLERANCE, load_worst_ten, score_sheet

HERE = Path(__file__).resolve().parent
STATUS_COLOR = {"overtake_ok": "#0ca30c", "no_overtaking": "#f0a000", "ssd_deficit": "#d03b3b"}
STATUS_WIDTH = {"overtake_ok": 2, "no_overtaking": 3.5, "ssd_deficit": 5}  # readable in b/w print
INK, MUTED, RULE, PANEL = "#1b2733", "#5b6875", "#d5dbe1", "#f3f5f7"
WIDTH = A4[0] - 36 * mm

STRAIGHT_RADIUS_M = 9999  # the engine writes this for straight road

CHART_TOP = 1.35  # the chart stops at this many times the overtaking distance

# Cost quantities. These are our planning assumptions, stated in the report.
LINE_WIDTH_M = 0.15  # one continuous line, IRC:35-2015 Table 4.3 and Fig. 4.5
STUD_SPACING_M = 6
SIGN_REPEAT_M = 400  # No Overtaking repeaters, IRC:73-2023 clause 5.4.3
CHEVRON_SPACING_M, MIN_CHEVRONS = 20, 10

# IRC:73-2023 clause 5.4.3: an overtaking zone is at least 3 x OSD long
ZONE_OSD_MULTIPLE = 3
SPOT_GAP_M = 300  # keep the top ten at different places, same rule as the dashboard

TILE_USER_AGENT = "sight-distance-audit-report/1.0"

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5,
                      textColor=INK, spaceAfter=5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10.5, textColor=MUTED)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8, leading=10, spaceAfter=0)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=20, leading=24)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=16,
                    spaceBefore=10, spaceAfter=5)
BIG = ParagraphStyle("big", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=20,
                     spaceAfter=1)


# ---------- numbers ----------

def is_flagged(seg):
    return seg["status"] != "overtake_ok"


def shortfall(seg):
    """Metres missing against the rule the segment fails."""
    needed = seg["required_ssd_m"] if seg["status"] == "ssd_deficit" else seg["required_osd_m"]
    return needed - seg["available_sd_m"]


def severity(seg):
    """Red always ranks above amber; within a colour, by share of the distance missing."""
    red = seg["status"] == "ssd_deficit"
    return red, shortfall(seg) / (seg["required_ssd_m"] if red else seg["required_osd_m"])


def dangerous_spots(segments, count=10):
    """The worst places, each with its touching neighbours of the same status.

    A flagged stretch can run for kilometres, so spots are built around single worst segments.
    """
    spots = []
    for i in sorted((i for i, s in enumerate(segments) if is_flagged(s)),
                    key=lambda i: severity(segments[i]), reverse=True):
        worst = segments[i]
        if any(abs(worst["chainage_start_m"] - s["worst"]["chainage_start_m"]) < SPOT_GAP_M
               for s in spots):
            continue
        near = [s for s in segments[max(0, i - 1):i + 2] if s["status"] == worst["status"]]
        spots.append({"segments": near, "worst": worst})
        if len(spots) == count:
            break
    return spots


def overtaking_zones(segments):
    """Green stretches long enough to be a real overtaking zone."""
    return [g for g in runs(segments, lambda s: not is_flagged(s))
            if length_m(g) >= ZONE_OSD_MULTIPLE * max(s["required_osd_m"] for s in g)]


def lengths_at_speed(segments, table, speed):
    """Metres of each status if everyone drove at this speed."""
    ssd, osd = required_distances(table, speed)
    totals = dict.fromkeys(STATUS_LABEL, 0)
    for s in segments:
        totals[status_for(s["available_sd_m"], ssd, osd)] += length_m([s])
    return totals


def load_clearance_runs(folder, extra_path, route_id, assumed, red_m):
    """Red km with other clearances: [(clearance, km), ...], or [] if they do not fit these results.

    The engine writes <route>_clearance.csv. extra_path holds runs made by hand with other values.
    """
    found = {}
    engine_file = Path(folder) / f"{route_id}_clearance.csv"
    if engine_file.exists():
        with open(engine_file, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                length = float(row["chainage_end_m"]) - float(row["chainage_start_m"])
                for key in row:
                    if key.startswith("status_"):
                        metres = float(key.removeprefix("status_").removesuffix("m"))
                        found[metres] = found.get(metres, 0) + length * (row[key] == "ssd_deficit") / 1000
    with open(extra_path, newline="", encoding="utf-8") as f:
        extra = {float(r["clearance_m"]): float(r["red_km"]) for r in csv.DictReader(f)
                 if r["route_id"] == route_id}
    for name, runs_found in ((engine_file, found), (extra_path, extra)):
        if runs_found and abs(runs_found.get(assumed, math.inf) - red_m / 1000) > 0.05:
            print(f"Warning: {name} does not fit these results, so it is left out. Run it again.")
            runs_found.clear()
    return sorted((extra | found).items())


def load_rates(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return {r["item"]: float(r["rate_rs"]) for r in rows}, rows


def quantities(segments):
    """Turn the recommendation text into quantities, one treatment per touching stretch."""
    def stretches(words):
        return [length_m(g) for g in
                runs(segments, lambda s: words in s["recommendation"].lower())]

    lines = sum(stretches("centre line"))
    signs = sum(2 * math.ceil(m / SIGN_REPEAT_M) for m in stretches("overtaking sign"))
    signs += 2 * len(stretches("advisory speed"))
    chevrons = sum(max(MIN_CHEVRONS, math.ceil(m / CHEVRON_SPACING_M))
                   for m in stretches("chevron"))
    return {"marking": lines * LINE_WIDTH_M, "stud": math.ceil(lines / STUD_SPACING_M),
            "sign": signs, "chevron": chevrons}


def cost(segments, rates):
    return sum(q * rates[item] for item, q in quantities(segments).items())


def rupees(amount):
    if amount >= 1e7:
        return f"Rs {amount / 1e7:.1f} crore"
    if amount >= 1e5:
        return f"Rs {amount / 1e5:.1f} lakh"
    return f"Rs {round(amount, -3):,.0f}"


def check_table(segments, limitations, table):
    """List places where the results do not fit irc_table.json, e.g. made before it was corrected."""
    old = [s["seg_id"] for s in segments if any(
        abs(given - needed) > 0.1 for given, needed in zip(
            (s["required_ssd_m"], s["required_osd_m"]),
            required_distances(table, s["design_speed_kmph"])))]
    fast = [s["seg_id"] for s in segments if s["status"] == "ssd_deficit" and (
        s["advisory_speed_kmph"] is None
        or s["advisory_speed_kmph"] > advisory_speed(table, s["available_sd_m"]))]
    notes = []
    if old:
        notes.append(f"{len(old)} segment(s) use required distances that differ from "
                     f"irc_table.json, first {old[0]}. Run the engine again")
    if fast:
        notes.append(f"{len(fast)} segment(s) have an advisory speed that is missing or too fast, "
                     f"first {fast[0]}")
    # the engine already says this in newer results
    if not table["values_verified"] and not any("not yet verified" in x for x in limitations):
        notes.append("the required sight distances in irc_table.json are not verified yet")
    return notes


# ---------- pictures ----------

def to_image(fig, width):
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=200, facecolor="white")
    w, h = fig.get_size_inches()
    plt.close(fig)
    buffer.seek(0)
    return Image(buffer, width=width, height=width * h / w)


def status_legend():
    return [Line2D([], [], color=STATUS_COLOR[s], lw=STATUS_WIDTH[s], label=STATUS_LABEL[s])
            for s in STATUS_LABEL]


def add_basemap(ax):
    """Draw web map tiles behind the route. Returns the credit line, or None if it failed."""
    try:
        import contextily
        provider = contextily.providers.OpenStreetMap.Mapnik
        # OpenStreetMap refuses contextily's own name and sends "Access blocked" tiles instead
        contextily.add_basemap(ax, crs="EPSG:4326", source=provider, attribution=False,
                               headers={"user-agent": TILE_USER_AGENT})
        return "Base map: © OpenStreetMap contributors (ODbL)"  # the legend covered it on the map
    except Exception as error:  # no internet, no contextily, tile server down
        print(f"Warning: no base map ({type(error).__name__}: {error}). Using a plain background.")
        return None


def draw_map(segments, spots, basemap):
    points = [p for s in segments for p in s["coords"]]
    lons, lats = [p[0] for p in points], [p[1] for p in points]
    mid_lat = (min(lats) + max(lats)) / 2
    squash = math.cos(math.radians(mid_lat))
    # frame the route in the box, keeping the true shape
    fig_w = 7.0
    span_x = max((max(lons) - min(lons)) * squash, 1e-4) * 1.12
    span_y = max(max(lats) - min(lats), 1e-4) * 1.45  # room for the number labels
    fig_h = min(4.0, max(3.0, fig_w * span_y / span_x))
    span_y = max(span_y, span_x * fig_h / fig_w)
    span_x = max(span_x, span_y * fig_w / fig_h)
    mid_lon = (min(lons) + max(lons)) / 2

    fig = plt.figure(figsize=(fig_w, fig_h))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor(PANEL)
    ax.set_xlim(mid_lon - span_x / squash / 2, mid_lon + span_x / squash / 2)
    ax.set_ylim(mid_lat - span_y / 2, mid_lat + span_y / 2)
    ax.set_aspect(1 / squash)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color(RULE)
    credit = add_basemap(ax) if basemap else None

    for status in STATUS_LABEL:  # green first, red on top
        ax.add_collection(LineCollection(
            [s["coords"] for s in segments if s["status"] == status],
            colors=STATUS_COLOR[status], linewidths=STATUS_WIDTH[status], capstyle="round",
            zorder=3 + list(STATUS_LABEL).index(status)))

    # kilometre marks, so places on the map can be found in the tables
    halo = [patheffects.withStroke(linewidth=2.5, foreground="white")]
    first, last = segments[0], segments[-1]
    step = 5000 if last["chainage_end_m"] - first["chainage_start_m"] > 8000 else 500
    marks = [(first["coords"][0], first["chainage_start_m"]),
             (last["coords"][-1], last["chainage_end_m"])]
    for at in range(0, int(last["chainage_end_m"] - step / 2), step):
        if at > first["chainage_start_m"] + step / 2:
            seg = min(segments, key=lambda s: abs(s["chainage_start_m"] - at))
            marks.append((seg["coords"][0], at))
    placed = []
    for (lon, lat), at in marks:
        x0, y0 = ax.transData.transform((lon, lat)) * 72 / fig.dpi
        placed += [(x0 + dx, y0 - 12) for dx in (-9, 0, 9)]  # keep spot numbers off the label
        ax.plot(lon, lat, "o", ms=4.5, mfc="white", mec=INK, zorder=7)
        ax.annotate(f"km {at / 1000:.1f}".replace(".0", ""), (lon, lat), xytext=(0, -14),
                    textcoords="offset points", ha="center", fontsize=7.5, color=INK, zorder=8,
                    path_effects=halo)

    # number the worst spots, pushing labels off the road and away from each other
    for number, spot in enumerate(spots, 1):
        lat, lon = midpoint(spot["worst"])
        x0, y0 = ax.transData.transform((lon, lat)) * 72 / fig.dpi
        for distance, angle in ((d, a) for d in (18, 28, 40, 54) for a in range(90, 450, 45)):
            dx = distance * math.cos(math.radians(angle))
            dy = distance * math.sin(math.radians(angle))
            if all(math.dist((x0 + dx, y0 + dy), p) > 17 for p in placed):
                break
        placed.append((x0 + dx, y0 + dy))
        ax.annotate(str(number), (lon, lat), xytext=(dx, dy), textcoords="offset points",
                    ha="center", va="center", fontsize=8, fontweight="bold", color="white",
                    bbox={"boxstyle": "circle,pad=0.25", "fc": INK, "ec": "white"},
                    arrowprops={"arrowstyle": "-", "color": INK, "lw": 0.8}, zorder=8)
    # scale bar: the longest round length under a quarter of the width
    metres_wide = span_x * 111_320
    bar = max(b for b in (50, 100, 200, 500, 1000, 2000, 5000, 10_000, 20_000)
              if b < metres_wide / 4 or b == 50)
    share = bar / metres_wide
    ax.plot([0.97 - share, 0.97], [0.04, 0.04], transform=ax.transAxes, color=INK, lw=2)
    ax.text(0.97 - share / 2, 0.055, f"{bar / 1000:g} km", transform=ax.transAxes,
            ha="center", fontsize=8, color=INK)
    ax.annotate("N", (0.97, 0.96), (0.97, 0.86), xycoords="axes fraction", ha="center",
                fontsize=9, color=INK, arrowprops={"arrowstyle": "->", "color": INK})
    corner = [ax.transAxes.inverted().transform(ax.transData.transform(p)) for p in points]
    clear = not any(x < 0.27 and y > 0.78 for x, y in corner)
    ax.legend(handles=status_legend(), loc="upper left" if clear else "lower left",
              fontsize=8, framealpha=0.95, edgecolor=RULE)
    return to_image(fig, WIDTH), credit


def draw_profile(segments):
    """Available sight distance along the route against the two required distances."""
    fig, ax = plt.subplots(figsize=(7, 2.5), constrained_layout=True)
    # stay on one scale: long clear views are cut at the top of the chart
    top = CHART_TOP * max(s["required_osd_m"] for s in segments)
    for status in STATUS_LABEL:
        group = [s for s in segments if s["status"] == status]
        ax.bar([s["chainage_start_m"] / 1000 for s in group],
               [min(s["available_sd_m"], top) for s in group],
               width=[(s["chainage_end_m"] - s["chainage_start_m"]) / 1000 for s in group],
               align="edge", color=STATUS_COLOR[status])
    edges = [s["chainage_start_m"] / 1000 for s in segments]
    edges.append(segments[-1]["chainage_end_m"] / 1000)
    for key, style in (("required_osd_m", "--"), ("required_ssd_m", "-")):
        values = [s[key] for s in segments]
        ax.step(edges, values + values[-1:], where="post", color=INK, lw=1.2, ls=style)
    ax.set_xlim(edges[0], edges[-1])
    ax.set_ylim(0, top)
    ax.set_xlabel("Distance along route (km)", fontsize=8, color=MUTED)
    ax.set_ylabel("Sight distance (m)", fontsize=8, color=MUTED)
    ax.tick_params(labelsize=8, colors=MUTED, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(RULE)
    # own handles: a colour with no segments would get the wrong swatch
    handles = [Patch(color=STATUS_COLOR[s], label=STATUS_LABEL[s]) for s in STATUS_LABEL]
    handles += [Line2D([], [], color=INK, lw=1.2, ls=ls, label=name)
                for name, ls in (("needed to overtake", "--"), ("needed to stop", "-"))]
    fig.legend(handles=handles, loc="outside upper center", ncols=5, fontsize=7.5, frameon=False)
    return to_image(fig, WIDTH)


# ---------- page parts ----------

def para(text, style=BODY):
    return Paragraph(escape(str(text)), style)


def bullets(items):
    return [Paragraph(f"&bull;&nbsp; {escape(str(i))}", BODY) for i in items]


def table(header, rows, widths, extra=()):
    style = [("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 4),
             ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 4), *extra]
    return Table([[para(h, HEAD) for h in header]] + rows, colWidths=widths, repeatRows=1,
                 style=TableStyle(style))


def number_tiles(tiles):
    cells = [[para(value, BIG), para(label, SMALL)] for value, label in tiles]
    return Table([cells], colWidths=[WIDTH / len(tiles)] * len(tiles), style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PANEL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEAFTER", (0, 0), (-2, -1), 3, colors.white), ("TOPPADDING", (0, 0), (-1, -1), 7)]))


def km(metres):
    return f"{metres / 1000:.1f} km"


def percent(share):
    """Whole percent, without rounding a small rest away to 0% or 100%."""
    if 0 < share < 0.01:
        return "under 1%"
    return "over 99%" if 0.99 < share < 1 else f"{100 * share:.0f}%"


def cause(seg):
    """What limits the view at this segment."""
    if seg["vertical_sd_m"] < seg["horizontal_sd_m"]:
        return "Crest"
    if seg["curve_radius_m"] >= STRAIGHT_RADIUS_M:
        return "Bend"
    return f"Bend, radius {seg['curve_radius_m']:.0f} m"


SEEN = {"blocked": "Street View: view blocked", "partly open": "Street View: partly open",
        "unclear": "Street View: could not tell", "open": "Street View: OPEN"}


def false_alarm(spot, looks):
    return looks.get(spot["worst"]["seg_id"], {}).get("view") == "open"


def spots_table(spots, rates, looks):
    rows, extra = [], []
    for number, spot in enumerate(spots, 1):
        group, worst = spot["segments"], spot["worst"]
        lat, lon = midpoint(worst)
        rule = "to stop" if worst["status"] == "ssd_deficit" else "to overtake"
        needed = worst["available_sd_m"] + shortfall(worst)
        look, alarm = looks.get(worst["seg_id"]), false_alarm(spot, looks)
        url = escape(street_view_url(worst), {'"': "&quot;"})
        rows.append([
            para(number, CELL),
            para(f"{group[0]['chainage_start_m'] / 1000:.1f} to "
                 f"{group[-1]['chainage_end_m'] / 1000:.1f}", CELL),
            Paragraph(f'<link href="{url}" color="#1f5fbf">{lat:.5f}, {lon:.5f}</link>'
                      + (f"<br/>{SEEN[look['view']]}" if look else ""), CELL),
            para(cause(worst), CELL),
            para(f"Sees {worst['available_sd_m']:.0f} m, needs {needed:.0f} m {rule}", CELL),
            para(f"{shortfall(worst):.0f} m", CELL),
            para("Likely false alarm: the view is open in Street View. Measure it on site before any "
                 "work." if alarm else worst["recommendation"], CELL),
            para("Not counted" if alarm else rupees(cost(group, rates)), CELL),
        ])
        extra.append(("LINEBEFORE", (0, number), (0, number), 4, STATUS_COLOR[worst["status"]]))
    widths = [w * mm for w in (8, 17, 25, 20, 25, 17, 43, 19)]
    return table(["#", "Chainage (km)", "Worst point", "View blocked by", "Sight distance",
                  "Shortfall", "Recommended fix", "Rough cost"], rows, widths, extra)


def speed_table(segments, table_irc, design_speed):
    speeds = sorted({r["speed_kmph"] for r in table_irc["rows"]} | {design_speed})
    total, rows = length_m(segments), []
    for speed in speeds:
        ssd, osd = required_distances(table_irc, speed)
        lengths = lengths_at_speed(segments, table_irc, speed)
        name = f"{speed:g} km/h" + (" (this audit)" if speed == design_speed else "")
        rows.append([para(name, CELL), para(f"{ssd:.0f} m", CELL), para(f"{osd:.0f} m", CELL)]
                    + [para(f"{km(lengths[s])} ({percent(lengths[s] / total)})", CELL)
                       for s in ("ssd_deficit", "no_overtaking", "overtake_ok")])
    return table(["If traffic drives at", "Needed to stop", "Needed to overtake",
                  "Cannot stop in time", "No overtaking", "Overtaking OK"],
                 rows, [w * mm for w in (36, 24, 27, 30, 29, 28)])


def clearance_text(clearance_runs, assumed):
    text = ("The clear view beside the road matters most. We assumed it reaches "
            f"{assumed:g} m from the centre line everywhere, which was not measured. ")
    if clearance_runs:
        shown = ", ".join(f"{red:.1f} km with {c:g} m" for c, red in clearance_runs)
        text += f"Running the tool with other values, drivers cannot stop in time on {shown}. "
    return text + "Measure this first on site."


def key_assumptions_text(segments, table_irc, clearance_runs, clearance, design):
    """Page 1 warning: the red length depends on two assumed numbers."""
    total = length_m(segments)
    speeds = [r["speed_kmph"] for r in table_irc["rows"]]
    near = [max((v for v in speeds if v < design), default=None),
            min((v for v in speeds if v > design), default=None)]
    by_speed = " and ".join(
        f"{percent(lengths_at_speed(segments, table_irc, v)['ssd_deficit'] / total)} at {v:g} km/h"
        for v in near if v)
    text = (f"These figures depend on two assumptions: a speed of {design:g} km/h, and a clear view "
            f"up to {clearance:g} m from the centre line. The share where drivers cannot stop would "
            f"be {by_speed}.")
    others = [f"{red:.1f} km with {c:g} m" for c, red in clearance_runs if c != clearance]
    if others:
        text += f" The length would be {' and '.join(others)} of clear view."
    return text


def segment_table(segments):
    header = ["Segment", "From (m)", "To (m)", "Available (m)", "To stop (m)", "To overtake (m)",
              "Curve radius (m)", "Grade (%)", "Status", "Advisory (km/h)", "Confidence"]
    rows, extra = [], []
    for i, s in enumerate(segments, 1):
        rows.append([s["seg_id"], s["chainage_start_m"], s["chainage_end_m"],
                     f"{s['available_sd_m']:.0f}", s["required_ssd_m"], s["required_osd_m"],
                     "-" if s["curve_radius_m"] >= STRAIGHT_RADIUS_M else f"{s['curve_radius_m']:.0f}",
                     f"{s['grade_pct']:.1f}",
                     STATUS_LABEL[s["status"]],
                     "-" if s["advisory_speed_kmph"] is None else s["advisory_speed_kmph"],
                     s["confidence"]])
        extra.append(("LINEBEFORE", (0, i), (0, i), 3, STATUS_COLOR[s["status"]]))
    extra += [("FONTSIZE", (0, 1), (-1, -1), 6.5), ("LEADING", (0, 1), (-1, -1), 8),
              ("TEXTCOLOR", (0, 1), (-1, -1), INK),
              ("TOPPADDING", (0, 1), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 1), (-1, -1), 1.5)]
    widths = [w * mm for w in (21, 12, 12, 16, 12, 17, 13, 11, 26, 15, 19)]
    return table(header, rows, widths, extra)


def assumption_text(key, value):
    """Turn a key such as eye_height_m into 'Eye height: 1.2 m'."""
    if key == "object_height_m":  # the stopping check uses a lower object, given in the limitations
        return f"Object height for overtaking: {value} m"
    for ending, unit in (("_kmph", " km/h"), ("_m", " m"), ("_pct", "%")):
        if key.endswith(ending):
            key, value = key[:-len(ending)], f"{value}{unit}"
    return f"{key.replace('_', ' ').capitalize()}: {value}"


def validation_text(summary, sheet):
    if sheet:
        checked, matches = sheet["checked"], sheet["matches"]
        parts = "; ".join(f"{STATUS_LABEL.get(s, s)} {yes} of {total}"
                          for s, (yes, total) in sheet["by_status"].items())
        notes = f"By prediction: {parts}. " if parts else ""
        if sheet["unclear"]:
            notes += f"{sheet['unclear']} more could not be judged and are not counted. "
        if sheet["blank"]:
            notes += (f"Only {checked + sheet['unclear']} of the {sheet['rows']} chosen segments have been "
                      f"checked so far; {sheet['blank']} are still to do. ")
        notes += "Checked by: " + "; ".join(
            f"{name}, {n} segments" for name, n in sheet["by_checker"].items()) + "."
    else:
        block = summary["validation"]
        checked, matches, notes = block["segments_checked"], block["matches"], block["notes"]
    if not checked:
        return ("This route is not validated. No segments have been checked against street-level imagery "
                "or on site, so accuracy on the ground is not known.")
    text = (f"{matches} of {checked} segments checked in street-level imagery matched the "
            f"prediction. This is a count for a chosen sample, not an accuracy figure. {notes}")
    if sheet:
        text += (" Distances were estimated from the images and can be off by about a quarter. Amber "
                 "covers a wide range of distances, so an amber match is weak evidence.")
        if any("AI" in name for name in sheet["by_checker"]):
            text += " An AI did these checks, not a person, so a person should repeat some of them."
        if sheet["strict"] != sheet["by_status"]:
            text += (f" Distances up to {TOLERANCE:.0%} past a limit still count as a match. Without that "
                     "allowance the counts are " + "; ".join(
                         f"{STATUS_LABEL.get(s, s)} {yes} of {total}"
                         for s, (yes, total) in sheet["strict"].items()) + ".")
        blind = len(sheet["blind_km"])
        if blind:
            text += (f" {blind} of the {sheet['rows']} were checked without opening the prediction for that spot, "
                     f"though the checker knew the route totals and the earlier results: "
                     f"{sheet['blind'][0]} of {sheet['blind'][1]} matched. They are "
                     f"at km {', '.join(f'{km:.1f}' for km in sheet['blind_km'])}.")
        if sheet["rows"] - sheet["blank"] > blind:
            text += (f" For the other {sheet['rows'] - sheet['blank'] - blind}, the checker had already "
                     "seen the prediction, which can bias the reading.")
    return text


def worst_ten_text(spots, looks):
    """The quick look by eye at the worst spots. Says how it was done, and is not a match %."""
    seen = [(s, looks[s["worst"]["seg_id"]]["view"]) for s in spots if s["worst"]["seg_id"] in looks]
    if not seen:
        return None

    def places(view):
        found = sorted(s["worst"]["chainage_start_m"] for s, v in seen if v == view)
        return ", ".join(f"km {m / 1000:.1f}" for m in found)

    count = f"all {len(spots)}" if len(seen) == len(spots) else f"{len(seen)} of the {len(spots)}"
    who = " and ".join(dict.fromkeys(looks[s["worst"]["seg_id"]]["checked_by"] for s, _ in seen))
    text = (f"{who} also looked at {count} worst spots in Street View. This "
            "was judged by eye from blurry, undated images and not measured, so it is not part of the "
            f"match figure. All are real bends. The view is clearly blocked at "
            f"{sum(v == 'blocked' for _, v in seen)}")
    for view, words in (("partly open", "partly open at"), ("unclear", "could not be judged at"),
                        ("open", "open, so a false alarm, at")):
        if places(view):
            text += f"; {words} {places(view)}"
    return text + "."


def build(summary, segments, out, rate_rows, rates, table_irc, sample=False, basemap=False,
          sheet=None, clearance_runs=(), looks=None):
    flagged = [s for s in segments if is_flagged(s)]
    red_runs = runs(segments, lambda s: s["status"] == "ssd_deficit")
    spots = dangerous_spots(segments)
    total = length_m(segments)
    notes = check_table(segments, summary["limitations"], table_irc)
    for note in notes:
        print("Warning:", note)
    marked = [s for s in segments if "centre line" in s["recommendation"].lower()]
    route_map, map_credit = draw_map(segments, spots, basemap)

    # Page 1: the answer
    red = length_m([s for s in segments if s["status"] == "ssd_deficit"])
    amber = length_m(flagged) - red
    zones = overtaking_zones(segments)
    design = summary["assumptions"]["design_speed_kmph"]
    clearance = summary["assumptions"]["lateral_clearance_m"]
    looks = looks or {}
    to_treat = [s for s in spots if not false_alarm(s, looks)]
    ten_cost = sum(cost(s["segments"], rates) for s in to_treat)
    zone_text = (f"Only {len(zones)} stretch(es) are long enough to overtake in safely."
                 if zones else "No stretch is long enough to overtake in safely.")
    story = [
        para("Sight distance safety audit", H1),
        para(f"{summary['route_name']}  |  {km(total)}  |  {date.today():%d %B %Y}  |  "
             "Desk study for the road authority", BODY),
        para(f"On {km(red)} of this {km(total)} route ({percent(red / total)}), a driver at "
             f"{design:g} km/h cannot see far enough to stop for something on the road. "
             + zone_text + (" That is common on hill roads (IRC:52-2019, clause 6.6.2), so the "
                            "places where drivers cannot stop come first."
                            if length_m(flagged) > 0.9 * total else "")),
        Spacer(1, 4),
        number_tiles([
            (km(red), f"cannot stop in time at {design:g} km/h, in {len(red_runs)} stretches"),
            (km(amber), "can stop, but cannot overtake safely"),
            (km(length_m(marked)), "needs a no-overtaking centre line (IRC:35-2015)"),
            (rupees(cost(segments, rates)), "rough cost to treat the whole route"),
        ]),
        Spacer(1, 6),
        para(key_assumptions_text(segments, table_irc, clearance_runs, clearance, design)),
        Spacer(1, 3), route_map,
        para(f"Black numbers are the {len(spots)} most dangerous spots, listed on the next page. "
             "Distances (km) run from the start of the study route, not from the official kilometre "
             "stones. " + (map_credit or "Plain background, not a surveyed map."), SMALL),
    ]
    if spots:
        story += [
            para("What to do first", H2),
            *bullets([
                f"Visit the {len(spots)} spots on the next page and measure the real sight distance.",
                f"Where the site visit agrees, treat them. Rough cost: {rupees(ten_cost)} for "
                + (f"all {len(spots)}" if len(to_treat) == len(spots)
                   else f"{len(to_treat)}, leaving out the likely false alarm") + ", excluding GST.",
                "Then work through the other red stretches in the appendix, and the amber ones last.",
            ])]
    story.append(PageBreak())

    # Page 2: what to fix
    cut_off = max(s["available_sd_m"] for s in segments) > CHART_TOP * max(
        s["required_osd_m"] for s in segments)
    story += [
        para(f"The {len(spots)} most dangerous spots", H2),
        para("Places where a driver cannot stop in time come first (red bar), then places where only "
             "overtaking is unsafe (amber bar). Within each group, the largest share of missing "
             "sight distance ranks highest. Each spot is at most about 300 m long. The coordinates "
             "open Google Street View.", BODY),
        spots_table(spots, rates, looks) if spots else para("No dangerous spots were found."),
        KeepTogether([
            para("Sight distance along the route", H2), draw_profile(segments),
            para("Bars are cut off at the top of the chart where the view is longer.", SMALL)
            if cut_off else Spacer(1, 1)]),
    ]

    # Page 3: how far to trust it
    q = quantities(segments)
    story += [
        para("What if traffic is faster or slower?", H2),
        speed_table(segments, table_irc, design),
        Spacer(1, 5),
        para("Drivers often go faster than the design speed. A speed survey would show which row "
             "applies."),
        para("How the numbers were made", H2),
        para("The road line comes from OpenStreetMap and the ground height from a free satellite "
             "terrain model. For each segment the tool works out how far a driver can see around "
             "the bend and over the crest, and keeps the shorter of the two. It compares this with "
             f"the distances in {table_irc['source']}."),
        *bullets([
            "Red: the driver cannot see far enough to stop. The advisory speed is the highest speed "
            "at which the driver could still stop.",
            "Amber: the driver can stop but cannot see far enough to overtake. IRC:73-2023 clause "
            "5.4.3 calls for No Overtaking signs here. The continuous centre line is added only below "
            "the shorter limit in IRC:35-2015, Table 4.1.",
            f"An overtaking zone must be at least {ZONE_OSD_MULTIPLE} times the overtaking distance "
            "long (IRC:73-2023, clause 5.4.3). Shorter green gaps are not counted as zones."]),
        para("How sure are we?", H2),
        para(validation_text(summary, sheet)),
        *([para(ten_text)] if (ten_text := worst_ten_text(spots, looks)) else []),
        para(clearance_text(clearance_runs, clearance)),
        para("Tight bends can also come from a road line drawn with few points, so check the shape of "
             "each spot in Street View before a visit. The confidence column in the appendix rates "
             "the terrain height only, not the bends."),
        para("Assumptions", H2),
        *bullets(assumption_text(k, v) for k, v in summary["assumptions"].items()),
        para("Limitations", H2),
        *bullets(summary["limitations"]),
        *bullets(["This is a desk study to decide where to look first. A site visit is needed "
                  "before any work"]),
        *bullets(f"Data check: {n}" for n in notes),
        KeepTogether([
            para("Rough cost for the whole route", H2),
            table(["Item", "Quantity", "Rate", "Cost", "Source of rate"],
                  [[para(r["item"].capitalize(), CELL),
                    para(f"{q[r['item']]:,.0f} {r['unit']}", CELL),
                    para(f"Rs {float(r['rate_rs']):,.2f}", CELL),
                    para(rupees(q[r["item"]] * float(r["rate_rs"])), CELL),
                    para(r["source"], CELL)] for r in rate_rows],
                  [w * mm for w in (20, 26, 24, 26, 78)]),
            Spacer(1, 4),
            para(f"That is about {rupees(cost(segments, rates) / (total / 1000))} per km. The cost per km "
                 f"depends mostly on the number of bends: this route needs about "
                 f"{q['chevron'] / (total / 1000):.0f} chevrons per km. A stretch with one treated bend "
                 "per km costs less."),
            para(f"Assumes one line {LINE_WIDTH_M * 1000:.0f} mm wide, a stud every "
                 f"{STUD_SPACING_M} m, No Overtaking signs in both directions at most "
                 f"{SIGN_REPEAT_M} m apart, 2 advisory speed signs per red stretch, and a chevron "
                 f"every {CHEVRON_SPACING_M} m (at least {MIN_CHEVRONS}). Excludes GST, traffic "
                 "management and maintenance. Kerala PWD rates should replace these.", SMALL)]),
        para("Data and software credits", H2),
        *bullets(summary["data_sources"]),
        *bullets(["Road data \u00a9 OpenStreetMap contributors, openstreetmap.org/copyright",
                  "Terrain: produced using Copernicus WorldDEM-30 \u00a9 DLR e.V. 2010-2014 and "
                  "\u00a9 Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the "
                  "European Union and ESA; all rights reserved",
                  "Standards (Indian Roads Congress): IRC:73-2023, IRC:35-2015, IRC:52-2019",
                  "Report made with ReportLab and Matplotlib"
                  + (" and contextily" if map_credit else "")]),
        PageBreak(),
        para("Appendix: all segments", H2), segment_table(segments),
    ]

    def decorate(canvas, doc):
        canvas.saveState()
        if sample:
            canvas.setFillColor(colors.HexColor("#d03b3b"))
            canvas.rect(0, A4[1] - 9 * mm, A4[0], 9 * mm, stroke=0, fill=1)
            canvas.setFillColor(colors.white)
            canvas.setFont("Helvetica-Bold", 9)
            canvas.drawCentredString(A4[0] / 2, A4[1] - 6 * mm,
                                     "SAMPLE DATA - NOT A REAL ROAD - DO NOT USE FOR DECISIONS")
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.setFont("Helvetica", 8)
        canvas.drawString(18 * mm, 10 * mm, f"OvertakeSafe audit: {summary['route_id']}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    out.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                      topMargin=16 * mm, bottomMargin=17 * mm, author="OvertakeSafe",
                      title=f"Sight distance safety audit: {summary['route_name']}",
                      ).build(story, onFirstPage=decorate, onLaterPages=decorate)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--route", required=True, help="route id, e.g. NH744")
    parser.add_argument("--data", type=Path, default=Path("results"), help="folder with the files")
    parser.add_argument("--out", type=Path, help="PDF path (default report/output/<route>_audit.pdf)")
    parser.add_argument("--costs", type=Path, default=HERE / "unit_costs.csv")
    parser.add_argument("--validation", type=Path, help="another filled sheet (default report/validation.csv)")
    parser.add_argument("--basemap", action="store_true", help="map tiles behind the route (online)")
    args = parser.parse_args()

    summary, segments = load_route(args.data, args.route)
    rates, rate_rows = load_rates(args.costs)
    sample = args.data.resolve().name == "sample_results"
    ids = {s["seg_id"] for s in segments}
    sheet, looks = None, {}
    if not sample:  # the sample road reuses the NH744 name, so real checks must stay out of it
        looks = load_worst_ten()
        own = score_sheet(SHEET)
        sheet = own if set(own["seg_ids"]) <= ids else None
    if args.validation:
        sheet = score_sheet(args.validation)
        if not set(sheet["seg_ids"]) <= ids:
            sys.exit(f"Error: {args.validation} has segments that are not in {args.route}")
    red = length_m([s for s in segments if s["status"] == "ssd_deficit"])
    clearance_runs = load_clearance_runs(args.data, HERE / "clearance_runs.csv", args.route,
                                         summary["assumptions"]["lateral_clearance_m"], red)
    out = args.out or HERE / "output" / f"{args.route}_audit.pdf"
    build(summary, segments, out, rate_rows, rates, load_table(), sample, args.basemap, sheet,
          clearance_runs, looks)
    print(f"Wrote {out}")


if __name__ == "__main__":
    try:
        main()
    except (ContractError, FileNotFoundError, ValueError) as error:
        sys.exit(f"Error: {error}")
