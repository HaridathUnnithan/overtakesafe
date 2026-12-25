"""OvertakeSafe dashboard. Run from the repo root: streamlit run dashboard/app.py"""
from pathlib import Path

import streamlit as st

from routes import find_routes
from ui import pick_route, report_button, use_style
from views import driver_alert, method, overview, route_map, worst_spots

st.set_page_config(page_title="OvertakeSafe", page_icon="🛣️", layout="wide")
st.logo(Path(__file__).with_name("logo.svg"), size="large")
use_style()

available = find_routes()
if not available:
    st.title("OvertakeSafe")
    st.info("No routes found. Run the engine to fill `results/`, or create sample routes with "
            "`python dashboard/make_sample_routes.py`.")
    st.stop()

pages = {
    "overview": st.Page(lambda: overview.show(route), title="Overview", icon=":material/dashboard:",
                        url_path="overview", default=True),
    "map": st.Page(lambda: route_map.show(route), title="Map", icon=":material/map:", url_path="map"),
    "worst": st.Page(lambda: worst_spots.show(route), title="Worst 10 spots", icon=":material/warning:",
                     url_path="worst-spots"),
    "driver": st.Page(lambda: driver_alert.show(route), title="Driver alert", icon=":material/directions_car:",
                      url_path="driver-alert"),
    "method": st.Page(lambda: method.show(route), title="Method and credits", icon=":material/info:",
                      url_path="method"),
}
st.session_state["pages"] = pages       # so a page can link to another one
page = st.navigation(list(pages.values()))
route = pick_route(available)
report_button(route)
page.run()
