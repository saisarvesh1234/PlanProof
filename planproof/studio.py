"""Visual components for the campaign studio. All preview numbers use the draft."""

import plotly.graph_objects as go
import streamlit as st

from .reports import inr

COLORS = ["#6344DF", "#0AAB99", "#F69D39", "#E95C89", "#367BD7", "#9864CE", "#45747D"]

LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 208 48">
<rect x="1" y="3" width="42" height="42" rx="13" fill="#8565ff"/>
<path fill="none" stroke="white" stroke-linecap="round" stroke-width="5.4" d="M14 34V15h10a7 7 0 0 1 0 14h-3"/>
<circle cx="32" cy="13" r="5" fill="#8effd4"/>
<text x="55" y="33" fill="#fff" font-family="Arial, sans-serif" font-size="30" font-weight="700" letter-spacing="-1.2">PlanProof</text></svg>"""


def illustration(index):
    """Original campaign artwork. Only palette constants enter the SVG."""
    start, end = [
        ("#AA89FF", "#5034D0"),
        ("#546CFA", "#1F1C76"),
        ("#FF9C68", "#CE3771"),
        ("#34C6B1", "#115976"),
    ][index]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 214">
    <defs>
    <linearGradient id="bg" x2="1" y2="0.65"><stop stop-color="{start}"/><stop offset="1" stop-color="{end}"/></linearGradient>
    <linearGradient id="shell" x2="0" y2="1">
    <stop stop-color="#d2cbff"/><stop offset=".22" stop-color="white"/><stop offset=".55" stop-color="#efeaff"/><stop offset="1" stop-color="#887de3"/></linearGradient>
    <linearGradient id="candy" x2="0" y2="1">
    <stop stop-color="#ffdfd1"/><stop offset=".22" stop-color="#ff979d"/><stop offset=".64" stop-color="#ff567d"/><stop offset="1" stop-color="#bf2659"/></linearGradient>
    <linearGradient id="inner"><stop stop-color="#422798"/><stop offset=".7" stop-color="#894ee6"/><stop offset="1" stop-color="#ccb2ff"/></linearGradient>
    <path id="spark" d="M0 -18 Q1 -2 16 0 Q1 2 0 18 Q-1 2 -16 0 Q-1 -2 0 -18Z"/>
    </defs>
    <rect width="480" height="214" rx="20" fill="url(#bg)"/>
    <g fill="none" stroke="white" stroke-opacity=".2">
    <ellipse cx="240" cy="107" rx="235" ry="66" transform="rotate(-13 240 107)"/>
    <circle cx="237" cy="107" r="97"/><circle cx="237" cy="107" r="134"/>
    </g>
    <g fill="#fff"><use href="#spark" x="110" y="154"/><use href="#spark" x="417" y="61"/>
    <use href="#spark" transform="translate(315 173) scale(.68)"/>
    <circle cx="41" cy="94" r="4"/><circle cx="440" cy="124" r="4"/><circle cx="164" cy="40" r="3"/></g>
    <g transform="translate(60 45) rotate(-12)">
    <rect y="5" width="65" height="48" rx="16" fill="#483095" opacity=".4"/>
    <rect width="65" height="48" rx="16" fill="url(#candy)"/>
    <path fill="#ff607f" d="M39 46l10 12 2-15"/>
    <path fill="white" d="M32 38C13 27 14 14 23 12Q29 11 32 17Q37 10 43 12C53 15 49 27 32 38"/></g>
    <g transform="translate(366 129) rotate(12)">
    <rect y="4" width="57" height="46" rx="14" fill="#362388" opacity=".45"/>
    <rect width="57" height="46" rx="14" fill="#82F9CF"/>
    <path d="M23 12L41 23 23 34Z" fill="#203672"/></g>
    <g transform="translate(221 113) rotate(-22)">
    <path d="M-61 12L-56 76Q-41 85 -25 72L-36 9Z" fill="#372368"/>
    <path d="M-58 17L-52 71L-34 72L-40 15Z" fill="url(#inner)"/>
    <rect x="-94" y="-21" width="49" height="43" rx="17" fill="url(#candy)"/>
    <path d="M-67 -29Q-12 -30 65 -68V68Q-3 32 -67 29Z" fill="url(#shell)"/>
    <rect x="-73" y="-30" width="22" height="60" rx="8" fill="url(#candy)"/>
    <ellipse cx="64" rx="38" ry="70" fill="url(#candy)"/>
    <ellipse cx="69" rx="32" ry="65" fill="#ffb1ad"/>
    <ellipse cx="71" rx="29" ry="60" fill="url(#inner)"/>
    <path d="M43 -17L64 -13A8 13 0 0 1 64 13L43 17Q40 0 43 -17" fill="url(#candy)"/>
    <ellipse cx="65" rx="7" ry="13" fill="#ffc5c2"/>
    <path d="M120 -21l20 -10M125 1h34M120 23l22 10" stroke-linecap="round" stroke="#FFE37D" stroke-width="9"/></g>
    <path fill="#ffdf68" d="M54 145l-16 26h14l-7 20 28-33H59l9-13Z"/>
    </svg>"""


