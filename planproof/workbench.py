"""Interactive planning and historical development checks."""

import pandas as pd
import streamlit as st

from .data import history
from .decisions import STRATEGIES, change, damage, delta, edit, outcome, replan
from .reports import inr


def metrics(p):
    return {
        "Strategy": p.brief.strategy,
        "Spend": inr(p.chosen.spend),
        "Creators": len(p.chosen.posts),
        "Mean views": round(p.stats.mean),
        "P10": round(p.stats.p10),
        "Target %": round(100 * p.stats.success, 1),
        "Views / INR": round(p.stats.mean / p.chosen.spend, 3),
    }


def compare(p, m, version, save, dirty, people):
    s = st.session_state
    st.subheader("Compare strategies", anchor=False)
    st.caption(
        "Growth emphasizes central forecasts. Balanced combines central and low estimates. Conservative penalizes repeat and topic exposure more heavily. All three use identical simulation draws."
    )
    if st.button(
        "Compare three plans", icon=":material/compare_arrows:", disabled=dirty
    ) or s.pop("compare_now", False):
        with st.spinner("Optimizing three strategies"):
            plans = [
                p
                if p.brief.strategy == name
                else replan(p, edit(p.brief, strategy=name), m)
                for name in STRATEGIES
            ]
            s.comparison = (version, plans)
    if s.get("comparison", (None,))[0] == version:
        plans = s.comparison[1]
        st.dataframe(
            pd.DataFrame([metrics(z) for z in plans]),
            hide_index=True,
            alt="Simulated strategy comparison using the same creators and budget",
        )
        top = max(z.stats.mean / z.chosen.spend for z in plans)
        best = [
            z.brief.strategy
            for z in plans
            if abs(z.stats.mean / z.chosen.spend - top) < 1e-8
        ]
        st.write("Best simulated views per rupee / " + ", ".join(best))
        if len({tuple(sorted(z.chosen.posts.items())) for z in plans}) < 3:
            st.info("Some strategies chose the same mix under these constraints.")
        for col, z in zip(st.columns(3), plans, strict=True):
            if col.button(
                "Use " + z.brief.strategy,
                disabled=dirty or z.brief.strategy == p.brief.strategy,
                width="stretch",
            ):
                save(z)
    st.divider(gap="small")
    st.subheader("Replace a creator", anchor=False)
    selected = list(p.chosen.posts)
    spare = [c.creator for c in p.pool if c.creator not in selected]
    if not spare:
        st.info(
            "Every eligible creator is in the plan. Broaden the brief to find alternatives."
        )
        return
    a, b = st.columns(2)
    old = a.selectbox("Remove", selected, format_func=people.name, key=f"out-{version}")
    new = b.selectbox("Bring in", spare, format_func=people.name, key=f"in-{version}")
    if st.button("Preview replacement", disabled=dirty):
        s.swap = (version, old, new, replan(p, change(p.brief, [new], [old]), m))
    if s.get("swap", ())[:3] == (version, old, new):
        new_plan = s.swap[-1]
        st.write(people.display(delta(p, new_plan)))
        if st.button("Save replacement", disabled=dirty):
            save(new_plan)


def stress_test(p, m, version, save, dirty, people):
    st.subheader("What if the plan fails?", anchor=False)
    selected = list(p.chosen.posts)
    chosen = st.multiselect(
        "Unavailable creators",
        selected,
        format_func=people.name,
        default=[],
        key=f"down-{version}",
    )
    topic = st.selectbox(
        "Topic losing interest", ["None", *p.stats.exposure], key=f"topic-{version}"
    )
    loss = st.slider(
        "Loss of topic views (%)",
        0,
        100,
        50,
        disabled=topic == "None",
        key=f"loss-{version}",
    )
    cut = st.slider("Reduce budget (%)", 0, 90, 0, step=5, key=f"cut-{version}")
    dependence = st.slider(
        "Repeat dependence during disruption",
        0.0,
        1.0,
        p.assumptions.dependence,
        key=f"dep-{version}",
    )
    st.caption(
        "Missing posts still cost full price. A lower budget applies to the recovery plan only. Recovery assumes you can change the mix before booking."
    )
    s = st.session_state
    key = (version, tuple(chosen), topic, loss, cut, dependence)
    if st.button("Simulate and recover", disabled=dirty):
        from .simulation import assemble

        params = {
            "absent": chosen,
            "topic": None if topic == "None" else topic,
            "loss": loss / 100,
            "dependence": dependence,
        }
        damaged = damage(p, m, **params)
        b = edit(
            change(p.brief, drop=chosen),
            budget=round(p.brief.budget * (100 - cut) / 100),
            strategy="Conservative",
        )
        pool = [
            c.model_copy(update={"score": c.score * (1 - loss / 100)})
            if c.topic == topic
            else c
            for c in p.pool
        ]
        a = p.assumptions.model_copy(update={"dependence": dependence})
        try:
            candidate = assemble(pool, pd.Timestamp(p.date), b, m, a, p.usage)
            recovery = damage(candidate, m, **params)
            s.recovery = (key, damaged, recovery, candidate, None)
        except ValueError as exc:
            s.recovery = (key, damaged, None, None, str(exc))
    if s.get("recovery", (None,))[0] == key:
        _, damaged, recovery, q, error = s.recovery
        rows = [
            {
                "Scenario": "Saved plan",
                "Mean views": round(p.stats.mean),
                "P10": round(p.stats.p10),
                "Target %": round(100 * p.stats.success, 1),
            },
            {"Scenario": "Disrupted", **damaged},
        ]
        if q:
            rows.append({"Scenario": "Recovery under disruption", **recovery})
        st.dataframe(
            rows,
            hide_index=True,
            alt="Mean, downside and goal probability before disruption and after recovery",
        )
        if error:
            st.warning(error)
        if q:
            st.write(
                f"Recovery spend {inr(q.chosen.spend)}. "
                + ", ".join(
                    f"{people.name(k)} ({n})" for k, n in q.chosen.posts.items()
                )
            )
            st.caption(
                "Saving retains the chosen mix, creator exclusions, budget and repeat dependence. The topic loss is a temporary stress test. Saved forecasts use normal topic conditions."
            )
            if st.button("Save recovery mix", disabled=dirty):
                save(q.model_copy(update={"pool": p.pool}))


