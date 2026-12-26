"""What the numbers rest on: assumptions, limits, checks and credits."""
import streamlit as st

from routes import check_progress, street_view_summary
from ui import page_header

ASSUMPTIONS = {
    "eye_height_m": ("Driver's eye height", "m"),
    "object_height_m": ("Height of the object to see", "m"),
    "lateral_clearance_m": ("Clear space from centreline", "m"),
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


STEPS = [
    (":material/route:", "Trace the road", "The road line comes from OpenStreetMap and the heights from a 30 m terrain model."),
    (":material/visibility:", "Work out the view", "Every 10 m, how far can a driver see over crests and around bends? "
                                                 "The worse of the two directions counts."),
    (":material/straighten:", "Compare with IRC", "The view is compared with the distances IRC:73-2023 asks for, to stop and to overtake."),
    (":material/palette:", "Colour and advise", "Red: cannot stop in time. Amber: cannot overtake. Each stretch gets a low-cost fix to consider."),
]


def show(route):
    page_header(route, "Method, limits and credits")
    s = route.summary

    st.header("How it works")
    for i, (column, (icon, title, text)) in enumerate(zip(st.columns(len(STEPS)), STEPS), start=1):
        with column.container(border=True, key=f"card-step-{i}", height="stretch"):
            st.markdown(f"### {icon} {i}. {title}")
            st.markdown(text)

    st.header("Checks against the real road")
    checks(route)

    st.header("What it can't tell you")
    limits = s.get("limitations") or ["None given for this route."]
    for start in range(0, len(limits), 3):
        for i, (column, text) in enumerate(zip(st.columns(3), limits[start:start + 3]), start=start):
            with column.container(border=True, key=f"card-limit-{i}", height="stretch"):
                st.markdown(f"{text[:1].upper()}{text[1:]}.")

    st.header("What it assumes")
    assumptions = s.get("assumptions") or {}
    if assumptions:
        for column, (key, value) in zip(st.columns(len(assumptions)), assumptions.items()):
            label, text = assumption_row(key, value)
            column.metric(label, text, border=True, height="stretch")
    else:
        st.write("None given for this route.")

    st.header("Sources and credits")
    data, software = st.columns(2, gap="large")
    with data:
        st.subheader("Data and standards")
        bullets([*(s.get("data_sources") or []), "Required distances: IRC:73-2023, Tables 5.2 and 5.3, Indian Roads Congress",
                 "Street map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL",
                 "Terrain map style © [OpenTopoMap](https://opentopomap.org), CC-BY-SA"])
        if any("Copernicus" in source for source in s.get("data_sources") or []):
            st.caption(COPERNICUS)
        st.markdown("Built by the team with help from Claude, an AI assistant by Anthropic. The sight distances come "
                    "from geometry and the IRC table, not from an AI model.")
    with software:
        st.subheader("Software")
        st.markdown("\n".join(f"- [{name}]({url}), {licence}" for name, url, licence in SOFTWARE))


def checks(route):
    validation = route.summary.get("validation") or {}
    checked, matches = validation.get("segments_checked") or 0, validation.get("matches") or 0
    planned, by_person, by_ai = check_progress(route)
    if planned:
        with st.container(horizontal=True):
            st.metric("Checked by a person", f"{by_person} of {planned}", border=True)
            st.metric("Read by AI (does not count)", f"{by_ai} of {planned}", border=True)
            st.metric("Accuracy figure", f"{100 * matches / checked:.0f}%" if checked else "None yet", border=True)
    if checked:
        st.write(f"{matches} of {checked} checked segments matched ({100 * matches / checked:.0f}%).")
    elif planned:
        st.write(f"**The check is not finished.** {planned} stretches were chosen to compare with Street View. An AI (Claude) "
                 "has read them, but AI checks do not count as validation. See the PDF report.")
    else:
        st.warning("**Not validated.** No segments on this route have been checked yet.", icon=":material/report:")
        return
    # The sheet says who looked. The engine's note for the same check does not.
    if note := street_view_summary(route) or validation.get("notes"):
        st.caption(note)


def assumption_row(key, value):
    label, unit = ASSUMPTIONS.get(key, (key.replace("_", " ").capitalize(), ""))
    return label, f"{value} {unit}".strip()


def bullets(items):
    st.markdown("\n".join(f"- {item[:1].upper()}{item[1:]}" for item in items) if items else "None given for this route.")
