"""Overview: the road on a map, how much of it is red, the worst spots and what would help."""
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

from routes import STATUS, false_alarms, fix_lengths, status_breakdown, status_runs, worst_spots
from ui import CARD, GRID, INK, MUTED, chainage, full_limits, go_to, page_header, show_on_map, swatch
from views.route_map import build_map, segment_layer

MAP_HEIGHT = 620
NO_TOOLBAR = {"displayModeBar": False}


def show(route):
    page_header(route, "Where is overtaking unsafe?")
    st.markdown("OvertakeSafe finds stretches of road where a driver cannot see far enough to stop or to overtake.")
    road, summary = st.columns([3, 1])
    with road:
        design = int(route.segments["design_speed_kmph"].mode().iloc[0])
        st_folium(build_map(route, wheel_zoom=False), feature_group_to_add=segment_layer(route, list(STATUS), design),
                  height=MAP_HEIGHT, use_container_width=True, returned_objects=[], key=f"overview-map-{route.id}")
        st.markdown(" &emsp; ".join(swatch(s) for s in STATUS), unsafe_allow_html=True)
    with summary:
        summary_cards(route, design)
    share(route)
    top_spots(route)
    fixes(route)
    with st.expander("See where each colour sits along the road, and the numbers as a table"):
        st.plotly_chart(strip_chart(route), config=NO_TOOLBAR)
        tables(route)
    full_limits(route)


def summary_cards(route, design):
    s, parts = route.summary, status_breakdown(route)
    with st.container(height=MAP_HEIGHT, border=False):       # four equal cards, as tall as the map
        with st.container(key="red-length", height="stretch"):
            st.metric("Cannot stop in time (red)", f"{parts.at['ssd_deficit', 'km']:.1f} km", border=True, height="stretch",
                      help=f"At {design} km/h a driver here cannot see far enough to stop for something on the road.")
        st.metric("Red spots", s["n_ssd_deficit_spots"], border=True, height="stretch",
                  help="Separate places where the view is too short to stop. Each one needs an advisory speed.")
        st.metric("No overtaking (amber)", f"{parts.at['no_overtaking', 'km']:.1f} km", border=True, height="stretch",
                  help="A driver can stop in time here, but cannot see far enough to overtake.")
        st.metric("Road checked", f"{s['length_km']:.1f} km", border=True, height="stretch")


def share(route):
    parts = status_breakdown(route)
    with st.container(border=True, key="card-share"):
        st.subheader("How much of the road is red?")
        st.plotly_chart(share_chart(parts), config=NO_TOOLBAR)
        if not route.is_sample and parts.at["overtake_ok", "km"] == 0:
            st.caption("Nothing is green because hill roads rarely give the full view needed to overtake (IRC:52-2019). "
                       "Look at the red stretches first.")


def top_spots(route):
    spots, wrong = worst_spots(route, count=3), false_alarms(route)
    if spots.empty:
        return
    with st.container(border=True, key="card-worst"):
        st.subheader("Shortest views on this road")
        for i, spot in enumerate(spots.itertuples(), start=1):
            with st.container(horizontal=True, vertical_alignment="center", key=f"spot-{i}"):
                st.markdown(f"**{i}. Km {chainage(spot.chainage_start_m)}**", width=130)
                st.markdown(f"A driver can see **{spot.available_sd_m:,.0f} m** and needs "
                            f"**{spot.required_ssd_m:,.0f} m** to stop.", width=400)
                if spot.seg_id in wrong:
                    st.badge("Likely false alarm", color="orange")
                if st.button("Show on map", key=f"to-map-{i}", type="tertiary", icon=":material/map:"):
                    show_on_map(spot.seg_id)
        if st.button("See the worst 10", type="primary", icon=":material/arrow_forward:"):
            go_to("worst")


