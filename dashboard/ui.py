"""Small pieces shared by the pages."""
import html

import pandas as pd
import streamlit as st

import audit_report
from routes import (RESULTS_DIR, SAMPLE_DIR, STATUS, RouteError, check_progress, load_route,
                    segments_path, street_view_looks)
from speed_rule import TABLE_PATH


INK, MUTED, GRID, CARD = "#f1f5f9", "#a9b8c6", "#2b3a4a", "#16212d"      # the dark theme, for charts and maps

# Only colours, spacing and one line of text. Everything still works if the host changes and this stops applying.
STYLE = """<style>
[data-testid="stMetric"], [class*="st-key-card"] {
  background: #16212d; font-variant-numeric: tabular-nums;
}
[data-testid="stMainBlockContainer"] { padding: 3rem clamp(1rem, 3vw, 3.5rem) 4rem; max-width: none; }
[data-testid="stSidebarNav"]::before {
  content: "See the road before you overtake"; display: block; padding: 0 0 .75rem .5rem;
  font-size: .8rem; color: #a9b8c6;
}
.st-key-red-length [data-testid="stMetricValue"] { color: #ef4b45; }
[class*="st-key-spot-"] { position: relative; padding: .7rem 1rem .8rem; background: #111a24; }
[class*="st-key-spot-"]:hover { border-color: #60a5fa; }
[class*="st-key-spot-open"] { background: #1e2c3b; border: 2px solid #60a5fa; }
[class*="st-key-spot-"] [data-testid="stElementContainer"], [class*="st-key-spot-"] .stButton { position: static; }
[class*="st-key-spot-"] button { position: static; }
[class*="st-key-spot-"] button::after { content: ""; position: absolute; inset: 0; border-radius: inherit; }
[class*="st-key-spot-"] button p { font-size: 1.35rem; font-weight: 800; }
.st-key-numbers { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(200px, 45%), 1fr)); }
.st-key-numbers [data-testid="stMetricValue"] { font-size: 2.1rem; }
.track { height: 16px; border-radius: 4px; overflow: hidden;
  background: repeating-linear-gradient(135deg, #dc2626 0 7px, #8f1d1d 7px 14px); }
.track div { height: 100%; background: #60a5fa; border-right: 3px solid #0d141c; }
.doubt .track { filter: grayscale(.75); }
.spot .ends { display: flex; justify-content: space-between; gap: 8px; margin-top: 6px; white-space: nowrap; font-size: .92rem; color: #a9b8c6; }
.spot .ends b { color: #f1f5f9; }
.flag { margin-top: 5px; font-size: .92rem; font-weight: 600; color: #fbbf4c; }
.fix { display: grid; grid-template-columns: 1fr 1fr; gap: 1.4rem; }
.fix h4 { margin: 0; padding: 0; font-size: 1rem; font-weight: 600; color: #a9b8c6; }
.fix strong { display: block; margin: .1rem 0 .7rem; font-size: 1.7rem; font-weight: 900; line-height: 1.15; }
.fix .bad { color: #ef4b45; } .fix .good { color: #4ade80; }
.fix .line { display: grid; grid-template-columns: 4.6rem 1fr; align-items: center; margin-top: 6px; font-size: .92rem; }
.fix .line div { height: 22px; border-radius: 4px; padding-left: 7px; font-weight: 700; line-height: 23px; color: #0d141c;
  white-space: nowrap; }
@media (max-width: 640px) {
  h1 { font-size: 2.3rem !important; }
  .fix { grid-template-columns: 1fr; }
  .st-key-spotlist { flex-direction: row; overflow-x: auto; padding-bottom: 8px; }      /* swipe sideways */
  .st-key-spotlist > * { flex: 0 0 310px; }
  .spot .ends { font-size: .8rem; gap: 4px; }
}
</style>"""


def use_style():
    st.html(STYLE)


def go_to(page):
    # Streamlit forgets the Route box when a button switches page, so pick_route puts the choice back.
    st.session_state["keep_route"] = st.session_state["route_id"]
    st.switch_page(st.session_state["pages"][page])


def show_on_map(seg_id):
    st.session_state["map_focus"] = seg_id
    go_to("map")


def _mtime(path):
    return path.stat().st_mtime_ns if path.exists() else 0