def evidence(x, p, q):
    st.subheader("How the agents reached a decision", anchor=False)
    intel, trend, audit = st.columns(3)
    for col, name, signal, good, detail in [
        (
            intel,
            "Influencer Intel",
            f"{q.forecast.central:,.0f} views",
            q.forecast.central >= q.forecast.usual,
            f"Typical post {q.forecast.usual:,.0f} views",
        ),
        (
            trend,
            "Trend Scout",
            f"{q.trend:.2f}x activity",
            q.trend >= 1,
            f"Publishing trend / primary topic {q.topic}",
        ),
        (
            audit,
            "Campaign Auditor",
            f"{q.audit.risk:.2f} risk",
            q.audit.risk <= 0.35,
            f"{q.fit:.0%} of recent posts match",
        ),
    ]:
        with col.container(border=True):
            st.caption(name)
            st.markdown(f"**{signal}**")
            st.badge(
                "Support" if good else "Review", color="green" if good else "orange"
            )
            st.caption(detail)
    st.write(
        f"**{q.decision.action.capitalize()}** / {q.decision.reason}. "
        + {
            "limit": "35% score reduction and one post maximum.",
            "balance": "Standard weighting.",
            "discount": "20% score reduction.",
        }[q.decision.action]
    )
    st.caption("A warning calls for review. It does not establish misconduct.")
    hist = history(x[x.creator == q.creator], pd.Timestamp(p.date)).tail(20)
    if len(hist):
        from .agents import local_spike

        st.caption(
            f"Recent paired spike signal {local_spike(hist):.2f} / higher indicates a larger surprise relative to previous posts."
        )
        st.line_chart(
            pd.DataFrame(
                {
                    "Previous posts": hist.views.to_numpy(),
                    "Central forecast": q.forecast.central,
                    "Low": q.forecast.low,
                    "High": q.forecast.high,
                },
                index=range(1, len(hist) + 1),
            ),
            height=225,
            alt="Recent eligible post views against the next-post forecast and 80% range",
        )
        st.caption(
            "Posts run from oldest to newest. Horizontal lines show the current forecast, not past predictions."
        )


def replay(x, p, day, version, people):
    st.subheader("Reveal the next 28 days", anchor=False)
    cutoff = pd.Timestamp(p.date)
    if cutoff + pd.Timedelta(days=28) > day:
        st.caption(
            "Start a new campaign on a replay date to compare later outcomes. The latest planning date has no visible follow-up window."
        )
        return
    st.caption(
        "Development replay only. The follower comparison uses the same budget, price tiers and exclusions. Missing posts count as zero. Late snapshot views and subscriber counts can overstate what was known. Outcomes measure historical posts, not paid lift."
    )
    if p.brief.include:
        st.caption("Required creators are a manager preference in your plan only.")
    if st.button("Reveal later outcomes", key=f"show-{version}"):
        a, b, spend = outcome(x, p)
        st.write(
            f"**{sum(a.values()):,} views** versus {sum(b.values()):,} for followers. Difference {sum(a.values()) - sum(b.values()):+,}. Spend {inr(p.chosen.spend)} vs {inr(spend)}."
        )
        rows = pd.DataFrame(
            [
                {
                    "Creator": people.name(c),
                    "Expected": round(p.stats.expected.get(c, 0)),
                    "Replay": a.get(c, 0),
                    "Follower strategy": b.get(c, 0),
                }
                for c in sorted(set(a) | set(b))
            ]
        )
        st.bar_chart(
            rows,
            x="Creator",
            y=["Expected", "Replay", "Follower strategy"],
            stack=False,
            alt="Forecast and later outcomes by creator compared with follower allocation",
        )
        st.dataframe(
            rows, hide_index=True, alt="Expected and replay views for both allocations"
        )


def research_summary(posts):
    import json

    from .discovery import ROOT

    source = ROOT / "replays.json"
    if not source.exists():
        return
    try:
        report = json.loads(source.read_text(encoding="utf8"))
        if report["posts"] != posts:
            return
        results = report["summary"]["all"]
        rows = pd.DataFrame(report["replays"]).sort_values("delta")
    except (OSError, ValueError, KeyError, TypeError):
        st.caption("The saved replay summary is unavailable.")
        return
    with st.expander("Public development results", icon=":material/insights:"):
        st.write(
            f"Across {results['count']} feasible scenarios, PlanProof had **{results['wins']} wins, {results['ties']} ties and {results['losses']} losses** against follower ranking. Median difference {results['median_delta']:+,.0f} views."
        )
        st.caption(
            "These are earlier experiments across seven topic groups, separate from your campaign. Two 28-day periods reuse creators across budgets. Rates are fictional. Late snapshot views can include activity beyond the replay window."
        )
        st.caption(
            "Largest losses appear first. The followers column shows views obtained by the follower strategy."
        )
        st.dataframe(
            rows.rename(
                columns={
                    "followers": "Follower views",
                    "views": "Plan views",
                    "delta": "Difference",
                    "brief": "Topic group",
                    "budget": "Budget (INR)",
                    "comparison_spend": "Follower spend",
                }
            ),
            hide_index=True,
            alt="Historical budget comparisons with losses first",
        )
