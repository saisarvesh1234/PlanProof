"""Decision-first controls for the full campaign studio."""

import sqlite3

import streamlit as st

from .advisor import (
    SAVINGS_THRESHOLD,
    compare_text,
    conflicts,
    converse,
    executive,
    leader,
    no_decision,
    opportunities,
    resolution,
)
from .decisions import STRATEGIES, delta, replan
from .portraits import portrait
from .reports import inr


def brand_settings(db):
    invalid = False
    try:
        prefs = db.preferences()
    except ValueError:
        invalid = True
        prefs = {}
        st.warning(
            "Saved brand preferences could not be read. Review and save them again before starting a campaign."
        )
    with st.expander("Brand preferences", icon=":material/tune:"):
        st.caption(
            "Save once for new campaigns in this workspace. Existing versions stay unchanged."
        )
        with st.form("brand_form"):
            name = st.text_input(
                "Brand name", value=prefs.get("name", ""), max_chars=60
            )
            style = st.selectbox(
                "Default strategy",
                STRATEGIES,
                index=STRATEGIES.index(prefs.get("strategy", "Balanced")),
            )
            small = st.checkbox(
                "Favor smaller creators", value=prefs.get("prefer_small", False)
            )
            avoid = st.text_input(
                "Always avoid these phrases",
                ", ".join(prefs.get("avoid", [])),
                max_chars=300,
            )
            if st.form_submit_button("Save preferences"):
                try:
                    db.save_preferences(
                        name,
                        style,
                        small,
                        [w.strip() for w in avoid.split(",") if w.strip()],
                    )
                    st.session_state["brand_saved"] = True
                    st.rerun()
                except sqlite3.Error:
                    st.error(
                        "Preferences could not be saved. Check the local history folder."
                    )
    if st.session_state.pop("brand_saved", False):
        st.success("Preferences saved for new campaigns.")
    if invalid:
        return None
    return prefs


def apply_preview(p, q, dirty, save, key, label, people, *, primary=False):
    st.write(people.display(compare_text(p, q)))
    st.caption(
        f"New limit {inr(q.brief.budget)}  /  {q.brief.strategy}  /  {len(q.chosen.posts)} creators"
    )
    if st.button(
        people.display(label),
        disabled=dirty,
        key=key,
        icon=":material/check_circle:" if primary else ":material/arrow_forward:",
        type="primary" if primary else "secondary",
        width=320 if primary else "content",
    ):
        save(q, turn=(label, compare_text(p, q)))


def conversation(v, m, llm, save, dirty, prior, db, x, people):
    p = v.plan
    state = st.session_state
    thread = state.setdefault("conversations", {}).setdefault(
        v.id, {"messages": [], "focus": None}
    )
    with st.form(f"ask-{v.id}", clear_on_submit=True, border=False):
        left, right = st.columns([4, 1.3], vertical_alignment="bottom")
        question = left.text_input(
            "Ask a question or change the plan",
            key=f"question-{v.id}",
            placeholder="Cut the budget to \u20b96,00,000",
            max_chars=500,
            disabled=dirty,
        )
        submit = right.form_submit_button(
            "Apply or explain", disabled=dirty, type="primary", width="stretch"
        )
    top = leader(p)
    rejected = next(
        (c.creator for c in p.pool if c.creator not in p.chosen.posts), None
    )
    examples = [f"Why {top}?", f"What if {top} fails?", "Make it safer"]
    if rejected:
        examples.insert(1, f"Why not {rejected}?")
    if prior:
        examples.append("Undo")
    with st.container(horizontal=True, gap="small"):
        for example in examples:
            if st.button(
                people.display(example),
                key=f"shortcut-{v.id}-{example}",
                disabled=dirty,
            ):
                submit = True
                question = example
        with st.popover("More examples"):
            st.caption("Questions show a preview. Direct changes save a new version.")
            st.write("How much budget is left?")
            st.write("Who has the highest audit risk?")
            st.write("What if they miss delivery?")
            st.write("How about ₹6.5 lakh?")
            st.write("What changed?")
            st.write("Who is our most important creator?")
            st.write("What if they fail?")
            st.write("Replace them with someone safer")
            st.write(
                "I don't like the most expensive creator. Replace them without increasing my budget."
            )
            st.write("Cut the budget by 20% and use more small creators")
            st.write("Set the target to 2 million views")
            st.write("Add skincare")
            st.write("Avoid medical claims")
            st.write("Compare plans")
    if submit and not dirty:
        thread.pop("preview", None)
        try:
            with st.spinner("Checking your request against the saved plan"):
                old = db.get(prior).plan if prior else None
                reply = converse(
                    p, people.resolve(question, p.pool), m, llm, thread["focus"], old
                )
                if reply.action == "rebuild":
                    import pandas as pd

                    from .simulation import build

                    q = build(
                        x, pd.Timestamp(p.date), reply.update, m, p.assumptions, llm
                    )
                    reply.preview = q
                    reply.update = None
                    reply.text = f"Rechecked {len(q.pool)} eligible creators. Topics {', '.join(q.brief.topics)}. Avoid {', '.join(q.brief.avoid) or 'none'}. Review before saving."
                if reply.action == "undo":
                    if not prior:
                        raise ValueError(
                            "This is the first version. There is nothing to undo."
                        )
                    previous = db.get(prior).plan
                    save(
                        previous,
                        turn=(question, f"Restored v{prior}. " + delta(p, previous)),
                    )
                if reply.action == "compare":
                    state.compare_now = True
                    reply.text = "Open Strategies below to see all three side by side."
                if reply.update:
                    q = replan(p, reply.update, m)
                    save(q, turn=(question, compare_text(p, q)), focus=reply.creator)
                if reply.creator:
                    thread["focus"] = reply.creator
                if reply.preview:
                    thread["preview"] = reply.preview
                thread["messages"] = (thread["messages"] + [(question, reply.text)])[
                    -12:
                ]
        except (ValueError, TypeError, OSError, RuntimeError, sqlite3.Error) as e:
            st.error(
                people.display(str(e).splitlines()[0])
                + " Your saved plan is unchanged."
            )
    history = thread["messages"]
    if history:
        st.text("You asked  /  " + people.display(history[-1][0]))
        st.info(
            people.display(history[-1][1]).replace("[", r"\[").replace("<", r"\<"),
            icon=":material/auto_awesome:",
        )
        if "preview" in thread:
            with st.container(border=True):
                apply_preview(
                    p,
                    thread["preview"],
                    dirty,
                    save,
                    f"accept-reply-{v.id}",
                    "Use this preview",
                    people,
                    primary=True,
                )
        if len(history) > 1:
            with st.expander(
                "Earlier messages in this session", icon=":material/history:"
            ):
                for question, answer in history[:-1]:
                    with st.chat_message("user"):
                        st.text(people.display(question))
                    with st.chat_message("assistant"):
                        st.text(people.display(answer))


