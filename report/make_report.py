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
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from engine.classify import advisory_speed, load_table, required_distances
from report.route_data import (STATUS_LABEL, ContractError, length_m, load_route, midpoint, runs,
                               street_view_url)
from report.validation import score_sheet

HERE = Path(__file__).resolve().parent
STATUS_COLOR = {"overtake_ok": "#0ca30c", "no_overtaking": "#f0a000", "ssd_deficit": "#d03b3b"}
STATUS_WIDTH = {"overtake_ok": 2, "no_overtaking": 3.5, "ssd_deficit": 5}  # readable in b/w print
INK, MUTED, RULE, PANEL = "#1b2733", "#5b6875", "#d5dbe1", "#f3f5f7"
WIDTH = A4[0] - 36 * mm

STRAIGHT_RADIUS_M = 9999  # the engine writes this for straight road

# Cost quantities. These are our planning assumptions, stated in the report.
LINE_WIDTH_M, LINES, STUD_SPACING_M, SIGNS_PER_STRETCH, CHEVRON_SPACING_M = 0.15, 2, 6, 2, 20

# IRC:35-2015 Table 4.1: (speed up to, minimum visibility distance in m)
IRC35_MVD = [(50, 75), (65, 120), (80, 170), (math.inf, 240)]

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
    """Join touching segments of one status into spots and return the worst ones."""
    spots = []
    for status in ("ssd_deficit", "no_overtaking"):
        for group in runs(segments, lambda s: s["status"] == status):
            spots.append({"segments": group, "worst": max(group, key=severity)})
    spots.sort(key=lambda s: severity(s["worst"]), reverse=True)
    return spots[:count]


def below_irc35(seg):
    limit = next(mvd for speed, mvd in IRC35_MVD if seg["design_speed_kmph"] <= speed)
    return seg["available_sd_m"] < limit


