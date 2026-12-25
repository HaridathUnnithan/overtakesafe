"""The ten spots where drivers are furthest short of the view they need."""
import streamlit as st

from routes import STATUS, false_alarms, worst_spots
from ui import chainage, page_header, show_on_map
from views.segment import show_segment


def show(route):
    page_header(route, "Worst 10 spots")
    spots = worst_spots(route)
    if spots.empty:
        st.success("Every segment on this route has enough sight distance to overtake.")
        return
    st.markdown("Where the view falls furthest short of what a driver needs to overtake. **Check each one on site first.** "
                "Select a row for details.")
    wrong = false_alarms(route)
    for i, spot in enumerate(spots.itertuples(), start=1):
        if spot.seg_id in wrong:
            st.warning(f"Row {i} (Km {chainage(spot.chainage_start_m)}) is a likely false alarm: "
                       "the ground beside the bend looks open in Street View.", icon=":material/visibility:")
    table = spots.assign(
        rank=range(1, len(spots) + 1), where=spots["chainage_start_m"].map(chainage),
        label=[f"{STATUS[s]['icon']} {STATUS[s]['label']}" for s in spots["status"]],
    )[["rank", "where", "label", "available_sd_m", "required_osd_m", "shortfall_m", "stop_shortfall_m",
       "recommendation"]]
    metres = st.column_config.NumberColumn
    picked = st.dataframe(
        table, hide_index=True, on_select="rerun", selection_mode="single-row", key=f"worst-{route.id}",
        row_height=88,  # tall enough for Streamlit to wrap the text
         height=88 * len(table) + 38,
        column_config={
            "rank": "#", "where": "Km", "label": "Status",
            "available_sd_m": metres("Can see", format="%d m"),
            "required_osd_m": metres("To overtake", format="%d m"),
            "shortfall_m": metres("Shortfall", format="%d m"),
            "stop_shortfall_m": metres("Short to stop", format="%d m",
                                       help="How far short of stopping distance. 0 means a driver can stop in time."),
            "recommendation": st.column_config.TextColumn("Recommended fix", width=230),
        }).selection.rows
    chosen = spots.iloc[picked[0] if picked else 0]
    st.caption("Spots are at least 300 m apart, so one bend is listed once.")
    if st.button(f"Show Km {chainage(chosen.chainage_start_m)} on the map", icon=":material/map:"):
        show_on_map(chosen.seg_id)
    show_segment(route, chosen.seg_id)
