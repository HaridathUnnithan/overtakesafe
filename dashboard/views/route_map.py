"""Interactive map: segments coloured by status at the chosen speed, click one for its details."""
import html

import folium
import pandas as pd
import streamlit as st
from branca.element import MacroElement
from jinja2 import Template
from streamlit_folium import st_folium

from routes import STATUS, status_breakdown, status_runs
from speed_rule import at_speed, load_table
from ui import MUTED, chainage, number, page_header, radius, swatch
from views.segment import fix_label, show_segment

LINE_WEIGHT = {"overtake_ok": 5, "no_overtaking": 6, "ssd_deficit": 8}


class KeepPageStill(MacroElement):
    """Stop the browser scrolling the page when the map takes focus.

    Without this, pressing on a segment while the map is partly below the fold
    moves the map under the mouse, and the first click never opens its popup.
    Keyboard focus still works.
    """
    _template = Template("""
        {% macro script(this, kwargs) %}
        (function (box) {
            box.focus = () => HTMLElement.prototype.focus.call(box, {preventScroll: true});
            box.addEventListener("mousedown", (e) => {
                if (e.target.closest("path")) e.preventDefault();
            }, true);
        })({{ this._parent.get_name() }}.getContainer());
        {% endmacro %}
    """)


def show(route):
    page_header(route, "Sight-distance map")
    table = load_table()
    with st.container(border=True, key="card-controls"):
        controls, result = st.columns([2, 3], gap="large", vertical_alignment="center")
    with controls:
        speed, design = speed_slider(route, table)
    engine_status = route.segments["status"]
    route = at_speed(route, speed, table)
    title, detail = headline(route, speed)
    with result:
        st.header(title)
        st.markdown(detail)
        table_notes(table)
    if speed == design and (differ := int((engine_status != route.segments["status"]).sum())):
        st.warning(f"{differ} segments have a different status in the engine's file than the shared rule gives at "
                   f"{design} km/h. The engine may have used another table or design speed.", icon="⚠️")

    km = status_breakdown(route)["km"]
    shown = st.pills("Show", list(STATUS), selection_mode="multi", default=list(STATUS),
                     format_func=lambda s: f"{STATUS[s]['icon']} {STATUS[s]['label']}", key="map_statuses")
    st.markdown(" &emsp; ".join(f"{swatch(s)} <span style='color:{MUTED}'>{km[s]:.1f} km</span>" for s in STATUS),
                unsafe_allow_html=True)
    if not shown:
        st.info("Pick at least one status to see it on the map.")
    # The segments go in a separate layer, so a new speed recolours them without resetting the zoom.
    focus = st.session_state.get("map_focus")
    if focus not in set(route.segments["seg_id"]):
        focus = None
    if focus:
        st.button("Show the whole road", icon=":material/zoom_out_map:",
                  on_click=st.session_state.pop, args=("map_focus", None))
    clicked = st_folium(build_map(route, focus), feature_group_to_add=segment_layer(route, shown, speed),
                        height=620, use_container_width=True,
                        returned_objects=["last_active_drawing"], key=f"map-{route.id}-{focus}")
    st.caption("Click a segment for its numbers. Its road profile appears below the map. "
               "Map data © OpenStreetMap contributors (ODbL). Terrain map style © OpenTopoMap (CC-BY-SA).")
    seg_id = ((clicked.get("last_active_drawing") or {}).get("properties") or {}).get("seg_id") or focus
    if seg_id in set(route.segments["seg_id"]):
        show_segment(route, seg_id, speed)


def speed_slider(route, table):
    """Returns (chosen speed, design speed). Never goes outside the speeds the table covers."""
    low, high = max(40, int(table.speeds[0])), min(100, int(table.speeds[-1]))
    design = int(route.segments["design_speed_kmph"].mode().iloc[0])
    default = min(max(design, low), high)
    speed = st.slider("Vehicle speed (km/h)", low, high, default, step=1 if default % 5 else 5,
                      key=f"speed-{route.id}", help=f"Starts at this route's design speed, {design} km/h.")
    return speed, design


def headline(route, speed):
    """Leads with the red length: at higher speeds red spots grow and merge, so their count can fall."""
    totals = status_breakdown(route)
    red = int((status_runs(route)["status"] == "ssd_deficit").sum())
    title = f"At {speed} km/h, {totals.at['ssd_deficit', 'km']:.1f} km of {totals['km'].sum():.1f} km is red"
    where = f", in {red} spot{'' if red == 1 else 's'}" if red else ""
    return title, (f"On red road a driver cannot see far enough to stop{where}. "
                   f"There is too little view to overtake on {100 - totals.at['overtake_ok', 'pct']:.1f}% of the road "
                   "(amber and red together).")


def table_notes(table):
    if table.problem:
        st.caption(f"Using the dashboard's backup copy of the IRC table, because {table.problem}.")
    elif not table.verified:
        st.caption(f"Sight distances: {table.source}. The values are not verified yet.")
    else:
        st.caption(f"Sight distances: {table.source}.")