def load_rates(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return {r["item"]: float(r["rate_rs"]) for r in rows}, rows


def quantities(segments):
    """Turn the recommendation text into quantities, one treatment per touching stretch."""
    def stretches(*words):
        return runs(segments, lambda s: any(w in s["recommendation"].lower() for w in words))

    lines = sum(length_m(g) for g in stretches("yellow", "centre line"))
    signs = SIGNS_PER_STRETCH * (len(stretches("overtaking sign")) + len(stretches("advisory")))
    chevrons = sum(max(4, math.ceil(length_m(g) / CHEVRON_SPACING_M))
                   for g in stretches("chevron"))
    return {"marking": lines * LINES * LINE_WIDTH_M, "stud": math.ceil(lines / STUD_SPACING_M),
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
        contextily.add_basemap(ax, crs="EPSG:4326", source=provider, attribution_size=5)
        return "Base map: OpenStreetMap contributors (ODbL)"
    except Exception as error:  # no internet, no contextily, tile server down
        print(f"Warning: no base map ({type(error).__name__}: {error}). Using a plain background.")
        return None


def draw_map(segments, spots, basemap):
    points = [p for s in segments for p in s["coords"]]
    lons, lats = [p[0] for p in points], [p[1] for p in points]
    mid_lat = (min(lats) + max(lats)) / 2
    squash = math.cos(math.radians(mid_lat))
    # frame the route in the box, keeping the true shape
    fig_w, fig_h = 7.0, 4.3
    span_x = max((max(lons) - min(lons)) * squash, 1e-4) * 1.12
    span_y = max(max(lats) - min(lats), 1e-4) * 1.2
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

    # number the worst spots, pushing labels off the road and away from each other
    placed = []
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
    for seg, name, end in ((segments[0], "Start", 0), (segments[-1], "End", -1)):
        ax.annotate(name, seg["coords"][end], xytext=(0, -13), textcoords="offset points",
                    ha="center", fontsize=8, color=INK, zorder=8)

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
    top = 1.35 * max(s["required_osd_m"] for s in segments)
    for status in STATUS_LABEL:
        group = [s for s in segments if s["status"] == status]
        ax.bar([s["chainage_start_m"] / 1000 for s in group],
               [min(s["available_sd_m"], top) for s in group],
               width=[(s["chainage_end_m"] - s["chainage_start_m"]) / 1000 for s in group],
               align="edge", color=STATUS_COLOR[status], label=STATUS_LABEL[status])
    edges = [s["chainage_start_m"] / 1000 for s in segments]
    edges.append(segments[-1]["chainage_end_m"] / 1000)
    for key, name, style in (("required_osd_m", "needed to overtake", "--"),
                             ("required_ssd_m", "needed to stop", "-")):
        values = [s[key] for s in segments]
        ax.step(edges, values + values[-1:], where="post", color=INK, lw=1.2, ls=style, label=name)
    ax.set_xlim(edges[0], edges[-1])
    ax.set_ylim(0, top)
    ax.set_xlabel("Distance along route (km)", fontsize=8, color=MUTED)
    ax.set_ylabel("Sight distance (m)", fontsize=8, color=MUTED)
    ax.tick_params(labelsize=8, colors=MUTED, length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(RULE)
    fig.legend(loc="outside upper center", ncols=5, fontsize=7.5, frameon=False)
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


def spots_table(spots, rates):
    rows, extra = [], []
    for number, spot in enumerate(spots, 1):
        group, worst = spot["segments"], spot["worst"]
        lat, lon = midpoint(worst)
        rule = "to stop" if worst["status"] == "ssd_deficit" else "to overtake"
        needed = worst["available_sd_m"] + shortfall(worst)
        speeds = [s["advisory_speed_kmph"] for s in group if s["advisory_speed_kmph"] is not None]
        fix = worst["recommendation"]
        if speeds and "km/h" not in fix:
            fix += f". Advise {min(speeds)} km/h"
        url = escape(street_view_url(worst), {'"': "&quot;"})
        rows.append([
            para(number, CELL),
            para(f"{group[0]['chainage_start_m'] / 1000:.1f} to "
                 f"{group[-1]['chainage_end_m'] / 1000:.1f}", CELL),
            Paragraph(f'<link href="{url}" color="#1f5fbf">{lat:.5f}, {lon:.5f}</link>', CELL),
            para(f"{worst['available_sd_m']:.0f} m of {needed:.0f} m needed {rule}", CELL),
            para(f"{shortfall(worst):.0f} m", CELL),
            para(fix, CELL),
            para(rupees(cost(group, rates)), CELL),
        ])
        extra.append(("LINEBEFORE", (0, number), (0, number), 4, STATUS_COLOR[worst["status"]]))
    widths = [w * mm for w in (9, 20, 27, 33, 17, 45, 23)]
    return table(["#", "Chainage (km)", "Worst point (lat, lon)", "Sight distance", "Shortfall",
                  "Recommended fix", "Rough cost"], rows, widths, extra)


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
        notes += f"{sheet['unclear']} more could not be judged from imagery and are not counted."
    else:
        block = summary["validation"]
        checked, matches, notes = block["segments_checked"], block["matches"], block["notes"]
    if not checked:
        return "No segments have been checked yet, so accuracy on the ground is not known."
    return (f"{matches} of {checked} segments checked in street-level imagery matched the "
            f"prediction ({100 * matches / checked:.0f}%). {notes}")


def build(summary, segments, out, rate_rows, rates, table_irc, sample=False, basemap=False,
          sheet=None):
    flagged = [s for s in segments if is_flagged(s)]
    red_runs = runs(segments, lambda s: s["status"] == "ssd_deficit")
    spots = dangerous_spots(segments)
    total = length_m(segments)
    notes = check_table(segments, summary["limitations"], table_irc)
    for note in notes:
        print("Warning:", note)
    route_map, map_credit = draw_map(segments, spots, basemap)

    # Page 1: the answer
    story = [
        para("Sight distance safety audit", H1),
        para(f"{summary['route_name']}  |  {km(total)}  |  {date.today():%d %B %Y}", BODY),
        para(f"Drivers cannot see far enough to overtake safely on {km(length_m(flagged))} of this "
             f"{km(total)} route ({100 * length_m(flagged) / total:.0f}%). At {len(red_runs)} "
             "spots they cannot even see far enough to stop at the design speed. "
             "Lines, signs and speed advice at these places are a low-cost first step."),
        Spacer(1, 4),
        number_tiles([
            (km(length_m(flagged)), "where overtaking is unsafe"),
            (str(len(red_runs)), "spots too short to stop in"),
            (km(length_m([s for s in segments if below_irc35(s)])),
             "below the IRC:35 limit for no-overtaking lines"),
            (rupees(cost(segments, rates)), "rough cost to treat the whole route"),
        ]),
        Spacer(1, 8), route_map,
        para(f"Numbers mark the {len(spots)} most dangerous spots, listed on the next page. "
             + (map_credit or "Plain background, not a surveyed map."), SMALL),
        PageBreak(),
    ]

    # Page 2: what to fix
    story += [
        para(f"The {len(spots)} most dangerous spots", H2),
        para("Spots where a driver cannot stop in time come first (red bar), then places where only "
             "overtaking is unsafe (amber bar). Within each group, the largest share of missing "
             "sight distance ranks highest. Coordinates open Google Street View.", BODY),
        spots_table(spots, rates) if spots else para("No dangerous spots were found."),
        para("Sight distance along the route", H2), draw_profile(segments),
        para("Bars are cut off at the top of the chart where the view is longer.", SMALL),
        PageBreak(),
    ]

    # Page 3: how far to trust it
    q = quantities(segments)
    story += [
        para("How the numbers were made", H2),
        para("The road line comes from OpenStreetMap and the ground height from a free satellite "
             "terrain model. For each segment the tool works out how far a driver can see around "
             "the curve and over the crest, and keeps the shorter of the two. It compares this with "
             "the distances in the Indian standard IRC:66-1976 at the design speed. If the driver "
             "cannot see far enough to overtake, the segment is amber. "
             "If the driver cannot see far enough to stop, it is "
             "red and gets an advisory speed, the highest speed at which the driver could still "
             "stop within the distance seen."),
        para("IRC:35-2015 (clause 4.3.4, Table 4.1) sets shorter distances for painting "
             "no-overtaking lines than IRC:66 sets for safe overtaking, for example 170 m against "
             "470 m at 80 km/h. Stretches below the IRC:35 limit should be marked first. The other "
             "amber stretches need an engineer's decision."),
        para("Validation", H2), para(validation_text(summary, sheet)),
        para("Assumptions", H2),
        *bullets(assumption_text(k, v) for k, v in summary["assumptions"].items()),
        para("Limitations", H2),
        *bullets(summary["limitations"]),
        *bullets(["This is a desk study to decide where to look first. A site visit is needed "
                  "before any work."]),
        *bullets(f"Data check: {n}." for n in notes),
        KeepTogether([
            para("Rough cost", H2),
            table(["Item", "Quantity", "Rate", "Cost", "Source of rate"],
                  [[para(r["item"].capitalize(), CELL),
                    para(f"{q[r['item']]:,.0f} {r['unit']}", CELL),
                    para(f"Rs {float(r['rate_rs']):,.2f}", CELL),
                    para(rupees(q[r["item"]] * float(r["rate_rs"])), CELL),
                    para(r["source"], CELL)] for r in rate_rows],
                  [w * mm for w in (20, 26, 24, 26, 78)]),
            Spacer(1, 4),
            para(f"Assumes {LINES} lines each {LINE_WIDTH_M * 1000:.0f} mm wide, a stud every "
                 f"{STUD_SPACING_M} m, {SIGNS_PER_STRETCH} signs of each type per stretch, and a "
                 f"chevron every {CHEVRON_SPACING_M} m (at least 4). Excludes taxes, traffic "
                 "management and maintenance. Neighbouring spots can share signs, so spot costs do "
                 "not add up to the route total.", SMALL)]),
        para("Data and software credits", H2),
        *bullets(summary["data_sources"]),
        *bullets(["Road data (c) OpenStreetMap contributors, openstreetmap.org/copyright",
                  "Standards: IRC:66-1976, IRC:35-2015 (Indian Roads Congress)",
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
    parser.add_argument("--validation", type=Path, help="filled validation.csv to use in the report")
    parser.add_argument("--basemap", action="store_true", help="map tiles behind the route (online)")
    args = parser.parse_args()

    summary, segments = load_route(args.data, args.route)
    rates, rate_rows = load_rates(args.costs)
    sheet = None
    if args.validation:
        sheet = score_sheet(args.validation)
        if not set(sheet["seg_ids"]) <= {s["seg_id"] for s in segments}:
            sys.exit(f"Error: {args.validation} has segments that are not in {args.route}")
    sample = args.data.resolve().name == "sample_results"
    out = args.out or HERE / "output" / f"{args.route}_audit.pdf"
    build(summary, segments, out, rate_rows, rates, load_table(), sample, args.basemap, sheet)
    print(f"Wrote {out}")


if __name__ == "__main__":
    try:
        main()
    except (ContractError, FileNotFoundError, ValueError) as error:
        sys.exit(f"Error: {error}")
