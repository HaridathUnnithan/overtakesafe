"""What the numbers rest on: assumptions, limits, checks and credits."""
import pandas as pd
import streamlit as st

from routes import check_started
from ui import page_header

ASSUMPTIONS = {
    "eye_height_m": ("Driver's eye height", "m"),
    "object_height_m": ("Height of the object to be seen", "m"),
    "lateral_clearance_m": ("Clear space beside the road on bends", "m"),
    "design_speed_kmph": ("Design speed", "km/h"),
}
SOFTWARE = [
    ("Streamlit", "https://streamlit.io", "Apache 2.0"),
    ("Leaflet", "https://leafletjs.com", "BSD 2-Clause"),
    ("Folium", "https://python-visualization.github.io/folium/", "MIT"),
    ("streamlit-folium", "https://github.com/randyzwitch/streamlit-folium", "MIT"),
    ("Plotly", "https://plotly.com/python/", "MIT"),
    ("pandas", "https://pandas.pydata.org", "BSD 3-Clause"),
    ("NumPy", "https://numpy.org", "BSD 3-Clause"),
]


def show(route):
    page_header(route, "Method, limits and credits")
    s = route.summary

    st.subheader("Assumptions")
    assumptions = s.get("assumptions") or {}
    if assumptions:
        st.table(pd.DataFrame([assumption_row(k, v) for k, v in assumptions.items()],
                              columns=["Assumption", "Value"]).set_index("Assumption"))
    else:
        st.write("None given for this route.")

    st.subheader("Known limitations")
    bullets(s.get("limitations"))

    st.subheader("Checks against the real road")
    validation = s.get("validation") or {}
    checked, matches = validation.get("segments_checked") or 0, validation.get("matches") or 0
    if checked:
        st.write(f"{matches} of {checked} checked segments matched ({100 * matches / checked:.0f}%).")
    elif check_started(route):
        st.write("Measured check in progress, see the PDF report.")
    else:
        st.write("No segments on this route have been checked yet.")
    if validation.get("notes"):
        st.caption(validation["notes"])

    st.subheader("Data for this route")
    bullets(s.get("data_sources"))

    st.subheader("Map and software credits")
    st.markdown(
        "- Street map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL\n"
        "- Terrain map style © [OpenTopoMap](https://opentopomap.org), CC-BY-SA\n"
        + "\n".join(f"- [{name}]({url}), {licence}" for name, url, licence in SOFTWARE))


def assumption_row(key, value):
    label, unit = ASSUMPTIONS.get(key, (key.replace("_", " ").capitalize(), ""))
    return label, f"{value} {unit}".strip()


def bullets(items):
    st.markdown("\n".join(f"- {item}" for item in items) if items else "None given for this route.")
