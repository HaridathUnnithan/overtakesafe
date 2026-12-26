"""Detail panel for one segment, used under the map and under the worst-spots table."""
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from routes import STATUS, estimated_profile, false_alarms, street_view_looks
from speed_rule import load_table
from ui import CARD, GRID, INK, MUTED, chainage, number, radius, swatch

BLUE, GREY = "#60a5fa", "#64788c"
WINDOW_M = 500


def show_segment(route, seg_id, speed=None):
    """speed is set when the route has been worked out at a speed other than the engine's."""
    seg = route.segments[route.segments["seg_id"] == seg_id].iloc[0]
    st.header(f"Km {chainage(seg.chainage_start_m)} to {chainage(seg.chainage_end_m)}")
    st.markdown(swatch(seg.status), unsafe_allow_html=True)

    cards = st.container(horizontal=True, key="numbers")       # wraps to two rows when the window is narrow
    cards.metric("Driver can see", number(seg.available_sd_m, "m"), border=True)
    cards.metric("Needed to overtake", number(seg.required_osd_m, "m"), border=True)
    cards.metric("Needed to stop", number(seg.required_ssd_m, "m"), border=True)
    cards.metric("Advisory speed", seg.advisory_text.replace(" (not needed)", ""), border=True)

    st.info(f"**Check on site first.** {fix_label(seg, speed)}: {seg.recommendation}", icon=":material/construction:")
    street_view_note(route, seg_id)
    what_the_fix_changes(route, seg, speed)
    grade = "not given" if pd.isna(seg.grade_pct) else f"{seg.grade_pct:+.1f}%"
    st.markdown(
        f"Curve radius: **{radius(seg.curve_radius_m)}** &ensp; Grade: **{grade}** &ensp; "
        f"Design speed: **{number(seg.design_speed_kmph, 'km/h')}** &ensp; Confidence: **{seg.confidence}**")

    st.markdown("**Road profile and sight distance around this segment**")
    st.plotly_chart(profile_chart(route, seg), config={"displayModeBar": False}, key=f"profile-{seg_id}")
    st.caption("The height profile is **estimated** by adding up each segment's grade, so it shows shape, not "
               "surveyed elevation. Heights are relative to the start of this segment. "
               "The shaded band is the segment. Bars start there and are drawn towards the end of the route.")


def street_view_note(route, seg_id):
    """What Street View shows at this spot, if anyone looked. A false alarm must be hard to miss."""
    view, seen = street_view_looks(route).get(seg_id, (None, None))
    if view == "open":
        st.warning(f"**Likely false alarm.** In Street View the view here looks open: {seen}. The tool assumes the "
                   "same narrow clear space beside every bend, so the distance above is too short.",
                   icon=":material/visibility:")
    elif view:
        st.caption(f"In Street View the view here looks {view}: {seen}. Judged by eye, not measured."
                   if view != "unclear" else f"Street View was not clear here: {seen}.")


def fix_numbers(seg, speed, table):
    """What slowing to the advisory speed does to the stopping distance, or None where no slowing is needed.
    The view stays the same. Distances to stop are rounded up."""
    if pd.isna(seg.available_sd_m) or pd.isna(seg.advisory_speed_kmph):
        return None
    see, now, then = int(seg.available_sd_m), math.ceil(table.stop_at(speed)), int(seg.advisory_speed_kmph)
    stop = math.ceil(table.stop_at(then) - 1e-9)
    return dict(see=see, now=now, speed=int(speed), then=then, stop=stop) if see < now and stop <= see else None


def what_the_fix_changes(route, seg, speed):
    table = load_table()
    n = fix_numbers(seg, speed or seg.design_speed_kmph, table)
    if not n:
        return
    with st.container(border=True, key="card-fix"):
        st.markdown("### What the advisory speed changes")
        st.html(
            '<div class="fix">'
            + _side(f"Now, at {n['speed']} km/h", f"{n['now'] - n['see']} m too short", "bad", n["see"], n["now"], n["now"])
            + _side(f"At the advised {n['then']} km/h", "Can stop within the view", "good", n["see"], n["stop"], n["now"])
            + "</div>")
        below = (f" The IRC table starts at {table.speeds[0]:.0f} km/h, so the distance below that is scaled down in a straight line."
                 if n["then"] < table.speeds[0] else "")
        st.caption(f"This holds only if drivers slow down. The view stays at {n['see']} m, and overtaking still needs "
                   f"{number(seg.required_osd_m, 'm')}, so the signs and centre line tell drivers not to overtake.{below}")
        if seg.seg_id in false_alarms(route):
            st.markdown(":orange[**Likely false alarm here:** the real view is probably longer, so check on site before using these numbers.]")