def fixes(route):
    km = fix_lengths(route)
    cards = [
        (":material/do_not_disturb_on:", "No Overtaking signs", km["sign"], "Where drivers cannot see far enough to overtake."),
        (":material/road:", "Continuous centre line", km["line"], "Where the view is shorter still, to keep drivers in their lane."),
        (":material/speed:", "Advisory speed and chevrons", km["speed"],
         "Where drivers cannot stop in time. Chevrons go on the bends."),
    ]
    st.subheader("Low-cost fixes to consider")
    for column, (icon, title, length, why) in zip(st.columns(3), cards):
        with column.container(border=True, key=f"card-{title.split()[0].lower()}", height="stretch"):
            st.markdown(f"{icon} **{title}**")
            st.markdown(f"Suggested along **{length:.1f} km**. {why}")


def _layout(fig, height, **xaxis):
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=8, b=0), showlegend=False,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=INK, size=14), hoverlabel=dict(bgcolor=CARD, font_color=INK))
    fig.update_xaxes(tickfont_color=MUTED, title_font_color=MUTED, zeroline=False, fixedrange=True, **xaxis)
    fig.update_yaxes(fixedrange=True, showgrid=False, zeroline=False)
    return fig


def share_chart(parts):
    """One bar for the whole road, split by status."""
    fig = go.Figure()
    for status, s in STATUS.items():
        km, pct = parts.at[status, "km"], parts.at[status, "pct"]
        if km:
            fig.add_bar(x=[km], y=[""], orientation="h", width=0.8, name=s["label"], hoverinfo="skip",
                        marker=dict(color=s["color"], line=dict(color=CARD, width=2)),
                        text=[f"{km:.1f} km · {pct:.0f}%"], textposition="inside", insidetextanchor="middle",
                        textangle=0, textfont=dict(size=16, color="white" if status == "ssd_deficit" else "#142b45"))
    _layout(fig, 64, showgrid=False, showticklabels=False, range=[0, parts["km"].sum()])
    fig.update_layout(barmode="stack")
    return fig


def strip_chart(route):
    """One lane per status, so position on the page repeats what the colour says."""
    runs = status_runs(route)
    fig = go.Figure()
    for status, s in STATUS.items():
        part = runs[runs["status"] == status]
        fig.add_bar(
            base=part["start_m"] / 1000, x=(part["end_m"] - part["start_m"]) / 1000,
            y=[f"{s['icon']} {s['label']}  "] * len(part), orientation="h", width=0.6,
            marker=dict(color=s["color"], line_width=0), name=s["label"],
            customdata=[[chainage(a), chainage(b), b - a] for a, b in zip(part["start_m"], part["end_m"])],
            hovertemplate="Km %{customdata[0]} to %{customdata[1]}<br>%{customdata[2]:,} m long"
                          "<extra>" + s["label"] + "</extra>")
    start, end = runs["start_m"].min() / 1000, runs["end_m"].max() / 1000
    _layout(fig, 220, title="Distance from start of route (km)", range=[start, end], gridcolor=GRID)
    fig.update_layout(barmode="overlay")
    fig.update_yaxes(categoryorder="array", autorange="reversed",
                     categoryarray=[f"{s['icon']} {s['label']}  " for s in STATUS.values()])
    return fig


def tables(route):
    data, runs = status_breakdown(route), status_runs(route)
    labels = {k: f"{s['icon']} {s['label']}" for k, s in STATUS.items()}
    st.dataframe(
        data.assign(Status=[labels[k] for k in data.index]).rename(columns={"km": "Length (km)", "pct": "Share (%)"})
        [["Status", "Length (km)", "Share (%)"]].round(1), hide_index=True)
    st.dataframe(
        runs.assign(Status=runs["status"].map(labels), From=runs["start_m"].map(chainage),
                    To=runs["end_m"].map(chainage), length=runs["end_m"] - runs["start_m"])
        .rename(columns={"length": "Length (m)"})[["From", "To", "Length (m)", "Status"]], hide_index=True)