def build_map(route, focus=None, wheel_zoom=True):
    points = [point for line in route.segments["coordinates"] for point in line]
    lons, lats = [p[0] for p in points], [p[1] for p in points]
    bounds = [[min(lats), min(lons)], [max(lats), max(lons)]]

    m = folium.Map(tiles=None, control_scale=True, zoom_control=True, zoom_snap=0.5,
                   scrollWheelZoom=wheel_zoom)
    # Neither base map needs an API key. Both are drawn light, so a filter darkens them.
    m.get_root().header.add_child(folium.Element(
        "<style>.leaflet-container{background:#0d141c}.leaflet-tile-pane{filter:invert(1) hue-rotate(180deg) "
        "saturate(.35) brightness(.85) contrast(.92)}</style>"))
    folium.TileLayer("OpenStreetMap", name="Street map").add_to(m)
    folium.TileLayer("OpenTopoMap", name="Terrain map", show=False).add_to(m)

    # Dark casing under the colours keeps them readable on any base map.
    folium.PolyLine([[p[1], p[0]] for p in points], color="#05090d", weight=14, opacity=0.9,
                    interactive=False).add_to(m)
    for point, label, anchor in ((points[0], "Start", (60, 12)), (points[-1], "End", (-12, 12))):
        folium.CircleMarker(
            [point[1], point[0]], radius=6, color="#142b45", weight=2, fill=True, fill_color="#ffffff",
            fill_opacity=1).add_to(m)
        folium.Marker([point[1], point[0]], interactive=False, keyboard=False, icon=folium.DivIcon(
            icon_size=(48, 24), icon_anchor=anchor,
            html=f'<div style="font:700 13px/24px sans-serif;text-align:center;background:#fff;color:#142b45;'
                 f'border-radius:5px">{label}</div>')).add_to(m)
    if focus:
        seg = route.segments[route.segments["seg_id"] == focus].iloc[0]
        bounds = [[min(p[1] for p in seg.coordinates) - 0.004, min(p[0] for p in seg.coordinates) - 0.004],
                  [max(p[1] for p in seg.coordinates) + 0.004, max(p[0] for p in seg.coordinates) + 0.004]]
        folium.PolyLine([[p[1], p[0]] for p in seg.coordinates], color="#ffffff", weight=20, opacity=0.95,
                        interactive=False).add_to(m)
    folium.LayerControl(collapsed=True).add_to(m)
    KeepPageStill().add_to(m)
    m.fit_bounds(bounds, padding=(60, 20))   # room for the Start and End labels
    return m


def segment_layer(route, shown, speed):
    df = route.segments
    layer = folium.FeatureGroup(name="Segments")
    # Least severe first, so red is drawn on top where lines meet.
    for status, s in STATUS.items():
        part = df[df["status"] == status]
        if status not in shown or part.empty:
            continue
        features = [{"type": "Feature",
                     "geometry": {"type": "LineString", "coordinates": seg.coordinates},
                     "properties": {"seg_id": seg.seg_id, "popup": popup_html(seg, speed), "tip": tooltip_text(seg)}}
                    for seg in part.itertuples()]
        style = dict(color=s["color"], weight=LINE_WEIGHT[status], opacity=1)
        folium.GeoJson(
            {"type": "FeatureCollection", "features": features}, name=s["label"], control=False,
            style_function=lambda _, style=style: style,
            highlight_function=lambda _, w=style["weight"]: {"weight": w + 4},
            tooltip=folium.GeoJsonTooltip(["tip"], labels=False),
            popup=folium.GeoJsonPopup(["popup"], labels=False, max_width=340)).add_to(layer)
    return layer


def tooltip_text(seg):
    return f"Km {chainage(seg.chainage_start_m)} · {STATUS[seg.status]['label']}"


def popup_html(seg, speed):
    s = STATUS[seg.status]
    rows = [
        ("Driver can see", f"<b>{number(seg.available_sd_m, 'm')}</b>"),
        (f"Needed to overtake at {speed} km/h", number(seg.required_osd_m, "m")),
        (f"Needed to stop at {speed} km/h", number(seg.required_ssd_m, "m")),
        ("Limited by crest / bend", f"{number(seg.vertical_sd_m, 'm')} / {number(seg.horizontal_sd_m, 'm')}"),
        ("Curve radius", radius(seg.curve_radius_m)),
        ("Grade", "Not given" if pd.isna(seg.grade_pct) else f"{seg.grade_pct:+.1f}%"),
        ("Design speed", number(seg.design_speed_kmph, "km/h")),
        ("Advisory speed", f"<b>{html.escape(seg.advisory_text)}</b>"),
        ("Confidence", html.escape(str(seg.confidence).capitalize())),
    ]
    body = "".join(f'<tr><td style="color:#666;padding:2px 14px 2px 0">{label}</td>'
                   f'<td style="text-align:right;white-space:nowrap">{value}</td></tr>' for label, value in rows)
    return (
        '<div style="font:13px/1.4 sans-serif;color:#142b45;width:290px">'
        f'<div style="border-left:6px solid {s["color"]};padding-left:8px;margin-bottom:8px">'
        f'<b style="font-size:15px">{s["icon"]} {s["label"]}</b><br>'
        f'<span style="color:#666">Km {chainage(seg.chainage_start_m)} to {chainage(seg.chainage_end_m)}'
        f' · {html.escape(str(seg.seg_id))}</span></div>'
        f'<table style="width:100%;border-collapse:collapse">{body}</table>'
        f'<div style="margin-top:8px;padding:8px;background:#f5f6f7;border-radius:4px">'
        f'<b>{html.escape(fix_label(seg, speed))}:</b> {html.escape(str(seg.recommendation))}</div></div>')