def _side(title, result, tone, see, stop, longest):
    color = "#f87171" if tone == "bad" else "#4ade80"
    return (f'<div><h4>{title}</h4><strong class="{tone}">{result}</strong>'
            f'<div class="line"><span>Can see</span><div style="width:{100 * see / longest:.0f}%;background:#60a5fa">{see} m</div></div>'
            f'<div class="line"><span>To stop</span><div style="width:{100 * stop / longest:.0f}%;background:{color}">{stop} m</div></div></div>')


def fix_label(seg, speed):
    """The engine writes its recommendation for the design speed only, so say so at other speeds."""
    if speed is None or speed == seg.design_speed_kmph:
        return "Recommended fix"
    return f"Recommended fix at design speed ({number(seg.design_speed_kmph, 'km/h')})"


def profile_chart(route, seg):
    """Height on top, sight distances below, on one shared distance axis."""
    start, end = seg.chainage_start_m, seg.chainage_end_m
    bars = [("Needed to overtake", seg.required_osd_m, GREY), ("Needed to stop", seg.required_ssd_m, GREY),
            ("Driver can see", seg.available_sd_m, BLUE)]
    longest = max((d for _, d, _ in bars if pd.notna(d)), default=0)
    route_start = route.segments["chainage_start_m"].min()
    left = max(route_start, start - WINDOW_M)
    right = max(end + WINDOW_M, start + longest * 1.15)

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.6, 0.4], vertical_spacing=0.06)
    profile = estimated_profile(route, seg.seg_id, start - left, right - start)
    if profile is None:
        fig.add_annotation(text="No grade given for this segment", showarrow=False, row=1, col=1,
                           x=(left + right) / 2, y=0)
        low = high = 0
    else:
        fig.add_scatter(x=profile["distance_m"], y=profile["height_m"], mode="lines",
                        line=dict(color=INK, width=2), row=1, col=1,
                        customdata=[chainage(d) for d in profile["distance_m"]],
                        hovertemplate="Km %{customdata}<br>%{y:+.1f} m (estimated)<extra></extra>")
        low, high = profile["height_m"].min(), profile["height_m"].max()
    for label, distance, color in bars:
        if pd.notna(distance):
            fig.add_bar(base=start, x=[distance], y=[f"{label}  "], orientation="h", width=0.5,
                        marker=dict(color=color, cornerradius=4), text=f"{distance:,.0f} m",
                        textposition="outside", textfont_color=INK, cliponaxis=False,
                        hoverinfo="skip", row=2, col=1)

    # Shade the segment. Must follow the traces: Plotly skips panels that are still empty.
    fig.add_vrect(x0=start, x1=end, fillcolor=STATUS[seg.status]["color"], opacity=0.35, line_width=0,
                  layer="below")

    # At least 20 m of height, so a gentle road does not look like a mountain.
    middle, half = (low + high) / 2, max(high - low, 20) / 2 * 1.1
    ticks = [t for t in range(int(left // 200 * 200), int(right) + 1, 200) if t >= left]
    fig.update_layout(height=400, margin=dict(l=0, r=0, t=8, b=0), showlegend=False, barmode="overlay",
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=INK, size=14), hoverlabel=dict(bgcolor=CARD, font_color=INK))
    fig.update_xaxes(range=[left, right], gridcolor=GRID, zeroline=False, fixedrange=True,
                     tickvals=ticks, ticktext=[chainage(t) for t in ticks], tickfont_color=MUTED)
    fig.update_xaxes(title="Chainage (km+m)", title_font_color=MUTED, row=2, col=1)
    fig.update_yaxes(fixedrange=True, zeroline=False, tickfont_color=MUTED)
    fig.update_yaxes(title="Estimated height (m)", title_font_color=MUTED, gridcolor=GRID,
                     range=[middle - half, middle + half], row=1, col=1)
    fig.update_yaxes(showgrid=False, row=2, col=1)
    return fig
