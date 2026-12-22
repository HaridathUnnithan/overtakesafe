"""Driver alert simulation: a car drives the route and gets warned before danger."""
import json
from pathlib import Path

import streamlit as st

from alerts import SHORT_CLEAR_M, simulation_data
from routes import STATUS
from ui import page_header

TEMPLATE = Path(__file__).with_name("driver_alert.html")


def show(route):
    page_header(route, "Driver alert simulation")
    st.iframe(simulation_html(route), height=690, alt="Driver alert simulation")
    st.caption(
        "A simulation, not a navigation aid. The car travels from the start to the end of the route at design "
        "speed and slows to the advisory speed. It does not know about traffic, weather or road works. "
        f"With {SHORT_CLEAR_M} m or less of green road left, it says not to start overtaking.")


def simulation_html(route):
    data = simulation_data(route) | {"colors": {k: s["color"] for k, s in STATUS.items()}}
    # "<" is escaped so text in the data can never close the script tag.
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data).replace("<", "\\u003c"))