def cached_route(summary_path, is_sample):
    # File times are part of the cache key, so a new engine run shows up on refresh.
    stamps = (_mtime(summary_path), _mtime(segments_path(summary_path)))
    return _load(summary_path, is_sample, stamps)


@st.cache_data(show_spinner="Reading route…")
def _load(summary_path, is_sample, stamps):
    return load_route(summary_path, is_sample)


def pick_route(available):
    """Sidebar route picker shared by every page. Returns the chosen Route."""
    routes, broken = {}, []
    for route_id, (path, is_sample) in available.items():
        try:
            routes[route_id] = cached_route(path, is_sample)
        except RouteError as err:
            broken.append(str(err))
    with st.sidebar:
        for message in broken:
            st.error(f"Route skipped. {message}")
        if not routes:
            st.stop()
        kept = st.session_state.pop("keep_route", None)
        if kept in routes:
            st.session_state["route_id"] = kept
        chosen = st.selectbox("Route", list(routes), format_func=lambda r: routes[r].name, key="route_id")
    return routes[chosen]


@st.cache_data(show_spinner="Making the PDF report…", max_entries=10)
def _pdf(_route, route_id, is_sample, stamps):
    return audit_report.make_pdf(_route)


def report_button(route):
    """Two steps, because the PDF takes a few seconds. Hidden until report/make_report.py exists."""
    if not audit_report.is_available():
        return
    summary_path = (SAMPLE_DIR if route.is_sample else RESULTS_DIR) / f"{route.id}_summary.json"
    stamps = (_mtime(summary_path), _mtime(segments_path(summary_path)), _mtime(TABLE_PATH))
    key = (route.id, stamps)
    with st.sidebar:
        st.divider()
        if st.button("Make audit report (PDF)", icon=":material/description:", width="stretch"):
            st.session_state["report_for"] = key
        if st.session_state.get("report_for") != key:
            return
        try:
            pdf = _pdf(route, route.id, route.is_sample, stamps)
        except audit_report.ReportError as err:
            del st.session_state["report_for"]
            st.error(f"No report was made. {err}")
            return
        st.download_button("Download audit report", pdf, file_name=f"{route.id}_audit.pdf",
                           mime="application/pdf", type="primary", icon=":material/download:", width="stretch")


def page_header(route, title):
    st.title(title)
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f"**{route.name}**", width="content")
        if not route.is_sample:
            st.badge("Screening only, check on site", icon=":material/engineering:", color="blue")
            planned, by_person, _ = check_progress(route)
            if planned:
                st.page_link(st.session_state["pages"]["method"], icon=":material/fact_check:",
                             label=f"**{by_person} of {planned}** road checks done by a person")
            if not street_view_looks(route):
                st.badge("Not validated", icon=":material/report:", color="orange")
    if route.is_sample:
        st.warning("**Sample data.** Invented values for building the dashboard, not a real road assessment. "
                   "The line does not follow the real highway.", icon="🧪")
    for message in route.warnings:
        st.warning(message, icon="⚠️")


def full_limits(route):
    """The badge in words. Goes at the foot of the first page."""
    unchecked = "" if street_view_looks(route) else "This route has not been validated. "
    st.caption(f"{unchecked}These are estimates from map and terrain data, not measurements. They show where the view is "
               "short, not where crashes will happen. An engineer must check every stretch on site before any work.")
    st.page_link(st.session_state["pages"]["method"], label="How it works and what it can miss")


def swatch(status):
    s = STATUS[status]
    return (f'<span style="display:inline-block;width:18px;height:6px;border-radius:3px;'
            f'background:{s["color"]};vertical-align:middle;margin-right:6px"></span>'
            f'{s["icon"]} {html.escape(s["label"])}')


def number(value, unit, missing="Not given"):
    return missing if pd.isna(value) else f"{value:,.0f} {unit}"


def radius(value):
    """The engine writes a very large radius (9999 m) for straight road."""
    return "Nearly straight" if pd.isna(value) or value >= 5000 else number(value, "m")


def chainage(metres):
    """12300 -> '12+300', the way Indian road drawings write it."""
    return f"{int(metres) // 1000}+{int(metres) % 1000:03d}"