def advice(v, m, llm, dirty, save, people):
    p = v.plan
    s = st.session_state
    token = (v.campaign, v.id, p.model, m.get("id"))
    if s.get("screened") != token:
        with st.spinner("Checking savings, missed delivery and replacement options"):
            s.checks = opportunities(p, m)
            s.screened = token
            s.pop("ordered_summary", None)
    loss, options, attempted, reason = s.checks
    top = leader(p)
    a, b = st.columns(2)
    with a.card("Budget check", icon=":material/savings:", height="stretch"):
        suggestion = next(
            ((k, q) for k, q in options.items() if not k.startswith("Backup")), None
        )
        if suggestion:
            label, q = suggestion
            st.subheader(label, anchor=False)
            st.write(
                f"{inr(q.chosen.spend)} buys {sum(q.chosen.posts.values())} posts. {q.stats.success:.1%} chance of reaching {q.brief.target:,} views, compared with {p.stats.success:.1%} today."
            )
            st.caption(
                f"Average views change by {q.stats.mean - p.stats.mean:+,.0f}. P10 changes by {q.stats.p10 - p.stats.p10:+,.0f}."
            )
            with st.expander("Compare and switch", icon=":material/compare_arrows:"):
                apply_preview(
                    p, q, dirty, save, f"savings-{v.id}", "Use suggested plan", people
                )
        elif p.stats.success < SAVINGS_THRESHOLD:
            st.write("Changing strategy alone did not improve the target chance.")
            st.caption(
                f"The median is {p.stats.median:,.0f} views. Consider revising the goal or budget."
            )
        else:
            st.write("No lower-cost option cleared the savings check.")
        if attempted:
            st.caption(
                "Checked "
                + ", ".join(map(inr, attempted))
                + f". First cheaper option meeting a {SAVINGS_THRESHOLD:.0%} simulated threshold wins. Search limited to 60% and 80% of budget."
            )
    with b.card("Delivery risk", icon=":material/shield:", height="stretch"):
        st.write(
            f"If **{people.name(top)}** misses every post, the target chance changes from **{p.stats.success:.1%}** to **{loss['Target %']:.1f}%**."
        )
        st.caption(
            f"Mean views become {loss['Mean views']:,}. The full price still applies after booking."
        )
        q = options.get(f"Backup without {top}")
        if q:
            with st.expander("Review backup before booking", icon=":material/shield:"):
                apply_preview(
                    p,
                    q,
                    dirty,
                    save,
                    f"backup-{v.id}",
                    f"Switch to backup without {top}",
                    people,
                )
        elif reason:
            st.caption(people.display(reason))
    cases = conflicts(p)
    with st.expander(
        f"How the agents resolved disagreements ({len(cases)})", icon=":material/forum:"
    ):
        if cases:
            st.caption(
                "A forecast above the usual views or rising topic activity conflicts with an audit risk above 0.35. This index is not a failure probability."
            )
            chosen = st.selectbox(
                "Review a decision",
                [c.creator for c in cases],
                format_func=people.name,
                key=f"dispute-{v.id}",
            )
            c = next(c for c in cases if c.creator == chosen)
            portrait(c, people)
            st.write(people.display(resolution(p, c)))
            st.caption(
                "Decision by "
                + (
                    "local language model"
                    if len(c.decision.evidence) == 1
                    else "planner rules"
                )
                + "  /  "
                + people.display(", ".join(c.decision.evidence))
            )
            if c.decision.action == "balance":
                st.caption("The ordinary scoring rule was retained.")
            elif st.button(
                "Check the effect on purchases", key=f"effect-{v.id}-{chosen}"
            ):
                shadow = no_decision(p, c, m)
                st.write(
                    "Here is what changes if we remove only this penalty or cap and keep the forecasts and risk inputs fixed."
                )
                st.write(
                    people.display(compare_text(p, shadow))
                    if shadow.chosen.posts != p.chosen.posts
                    else "The final purchases are identical."
                )
        else:
            st.write("No creator triggered the disagreement rule for this plan.")
    with st.expander("Executive summary", icon=":material/description:"):
        if llm and st.button("Prioritize findings with Qwen", key=f"exec-{v.id}"):
            try:
                s.ordered_summary = executive(p, loss, options, llm)
            except (
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                OSError,
                AttributeError,
            ):
                st.warning(
                    "The local model could not prioritize the findings. Showing the calculated summary."
                )
        st.text(people.display(s.get("ordered_summary") or executive(p, loss, options)))
        st.caption(
            "Copy this summary for review. All figures come from the planner. Qwen can choose which finding comes first."
        )
