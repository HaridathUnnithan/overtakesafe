"""Overview: headline numbers, status breakdown, and where the problems sit."""
import plotly.graph_objects as go
import streamlit as st

from routes import STATUS, pct_meaning, status_breakdown, status_runs
from ui import chainage, page_header

INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
NO_TOOLBAR = {"displayModeBar": False}


def show(route):
    page_header(route, "Where is overtaking unsafe?")
    st.markdown("OvertakeSafe works out how far a driver can see along the road and compares it with the distance "
                "the Indian Roads Congress (IRC) says is needed to stop and to overtake.")
    headline_cards(route)
    if not route.is_sample and status_breakdown(route).at["overtake_ok", "km"] == 0:
        st.caption("Why nothing is green: on hill roads the full view needed to overtake is rarely possible "
                   "(IRC:52-2019). The red stretches are the ones to look at first.")
    st.subheader("How much of the route is in each status")
    st.plotly_chart(breakdown_chart(route), config=NO_TOOLBAR)
    st.subheader("Where along the route")
    st.plotly_chart(strip_chart(route), config=NO_TOOLBAR)
    with st.expander("Show these numbers as a table"):
        tables(route)


def headline_cards(route):
    s = route.summary
    cards = st.container(horizontal=True)       # wraps to two rows when the window is narrow
    cards.metric("Length", f"{s['length_km']:.1f} km", border=True)
    meaning = pct_meaning(route)
    cards.metric(
        "No-overtaking share", f"{s['pct_no_overtaking']:.1f}%", border=True,
        help="Share of the route where the visible distance is shorter than the overtaking sight distance."
             + (f" Counts {meaning}." if meaning else ""))
    cards.metric("Cannot-stop-in-time spots", s["n_ssd_deficit_spots"], border=True,
               help="Places where a driver at design speed cannot see far enough to stop (SSD deficit).")
    cards.metric("Advisory-speed spots", s["n_advisory_speed_spots"], border=True,
                    help="Places that need a lower posted advisory speed.")


def _layout(fig, height, **xaxis):
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=8, b=0), showlegend=False,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=INK, size=14), hoverlabel=dict(bgcolor="white", font_color=INK))
    fig.update_xaxes(tickfont_color=MUTED, title_font_color=MUTED, zeroline=False, fixedrange=True, **xaxis)
    fig.update_yaxes(fixedrange=True, showgrid=False, zeroline=False)
    return fig


def breakdown_chart(route):
    data = status_breakdown(route)
    fig = go.Figure(go.Bar(
        x=data["km"], y=[f"{s['icon']} {s['label']}  " for s in STATUS.values()], orientation="h",
        marker=dict(color=[s["color"] for s in STATUS.values()], cornerradius=4), width=0.4,
        text=[f"{km:.1f} km · {pct:.0f}%" for km, pct in zip(data["km"], data["pct"])],
        textposition="outside", textfont_color=INK, cliponaxis=False, hoverinfo="skip"))
    # The room on the right keeps the labels on a phone screen.
    _layout(fig, 190, showgrid=False, showticklabels=False, range=[0, data["km"].max() * 1.7])
    fig.update_yaxes(autorange="reversed")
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
