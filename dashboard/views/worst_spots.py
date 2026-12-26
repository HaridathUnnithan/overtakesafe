"""The ten spots where drivers are furthest short of the view they need."""
import streamlit as st

from routes import STATUS, false_alarms, worst_spots
from ui import chainage, number, page_header, show_on_map
from views.segment import show_segment

CARDS, TABLE = "Ranked cards", "Table"


def show(route):
    page_header(route, "Worst 10 spots")
    spots = worst_spots(route)
    if spots.empty:
        st.success("Every segment on this route has enough sight distance to overtake.")
        return
    wrong = false_alarms(route)
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.markdown("Where the view falls furthest short of what a driver needs. **Check each one on site first.**",
                    width="content")
        view = st.segmented_control("Show as", [CARDS, TABLE], default=CARDS, required=True, key="worst-view",
                                    label_visibility="collapsed")
    if view == TABLE:
        picked = spot_table(route, spots, wrong)
        details(route, spots.iloc[picked])
        return
    ranked, detail = st.columns([5, 8], gap="medium")
    with ranked:
        picked = spot_cards(route, spots, wrong)
    with detail:
        details(route, spots.iloc[picked])


def details(route, spot):
    if st.button(f"Show Km {chainage(spot.chainage_start_m)} on the map", icon=":material/map:"):
        show_on_map(spot.seg_id)
    show_segment(route, spot.seg_id)


def spot_cards(route, spots, wrong):
    """One card per spot. The button covers the whole card. Returns the row picked."""
    key = f"spot-{route.id}"
    # Open on the worst spot that is not already known to be a likely false alarm.
    first = next((i for i, seg_id in enumerate(spots["seg_id"]) if seg_id not in wrong), 0)
    picked = min(st.session_state.get(key, first), len(spots) - 1)
    with st.container(key="spotlist", gap="small"):
        for i, spot in enumerate(spots.itertuples()):
            state = "open" if i == picked else "shut"
            with st.container(border=True, gap=None, key=f"spot-{state}-{i}"):
                st.button(f"{i + 1}. Km {chainage(spot.chainage_start_m)}", key=f"pick-{route.id}-{i}", type="tertiary",
                          on_click=st.session_state.__setitem__, args=(key, i))
                st.html(card(spot, spot.seg_id in wrong))
    st.caption("Spots are at least 300 m apart, so one bend is listed once.")
    return picked


def card(spot, likely_wrong):
    """The bar is the distance needed to stop. The filled part is what the driver can see."""
    share = min(100, 100 * spot.available_sd_m / spot.required_ssd_m)
    short = (f"<b>{spot.stop_shortfall_m:,.0f} m too short</b>" if spot.stop_shortfall_m
             else "<b>Can stop, cannot overtake</b>")
    flag = '<div class="flag">Likely false alarm: open ground beside the bend</div>' if likely_wrong else ""
    return (f'<div class="spot{" doubt" if likely_wrong else ""}">'
            f'<div class="track"><div style="width:{share:.0f}%"></div></div>'
            f'<div class="ends"><span>Can see {number(spot.available_sd_m, "m")}</span>{short}'
            f'<span>To stop {number(spot.required_ssd_m, "m")}</span></div>{flag}</div>')


def spot_table(route, spots, wrong):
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
    st.caption("Select a row for its details below. Spots are at least 300 m apart, so one bend is listed once.")
    return picked[0] if picked else 0
