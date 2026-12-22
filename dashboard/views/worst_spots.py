"""The ten spots where drivers are furthest short of the view they need."""
import streamlit as st

from routes import STATUS, worst_spots
from ui import chainage, page_header
from views.segment import show_segment


def show(route):
    page_header(route, "Worst 10 spots")
    spots = worst_spots(route)
    if spots.empty:
        st.success("Every segment on this route has enough sight distance to overtake.")
        return
    st.markdown("Ranked by shortfall: the distance needed to overtake minus the distance the driver can see. "
                "Spots are at least 300 m apart, so one bend is listed once. Select a row for details.")
    table = spots.assign(
        rank=range(1, len(spots) + 1), where=spots["chainage_start_m"].map(chainage),
        label=[f"{STATUS[s]['icon']} {STATUS[s]['label']}" for s in spots["status"]],
    )[["rank", "where", "label", "available_sd_m", "required_osd_m", "shortfall_m", "stop_shortfall_m",
       "recommendation"]]
    metres = st.column_config.NumberColumn
    picked = st.dataframe(
        table, hide_index=True, on_select="rerun", selection_mode="single-row", key=f"worst-{route.id}",
        row_height=66,  # tall enough for Streamlit to wrap the text
         height=66 * len(table) + 38,
        column_config={
            "rank": "#", "where": "Km", "label": "Status",
            "available_sd_m": metres("Can see", format="%d m"),
            "required_osd_m": metres("To overtake", format="%d m"),
            "shortfall_m": metres("Shortfall", format="%d m"),
            "stop_shortfall_m": metres("Short to stop", format="%d m",
                                       help="How far short of stopping distance. 0 means a driver can stop in time."),
            "recommendation": st.column_config.TextColumn("Recommended fix", width=350),
        }).selection.rows
    show_segment(route, spots.at[picked[0] if picked else 0, "seg_id"])