def preview(index, budget, target):
    with st.container(border=True):
        st.image(illustration(index), alt="", width="stretch")
        st.subheader("Budget preview", anchor=False)
        st.header(inr(budget), anchor=False)
        st.progress(0.35, text="35% maximum per creator")
        for icon, title, value in [
            ("person", "Creator limit", inr(budget * 35 // 100)),
            ("visibility", "Target views", f"{target:,}"),
            (
                "payments",
                "Cost per 1,000 at goal",
                f"\u20b9{budget * 1000 / target:,.2f}",
            ),
        ]:
            left, right = st.columns([3, 2], wrap=False)
            left.write(f":primary[:material/{icon}:] {title}")
            with right.container(horizontal=True, horizontal_alignment="right"):
                st.markdown(f"**{value}**")
        st.caption(
            "Based on the form values, assuming the full budget is spent and the target is met."
        )
        st.divider(gap=None)
        st.caption(
            "At least 4 creators   \u00b7   1 to 3 posts each   \u00b7   Fictional rates"
        )


def allocation_charts(frame, plan, version):
    left, right = st.columns([1, 1.35])
    with left.card("Budget split", icon=":material/donut_large:"):
        split = st.segmented_control(
            "Group spend by",
            ["Creator", "Topic"],
            default="Creator",
            required=True,
            key=f"split{version}",
            label_visibility="collapsed",
        )
        group = split.lower()
        amounts = (
            frame.groupby(group, sort=False)
            .spend_INR.sum()
            .sort_values(ascending=False, kind="stable")
        )
        colors = {name: COLORS[i % len(COLORS)] for i, name in enumerate(amounts.index)}
        chart = go.Figure(
            go.Pie(
                labels=amounts.index,
                values=amounts.values,
                hole=0.67,
                sort=False,
                marker={
                    "colors": list(colors.values()),
                    "line": {"width": 3, "color": "white"},
                },
                textinfo="none",
                customdata=[inr(x) for x in amounts],
                hovertemplate="%{label}<br>%{customdata}  (%{percent})<extra></extra>",
            )
        )
        noun = group + ("s" if len(amounts) != 1 else "")
        chart.add_annotation(
            x=0.5,
            y=0.5,
            text=f"<b>{len(amounts)}</b><br>{noun}",
            showarrow=False,
            font={"size": 17},
        )
        chart.update_layout(
            height=235, margin={"t": 5, "b": 5, "l": 0, "r": 0}, showlegend=False
        )
        largest = amounts.index[0]
        share = amounts.iloc[0] / plan.chosen.spend
        st.plotly_chart(
            chart,
            width="stretch",
            config={"displayModeBar": False},
            alt=f"Largest {group} share is {largest} at {share:.1%} of committed spend.",
        )
        st.caption(
            f"Largest share  \u00b7  {largest}  \u00b7  {inr(amounts.iloc[0])} ({share:.1%})"
        )
    with right.card("Creator ranking", icon=":material/leaderboard:"):
        choice = st.segmented_control(
            "Rank by",
            ["Spend", "Views", "Views per \u20b9"],
            default="Spend",
            required=True,
            label_visibility="collapsed",
            key=f"rank{version}",
        )
        field = {
            "Spend": "spend_INR",
            "Views": "expected_views",
            "Views per \u20b9": "efficiency",
        }[choice]
        rows = (
            frame.assign(efficiency=frame.expected_views / frame.spend_INR)
            .nlargest(7, field)
            .iloc[::-1]
        )
        labels = [
            inr(x)
            if choice == "Spend"
            else f"{x:,.0f}"
            if choice == "Views"
            else f"{x:,.2f}"
            for x in rows[field]
        ]
        bars = go.Figure(
            go.Bar(
                y=rows.creator,
                x=rows[field],
                orientation="h",
                marker_color=[colors[t] for t in rows[group]],
                text=labels,
                textposition="outside",
                cliponaxis=False,
                customdata=rows.topic,
                hovertemplate="%{y} / %{customdata}<br>%{text}<extra></extra>",
            )
        )
        bars.update_layout(
            height=235,
            margin={"l": 0, "r": 90, "t": 5, "b": 5},
            bargap=0.42,
            xaxis={"visible": False, "range": [0, max(1, rows[field].max()) * 1.05]},
            yaxis={"type": "category", "automargin": True},
        )
        st.plotly_chart(
            bars,
            width="stretch",
            config={"displayModeBar": False},
            alt=f"{rows.creator.iloc[-1]} ranks first by {choice.lower()} at {labels[-1]}.",
        )
        st.caption(
            f"Showing {len(rows)} of {len(frame)} selected creators. Views are simulated averages."
        )
