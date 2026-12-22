"""Small pieces shared by the pages."""
import html

import pandas as pd
import streamlit as st

from routes import STATUS, RouteError, load_route, segments_path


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
        chosen = st.selectbox("Route", list(routes), format_func=lambda r: routes[r].name, key="route_id")
    return routes[chosen]


def page_header(route, title):
    st.title(title)
    st.markdown(f"**{route.name}**")
    if route.is_sample:
        st.warning("**Sample data.** Invented values for building the dashboard, not a real road assessment. "
                   "The line does not follow the real highway.", icon="🧪")
    for message in route.warnings:
        st.warning(message, icon="⚠️")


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
