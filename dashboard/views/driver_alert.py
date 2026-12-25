"""Driver alert simulation: a car drives the route and gets warned before danger."""
import json
from pathlib import Path

import streamlit as st

from alerts import COUNTDOWN_M, SHORT_CLEAR_M, simulation_data
from routes import STATUS
from ui import page_header

TEMPLATE = Path(__file__).with_name("driver_alert.html")


def show(route):
    page_header(route, "Driver alert simulation")
    st.iframe(simulation_html(route), height=660, alt="Driver alert simulation")
    st.caption(
        "A simulation, not a navigation aid. The car drives at design speed and slows to the advisory speed. "
        "It does not know about traffic, weather or road works. "
        f"The countdown starts {COUNTDOWN_M} m before a red stretch on the map, and with {SHORT_CLEAR_M} m or less of "
        "green road left it says not to start overtaking. Both distances are our choice, not IRC values.")


def simulation_html(route):
    data = simulation_data(route) | {"colors": {k: s["color"] for k, s in STATUS.items()}}
    # "<" is escaped so text in the data can never close the script tag.
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data).replace("<", "\\u003c"))
