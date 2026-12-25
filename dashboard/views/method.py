"""What the numbers rest on: assumptions, limits, checks and credits."""
import pandas as pd
import streamlit as st

from routes import check_progress, street_view_summary
from ui import page_header

ASSUMPTIONS = {
    "eye_height_m": ("Driver's eye height", "m"),
    "object_height_m": ("Height of the object to be seen, for overtaking", "m"),
    "lateral_clearance_m": ("Clear space beside the road on bends", "m"),
    "design_speed_kmph": ("Design speed", "km/h"),
}
COPERNICUS = (
    "Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, "
    "provided under COPERNICUS by the European Union and ESA; all rights reserved.")
SOFTWARE = [
    ("Streamlit", "https://streamlit.io", "Apache 2.0"),
    ("Leaflet", "https://leafletjs.com", "BSD 2-Clause"),
    ("Folium", "https://python-visualization.github.io/folium/", "MIT"),
    ("streamlit-folium", "https://github.com/randyzwitch/streamlit-folium", "MIT"),
    ("Plotly", "https://plotly.com/python/", "MIT"),
    ("pandas", "https://pandas.pydata.org", "BSD 3-Clause"),
    ("NumPy", "https://numpy.org", "BSD 3-Clause"),
    ("ReportLab", "https://www.reportlab.com/opensource/", "BSD, for the PDF report"),
    ("Matplotlib", "https://matplotlib.org", "Matplotlib licence, for the PDF report"),
    ("contextily", "https://contextily.readthedocs.io", "BSD 3-Clause, for the PDF report"),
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
    planned, by_person, by_ai = check_progress(route)
    if checked:
        st.write(f"{matches} of {checked} checked segments matched ({100 * matches / checked:.0f}%).")
    elif by_person or by_ai:
        st.write(f"**Not finished, so there is no accuracy figure yet.** Of {planned} segments chosen for a measured "
                 f"check in Street View, people have checked {by_person} and an AI (Claude) has checked {by_ai}. "
                 "The AI checks do not count as validation. See the PDF report.")
    else:
        st.write("No segments on this route have been checked yet.")
    # The sheet says who looked. The engine's note for the same check does not.
    if note := street_view_summary(route) or validation.get("notes"):
        st.caption(note)

    st.subheader("Data for this route")
    bullets(s.get("data_sources"))
    if any("Copernicus" in source for source in s.get("data_sources") or []):
        st.caption(COPERNICUS)
    st.markdown("Required distances: IRC:73-2023, Tables 5.2 and 5.3, Indian Roads Congress.")

    st.subheader("Map and software credits")
    st.markdown(
        "- Street map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL\n"
        "- Terrain map style © [OpenTopoMap](https://opentopomap.org), CC-BY-SA\n"
        + "\n".join(f"- [{name}]({url}), {licence}" for name, url, licence in SOFTWARE))
    st.markdown("Built by the team with help from Claude, an AI assistant by Anthropic. The sight distances come "
                "from geometry and the IRC table, not from an AI model.")


def assumption_row(key, value):
    label, unit = ASSUMPTIONS.get(key, (key.replace("_", " ").capitalize(), ""))
    return label, f"{value} {unit}".strip()


def bullets(items):
    st.markdown("\n".join(f"- {item[:1].upper()}{item[1:]}" for item in items) if items else "None given for this route.")
