import os
import sqlite3
import uuid
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from planproof.access import history_path
from planproof.advisor import leader, read_goal, summary
from planproof.briefing import EXCLUSIVE_NOTE, extract
from planproof.data import TOPICS
from planproof.decisions import (
    STRATEGIES,
    command,
    coverage,
    money_summary,
    suggestion,
)
from planproof.discovery import EXTRA, PILOT, enrich
from planproof.forecast_trial import dashboard_model, revision
from planproof.guidance import advice, brand_settings, conversation
from planproof.identities import Directory
from planproof.llm import Local, models, respond
from planproof.pipeline import SAMPLES, build, setup
from planproof.portraits import portrait, roster
from planproof.reports import inr, pdf, scenarios, table
from planproof.store import Store
from planproof.studio import LOGO, allocation_charts, preview
from planproof.types import POPULAR_RULE, Assumptions, Brief
from planproof.workbench import compare, evidence, replay, stress_test

st.set_page_config(
    page_title="PlanProof | Campaign studio",
    layout="wide",
    page_icon=":material/insights:",
)
# Keep native expander semantics and the same contrast in the dark sidebar.
st.html("""
<style>
[class*="st-key-accept-reply-"] button {
    min-height: 3.5rem;
}
[class*="st-key-accept-reply-"] button p {
    font-size: 1.125rem;
    font-weight: 700;
}
details > summary {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: .75rem;
    min-height: 3.5rem !important;
    padding: .75rem 1rem !important;
    background: #efedff !important;
    color: #292054 !important;
}
details > summary p {
    font-size: 1.125rem !important;
    font-weight: 650;
    line-height: 1.3;
    white-space: normal;
    text-wrap: balance;
}
details > summary > span {
    gap: .75rem !important;
    align-items: center;
}
details > summary [aria-hidden="true"] {
    font-size: 1.45rem;
    color: #5836c9;
}
details > summary::after {
    content: "";
    flex: none;
    width: .6rem;
    height: .6rem;
    border: solid currentColor;
    border-width: 0 3px 3px 0;
    transform: translateY(-2px) rotate(45deg);
    margin-right: .2rem;
}
details > summary:hover {
    background: #ded8ff !important;
}
details[open] > summary {
    background: #5836c9 !important;
    color: white !important;
}
details[open] > summary [aria-hidden="true"] { color: white; }
details[open] > summary::after { transform: translateY(2px) rotate(225deg); }
details > summary:focus-visible {
    outline: 3px solid #14748a;
    outline-offset: -3px;
}
@media (max-width: 600px) {
    details > summary { padding: .75rem !important; }
    details > summary p { font-size: 1rem !important; }
}
</style>
""")

source = os.getenv("PLANPROOF_CSV")
database = history_path(source)


@st.cache_resource(max_entries=2)
def workspace(source, model_revision, data_revision):
    root = Path("runs/competition" if source else "runs/demo")
    if source and (root / "final").exists():
        raise ValueError("Official run sealed")
    x, _, day, m = setup(root, Path(source) if source else None)
    latest = m[10]
    if source:
        x = enrich(x, m[10]["lock"])
        try:
            latest = dashboard_model(m[10])
        except (OSError, ValueError, KeyError, TypeError):
            st.warning(
                "The expanded forecast could not be verified. Using the original pilot model."
            )
    return x, day, m[10], latest, Directory(x.creator.unique() if source else ())


@st.cache_data(ttl=10)
def detect():
    return models()


s = st.session_state
s.setdefault("campaign", uuid.uuid4().hex[:8])
Path("runs").mkdir(exist_ok=True)
try:
    db = Store(database)
except sqlite3.Error as error:
    st.error(
        f"Cannot open the campaign history. Check the database path and permissions. {error}"
    )
    st.stop()
with st.sidebar:
    st.image(LOGO, width=183, alt="PlanProof")
    st.caption("CREATOR CAMPAIGN STUDIO")
    if st.button(
        "New campaign", width="stretch", type="primary", icon=":material/add:"
    ):
        s.pop("version", None)
        s.campaign = uuid.uuid4().hex[:8]
        st.rerun()
    st.divider(gap="small")
    st.caption("WORKSPACE")
    st.badge(
        "Public pilot" if source else "SYNTHETIC DEMO",
        icon=":material/database:",
        color="blue" if source else "violet",
    )
    available = detect()
    model = st.selectbox(
        "Reasoning",
        ["Limited mode"] + available,
        index=1 if available else 0,
        format_func=lambda name: (
            "Qwen 0.5B" if name.startswith("Qwen2.5-0.5B") else name
        ),
    )
    llm = Local(model, max_resolutions=3) if model != "Limited mode" else None
    if llm:
        st.caption(
            ":material/bolt: Local model connected. Qwen reviews up to three conflicts. Rules resolve the rest."
        )
    elif not available:
        st.caption("Model offline. Planning and budget edits are available.")
    else:
        st.caption("Using the form and rule-based explanations.")
    if st.button("Refresh local models", icon=":material/refresh:", type="tertiary"):
        detect.clear()
        st.rerun()
    st.divider(gap="small")
    profile = brand_settings(db) if "version" not in s else {}
    st.subheader("Decision history", anchor=False)
    versions = db.versions()
    if not versions:
        st.caption("Your first saved plan will appear here.")
    names = db.labels() if versions else {}
    for i, c, t, a in versions:
        if st.button(
            f"{names.get(i) or c}  /  v{i}" + ("  Approved" if a else ""),
            icon=":material/check_circle:" if a else ":material/history:",
            key=f"v{i}",
            help=f"{c} / {t} UTC",
            type="primary" if s.get("version") == i else "secondary",
            width="stretch",
        ):
            s.version = i
            s.campaign = c
            st.rerun()
    st.caption("Approval records intent only. No money moves and nobody is contacted.")
if profile is None:
    st.stop()
try:
    folder = Path("runs/competition" if source else "runs/demo")
    if source and (folder / "final").exists():
        raise ValueError("Official run sealed")
    model_file = folder / "training-v2.json"
    with st.spinner(
        "Preparing campaign forecasts. First startup may take a few minutes."
    ):
        x, day, m, latest_model, people = workspace(
            source,
            model_file.stat().st_mtime_ns if model_file.exists() else None,
            (
                Path(source).stat().st_mtime_ns,
                EXTRA.stat().st_mtime_ns if EXTRA.exists() else None,
                revision(),
            )
            if source
            else None,
        )
except (OSError, ValueError, TypeError, sqlite3.Error, RuntimeError) as e:
    st.error(str(e))
    st.stop()
try:
    v = db.get(s.version) if "version" in s else None
except ValueError:
    st.error(
        "This saved version is unavailable. Choose another version or start a new campaign."
    )
    st.stop()
p = v.plan if v else None
latest_day = day
if p:
    day = pd.Timestamp(p.date)
else:
    start = pd.Timestamp(m["lock"]["tune"])
    choices = [latest_day, start, start + pd.Timedelta(days=28)]
    day = st.sidebar.selectbox(
        "Planning window",
        choices,
        format_func=lambda t: (
            ("Latest" if t == latest_day else "Replay") + f" / {t:%d %b %Y}"
        ),
        key="window" + s.campaign,
    )
if source:
    # Replay dates precede model selection. Preserve historical plans and
    # their model IDs, including revisions of older saved campaigns.
    if day == latest_day and (not p or p.model == latest_model["id"]):
        m = latest_model
    if m.get("version") == "v3":
        st.sidebar.caption(
            "Influencer Intel v3 · Up to 60 prior posts"
            if m.get("context")
            else "Influencer Intel v3 · 10 prior posts"
        )
    else:
        st.sidebar.caption("Influencer Intel v2 · Original pilot forecast")
    st.sidebar.caption(
        f"Development data / {x.creator.nunique():,} creators. Titles include related terms. Snapshot totals can include later views."
    )
if day != latest_day:
    st.info(
        "Historical replay. Build your plan before revealing the next 28 days. All prices are simulated."
    )
with st.container(
    horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"
):
    st.title(
        "Campaign studio" if not p else "Campaign overview",
        anchor=False,
        width="content",
    )
    st.caption(
        f":material/calendar_today: Planning date  {day:%d %b %Y}   /   {s.campaign}",
        width="content",
    )


def save(plan, *, turn=None, focus=None):
    new_id = db.save(s.campaign, plan)
    if v:
        chats = s.setdefault("conversations", {})
        old = chats.get(v.id, {})
        messages = list(old.get("messages", []))
        if turn:
            messages.append(turn)
        chats[new_id] = {"messages": messages[-12:], "focus": focus or old.get("focus")}
    s.version = new_id
    st.rerun()


@st.cache_data(max_entries=32)
def count_matches(_x, date, revision, json_brief):
    return coverage(_x, date, Brief.model_validate_json(json_brief))


def count(b):
    return count_matches(x, day, (m["id"], len(x)), b.model_dump_json())


def create(b, a):
    with st.spinner("Forecasting creator performance and testing delivery risks"):
        new = build(x, day, b, m, a, llm)
        save(new)


def check(b):
    total, usable = count(b)
    rule = "one-popular-creator limit" if b.limit_popular else "mega-creator limit"
    st.caption(
        f"{total} match your brief / {usable} available after the {rule}. At least 4 needed."
    )
    if usable < 4:
        proposal = suggestion(x, day, b)
        if proposal:
            suggested, n = proposal
            st.info(
                f"Related topics / {', '.join(t for t in suggested.topics if t not in b.topics)}. This would give {n} usable creators."
            )
            return suggested if n >= 4 else None
        st.info(
            "Try a broader topic or another planning date. Your exclusions still apply."
        )
    return None


confirmed = True
if p:
    editor = st.expander("Edit campaign brief", icon=":material/tune:")
    main_action = editor
else:
    form_col, preview_col = st.columns([1.52, 1], gap="medium")
    starter = form_col.card(
        "What should this campaign achieve?",
        icon=":material/auto_awesome:",
        height="content",
    )
    editor = form_col.expander(
        "Adjust budget, topics and stress settings",
        expanded=False,
        icon=":material/tune:",
    )
    main_action = form_col.container()
    with starter:
        st.caption(
            "Start with an example or write your own brief. Include a budget and a view target if you have them."
        )
        choices = ["Daily sunscreen", "Gaming headset", "Protein snack", "Custom"]
        idx = st.segmented_control(
            "Starting point",
            range(4),
            format_func=lambda i: choices[i],
            default=1 if source else 0,
            required=True,
            wrap=True,
            width="stretch",
            key="start" + s.campaign,
        )
        b = SAMPLES[idx] if idx < 3 else None
        key = f"{s.campaign}-{idx}-new"
        text = st.text_area(
            "Campaign goal",
            value=b.goal if b else "",
            height=100,
            key="goal" + key,
            placeholder="Launch sunscreen for college students with 10 lakh. Avoid medical claims.",
        )
        objective, audience = money_summary(text)
        st.caption(
            f"{objective}  /  Audience request · {audience}. Forecasts cover views only. Audience demographics and sales are unverified."
        )
        if profile:
            st.text(
                f"Brand · {profile.get('name') or 'My workspace'}  /  {profile['strategy']}  /  Avoid {', '.join(profile['avoid']) or 'none'}"
                + ("  /  Favor smaller creators" if profile["prefer_small"] else "")
            )
        custom = not b or text != b.goal
        try:
            fields = extract(text)
        except ValueError as error:
            fields = None
            st.warning(str(error))
        clarification = st.container()
        if text.strip() and any(
            w in text.lower() for w in ("guarantee", "sales", "conversions", "revenue")
        ):
            st.warning("I can estimate views only. Results cannot be guaranteed.")
        sentence_area = st.container()
with editor:
    if p:
        b = p.brief
        key = f"{s.campaign}-{v.id}"
        text = st.text_area("Campaign goal", value=b.goal, key="goal" + key)
        # Never replay amounts from the original text over a later saved revision.
        custom = text != p.brief.goal
        fields = None
        if custom:
            try:
                fields = extract(text)
            except ValueError as error:
                st.warning(str(error))

    # Populate the editor before either button can build. Re-key an input only
    # when its inferred default changes, so reruns keep deliberate form edits.
    interpreted = fields.settings(profile) if fields and custom else None
    amount = fields.budget if fields else None
    goal_views = fields.target if fields else None
    left, right = st.columns(2)
    budget = left.number_input(
        "Budget (INR)",
        1,
        100000000,
        amount or (b.budget if b else 1000000),
        step=10000,
        key=f"b{key}-{amount}",
    )
    target = right.number_input(
        "Target views",
        1,
        value=goal_views or (b.target if b else 1000000),
        key=f"t{key}-{goal_views}",
    )
    suggested_topics = (
        interpreted["topics"] if interpreted else b.topics if b and not custom else []
    )
    if fields and fields.review:
        notice = editor if p else clarification
        notice.warning(
            "I can’t enforce these exact counts or durations. Please review them separately. "
            + ", ".join(fields.review)
        )
        confirmed = notice.checkbox(
            "Continue without enforcing those requests",
            key=f"review-{key}-{hash(text)}",
        )
    topics = st.multiselect(
        "Relevant topics",
        TOPICS,
        default=suggested_topics,
        key=f"topics{key}-{','.join(suggested_topics)}",
    )
    blocked = (
        interpreted["avoid"]
        if interpreted
        else list(
            dict.fromkeys(
                profile.get("avoid", []) + (b.avoid if b and not custom else [])
            )
        )
    )
    avoid = st.text_input(
        "Exclude phrases, separated by commas",
        ", ".join(blocked),
        key=f"avoid{key}-{blocked}",
    )
    single = bool((p and b.exclusive_video) or (fields and fields.exclusive_video))
    exclusive = st.checkbox(
        "No other promotions in the same video",
        value=single,
        key=f"exclusive{key}-{single}",
        help="A booking condition to confirm with each creator. Historical titles cannot verify compliance.",
    )
    stated_cap = bool(fields and fields.limit_popular)
    use_cap = stated_cap or bool(p and b.limit_popular)
    limit_popular = st.checkbox(
        POPULAR_RULE,
        value=use_cap,
        disabled=stated_cap,
        key=f"popular-{key}-{stated_cap}-{use_cap}",
        help="This creator is optional. The limit counts people, so repeat posts from the same creator are allowed.",
    )
    original_assumptions = p.assumptions if p else Assumptions(shock=0.45)
    a = fields.assumptions(original_assumptions) if fields else original_assumptions
    with st.expander("Stress assumptions", icon=":material/tune:"):
        st.caption("Test tougher conditions. Missed posts still cost the full rate.")
        ca, cb, cc = st.columns(3)
        miss = ca.slider(
            "Miss probability",
            0.0,
            1.0,
            a.miss,
            key=f"m{key}-{a.miss}",
            help="Probability that a paid post never goes live.",
        )
        shock = cb.slider(
            "Topic shock strength",
            0.0,
            1.0,
            a.shock,
            key=f"s{key}-{a.shock}",
            help="How strongly a shared topic affects reach across creators.",
        )
        dep = cc.slider(
            "Repeat dependence",
            0.0,
            1.0,
            a.dependence,
            key=f"d{key}-{a.dependence}",
            help="How closely one creator's repeat posts perform together.",
        )
    if not p:
        with preview_col:
            if fields is not None:
                preview(idx, fields.budget or budget, fields.target or target)
                if fields.stress:
                    st.caption(
                        "From your sentence  /  "
                        + "  /  ".join(
                            f"{name} {value:g}" for name, value in fields.stress.items()
                        )
                    )
            else:
                st.caption("Check the highlighted value to see your campaign preview.")
        with starter:
            if fields and custom and text.strip():
                with clarification:
                    st.markdown("**What I understood**")
                    st.text(
                        f"Topics · {', '.join(suggested_topics) or ('Choose in settings' if not llm else 'Ask Qwen with the sentence button')}"
                        + (f"\nExclude · {', '.join(blocked)}" if blocked else "")
                        + f"\nStrategy · {interpreted['strategy']}"
                        + (
                            " · Prefer creators under 50,000 followers"
                            if interpreted["prefer_small"]
                            else ""
                        )
                    )
                    if limit_popular:
                        st.caption(POPULAR_RULE + ". Booking one is optional.")
                    if not fields.target:
                        st.caption(f"Using the target from settings · {target:,} views")
            if fields and fields.exclusive_video:
                clarification.info(EXCLUSIVE_NOTE)
            if custom and text.strip() and fields is not None and fields.budget is None:
                with clarification:
                    st.caption(
                        "What is your spending limit? Change the amount in settings or confirm it here."
                    )
                    confirm = st.checkbox(
                        f"Use {inr(budget)} for this brief",
                        key=f"confirm-{key}-{budget}-{hash(text)}",
                    )
                    confirmed = confirmed and confirm
            sentence = sentence_area.button(
                "Plan from my sentence",
                type="primary",
                icon=":material/auto_awesome:",
                width="stretch",
                disabled=not text.strip() or fields is None or not confirmed,
                key="plan_sentence",
            )
            sentence_area.caption(
                "Your sentence takes priority. Use Build spending plan for manual edits."
            )
            if sentence and fields and confirmed:
                s.pop("inferred", None)
                try:
                    with st.spinner("Reading the budget, view target and topics"):
                        parsed = read_goal(fields, target, profile, llm, budget)
                    s.inferred = (key, text, day, budget, target, profile, parsed)
                except (OSError, ValueError, TypeError, RuntimeError) as error:
                    st.error("Check your brief. " + str(error).splitlines()[0])

    if p:
        style = st.selectbox(
            "Strategy",
            STRATEGIES,
            index=STRATEGIES.index(b.strategy),
            key="style" + key,
        )
        small = st.checkbox(
            "Prefer creators under 50,000 followers",
            value=b.prefer_small,
            key="small" + key,
        )
        reset = st.checkbox("Clear required and excluded creators", key="reset" + key)
    else:
        inferred = s.get("inferred")
        if (
            confirmed
            and fields
            and inferred
            and inferred[:6] == (key, text, day, budget, target, profile)
        ):
            parsed = inferred[-1]
            if exclusive or limit_popular:
                parsed = parsed.model_copy(
                    update={
                        "exclusive_video": parsed.exclusive_video or exclusive,
                        "limit_popular": parsed.limit_popular or limit_popular,
                    }
                )
            with starter:
                st.write(
                    f"**{inr(parsed.budget)}** / {', '.join(parsed.topics)} / Avoid {', '.join(parsed.avoid) or 'none'}"
                )
                try:
                    if not fields.topics:
                        st.info(
                            "Qwen suggested these topics. Review them before building your plan."
                        )
                        sentence = st.button(
                            "Use these suggested topics", key="use-suggested-" + key
                        )
                    extra = check(parsed)
                    more = extra and st.button(
                        "Plan with related topics", key="extend" + key
                    )
                    if (sentence and count(parsed)[1] >= 4) or more:
                        create(
                            extra if more else parsed,
                            fields.assumptions(
                                Assumptions(miss=miss, shock=shock, dependence=dep)
                            ),
                        )
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    sqlite3.Error,
                    RuntimeError,
                ) as e:
                    st.error(str(e))
    if not p:
        style = profile.get("strategy", "Balanced")
        small = profile.get("prefer_small", False)
        if interpreted:
            style, small = interpreted["strategy"], interpreted["prefer_small"]
    if topics and p:
        st.caption(
            f"Spend limit per creator: {inr(budget * 35 // 100)}. At least four creators, up to three posts each."
        )
    dirty = False
    try:
        brief = Brief(
            goal=text,
            topics=topics,
            avoid=list(
                dict.fromkeys(
                    profile.get("avoid", [])
                    + [w.strip() for w in avoid.split(",") if w.strip()]
                )
            ),
            budget=budget,
            target=target,
            exclusive_video=exclusive,
            limit_popular=limit_popular,
            strategy=style,
            prefer_small=small,
            include=b.include if p and not reset else [],
            exclude=b.exclude if p and not reset else [],
        )
        assumptions = Assumptions(miss=miss, shock=shock, dependence=dep)
        dirty = bool(p and (brief != p.brief or assumptions != original_assumptions))
        manual_ok = confirmed
        if custom and fields is None:
            manual_ok = main_action.checkbox(
                "Ignore the unclear sentence and use only the settings",
                key=f"manual-only-{key}-{hash(text)}",
            )
        elif (amount and amount != budget) or (goal_views and goal_views != target):
            main_action.warning(
                f"Your sentence specifies {inr(amount or budget)} for {goal_views or target:,} views. "
                f"The form has {inr(budget)} for {target:,} views."
            )
            manual_ok = confirmed and main_action.checkbox(
                "Use these different form amounts for this plan",
                key=f"override-{key}-{amount}-{goal_views}-{budget}-{target}",
            )
        if not p:
            with main_action:
                st.caption(
                    f"Build with {inr(budget)} for {target:,} target views using the settings above."
                )
                broader = check(brief)
                if (
                    broader
                    and st.button("Build with related topics", disabled=not manual_ok)
                    and manual_ok
                ):
                    create(broader, assumptions)
        submit_form = main_action.button(
            "Build spending plan" if not p else "Recalculate",
            type="primary" if p else "secondary",
            key="build_manual",
            disabled=not manual_ok,
            icon=":material/arrow_forward:",
            width="stretch",
        )
        if submit_form and manual_ok:
            create(brief, assumptions)
    except (OSError, ValueError, TypeError, sqlite3.Error, RuntimeError) as e:
        if text.strip() and topics:
            st.error(str(e))
        elif text.strip() and fields:
            main_action.caption(
                "Select a relevant topic in settings to build manually."
            )
        dirty = True
if not p:
    st.stop()
if dirty:
    st.warning(
        "Unsaved edits. Results and exports below belong to the stored version. Recalculate before approval."
    )
r = p.stats
with st.container(horizontal=True, vertical_alignment="center"):
    st.badge(f"VERSION {v.id}", color="violet")
    st.badge(
        "APPROVED" if v.approved else "FOR REVIEW",
        color="green" if v.approved else "orange",
        icon=":material/verified:" if v.approved else ":material/schedule:",
    )
    st.caption(
        f"{sum(p.chosen.posts.values())} posts   /   {len(p.chosen.posts)} creators   /   {p.assumptions.n:,} scenarios"
    )
with st.card("My recommendation", icon=":material/auto_awesome:"):
    if source:
        top = leader(p)
        portrait(
            next(c for c in p.pool if c.creator == top), people, "Most expected views"
        )
        st.caption(
            "Names and portraits are fictional. Use a full name when asking about a creator."
        )
    st.write(people.display(summary(p)))
    st.caption("Use Approve & export below to record your choice. No money moves.")
    if r.success < 0.5:
        st.warning(
            f"The target is unlikely at this spend. The simulated median is {r.median:,.0f} views. Try a lower target or compare strategies."
        )
    st.caption(
        f"{p.brief.strategy}  /  {', '.join(p.brief.topics)}  /  Limit {inr(p.brief.budget)}  /  "
        + ("Repaired after simulation" if p.accepted else "Original mix retained")
    )
    st.caption(
        f"View target {p.brief.target:,}  /  Topic shock {p.assumptions.shock:g}  /  Miss probability {p.assumptions.miss:.1%}  /  Repeat dependence {p.assumptions.dependence:g}"
    )
    if p.brief.limit_popular:
        st.caption(p.popular_summary)
    if p.brief.exclusive_video:
        st.warning(EXCLUSIVE_NOTE)
    if p.brief.avoid:
        st.caption(
            "Exclusions screen recent titles and captions. Review each proposed video for content compliance."
        )
    if p.brief.avoid or p.brief.prefer_small or p.brief.exclude or p.brief.include:
        st.caption(
            f"Avoid {', '.join(p.brief.avoid) or 'none'}  /  Required {', '.join(map(people.name, p.brief.include)) or 'none'}  /  Excluded {', '.join(map(people.name, p.brief.exclude)) or 'none'}"
            + ("  /  Favor smaller creators" if p.brief.prefer_small else "")
        )
    if any(
        k in p.brief.goal.lower()
        for k in ("guarantee", "revenue", "sales", "conversion")
    ):
        st.caption(
            "Only simulated views are estimated. Sales and guaranteed results are unsupported."
        )
if any(call.get("fallback") for call in p.usage):
    st.warning(
        "The local model missed one or more decisions. The planner applied its reliability discount to those creators. See Decision evidence for details."
    )
prior = next((i for i, c, _, _ in db.versions() if c == v.campaign and i < v.id), None)
if prior:
    try:
        previous = db.get(prior).plan
    except ValueError:
        st.warning("The previous version could not be read for comparison.")
        previous = None
    if previous:
        st.caption(
            f"Since v{prior} / budget {inr(previous.brief.budget)} to {inr(p.brief.budget)} / "
            f"mean views {r.mean - previous.stats.mean:+,.0f} / "
            f"worst tenth {r.worst - previous.stats.worst:+,.0f} / "
            f"{len(set(previous.chosen.posts) - set(p.chosen.posts))} creators removed"
        )
cols = st.columns(4)
for col, (title, value, icon, note) in zip(
    cols,
    [
        (
            "Committed plan cost",
            inr(p.chosen.spend),
            "payments",
            "Cost of all planned posts at fictional rates.",
        ),
        (
            "Simulated mean views",
            f"{r.mean:,.0f}",
            "trending_up",
            "Average reach across the simulated campaigns.",
        ),
        (
            "P10 views",
            f"{r.p10:,.0f}",
            "shield",
            "10th percentile of simulated views. This is not a guaranteed minimum.",
        ),
        (
            "Chance of target",
            f"{r.success:.1%}",
            "flag",
            f"Share of simulations reaching {p.brief.target:,} views.",
        ),
    ],
    strict=True,
):
    col.metric(title, value, icon=f":material/{icon}:", help=note, border=True)
conversation(v, m, llm, save, dirty, prior, db, x, people)
try:
    advice(v, m, llm, dirty, save, people)
except (ValueError, RuntimeError) as error:
    st.warning(f"Extra checks unavailable. {error}")

# Keep the campaign navigation easy to scan without changing other tab groups.
st.html("""
<style>
.st-key-campaign_sections {
    container-type: inline-size;
}
.st-key-campaign_sections [role="tablist"] {
    display: grid;
    grid-template-columns: 1fr 1fr 1.35fr 1.55fr .8fr 1.55fr;
    gap: .375rem;
    padding: .375rem;
    background: #ebeaf9;
    border-radius: 1rem;
}
.st-key-campaign_sections [role="tab"] {
    justify-content: center;
    min-width: 0;
    overflow: hidden;
    min-height: 3.25rem;
    height: auto;
    padding: .625rem .375rem;
    border-radius: .75rem;
    color: #282548;
}
.st-key-campaign_sections [role="tab"] p {
    font-size: 1.125rem;
    font-weight: 650;
    line-height: 1.25;
    white-space: normal;
    text-align: center;
    overflow-wrap: anywhere;
}
.st-key-campaign_sections [role="tab"]:hover {
    background: #fff;
    color: #4927b5;
}
.st-key-campaign_sections [role="tab"][aria-selected="true"] {
    background: #5836c9;
    color: white;
    box-shadow: 0 2px 4px #27125b30;
}
.st-key-campaign_sections [role="tab"]:focus-visible {
    outline: 3px solid #14748a;
    outline-offset: 1px;
}
@container (max-width: 56rem) {
    .st-key-campaign_sections [role="tablist"] { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@container (max-width: 33rem) {
    .st-key-campaign_sections [role="tablist"] { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .st-key-campaign_sections [role="tab"] p { font-size: 1rem; }
}
</style>
""")
alloc, options, stress, proof, historical, export = st.tabs(
    [
        "Allocation",
        "Strategies",
        "Stress & repair",
        "Decision evidence",
        "Replay",
        "Approve & export",
    ],
    key="campaign_sections",
)
with options:
    try:
        compare(p, m, v.id, save, dirty, people)
    except ValueError as error:
        st.warning(str(error))
with historical:
    replay(x, p, latest_day, v.id, people)
    if day == latest_day and m["lock"]["fingerprint"] == PILOT and EXTRA.exists():
        from planproof.workbench import research_summary

        research_summary(len(x))
with alloc:
    frame = table(p).sort_values("spend_INR", ascending=False)
    roster(p, people)
    frame["creator"] = frame.creator.map(people.name)
    allocation_charts(frame, p, v.id)
    st.subheader("Creator breakdown", anchor=False)
    st.caption(
        f"{inr(p.brief.budget)} total budget   /   {inr(p.brief.budget * 35 // 100)} maximum per creator"
    )
    for c in ["unit_INR", "spend_INR"]:
        frame[c] = frame[c].map(inr)
    st.dataframe(
        frame.drop(columns="source").rename(
            columns={
                "unit_INR": "Per post",
                "spend_INR": "Spend",
                "creator": "Creator",
                "topic": "Topic",
                "posts": "Posts",
                "expected_views": "Expected views",
                "low_per_post": "Low per post",
                "high_per_post": "High per post",
            }
        ),
        hide_index=True,
        width="stretch",
        alt="Selected creators, costs and forecast ranges per post",
    )
    st.caption(
        "Expected views include missed posts. Low and high estimates describe a published post. Prices are fictional."
    )
    if p.brief.budget * 0.35 < 300000:
        st.info("The 35% cap excludes every ₹3,00,000 post.")
    rejected = [q.creator for q in p.pool if q.creator not in p.chosen.posts]
    if rejected:
        st.write(
            "Highest scoring unselected creators per rupee · "
            + " · ".join(map(people.name, rejected[:5]))
        )
with stress:
    if p.model == m["id"]:
        stress_test(p, m, v.id, save, dirty, people)
    st.divider(gap="small")
    st.subheader("How much reach survives a bad week?", anchor=False)
    tail, mean = st.columns(2)
    for dest, heading, value, before in (
        (tail, "Worst tenth", p.after.worst, p.before.worst),
        (mean, "Average views", p.after.mean, p.before.mean),
    ):
        with dest.container(border=True):
            st.caption(heading + " / candidate vs original")
            st.markdown(f"**{before:,.0f} \u2192 {value:,.0f}**")
            st.badge(
                f"{value - before:+,.0f} views",
                color="green"
                if value > before
                else "orange"
                if value < before
                else "gray",
            )

    fig = go.Figure()
    for name, z, color in [
        ("Original", p.before, "#6344DF"),
        ("Candidate", p.after, "#0AAB99"),
    ]:
        fig.add_histogram(
            x=z.totals, name=name, opacity=0.62, marker_color=color, nbinsx=48
        )
    fig.add_vline(x=p.brief.target, line_dash="dot", annotation_text="Target")
    fig.update_layout(
        barmode="overlay",
        height=310,
        margin={"t": 25, "l": 0, "r": 0, "b": 0},
        xaxis_title="Simulated views",
        yaxis_title="Scenarios",
    )
    fig.update_layout(yaxis_title="Scenarios", legend={"orientation": "h", "y": -0.25})
    st.plotly_chart(
        fig,
        width="stretch",
        alt=f"Reach distributions against a target of {p.brief.target:,} views. Selected P10 is {r.p10:,.0f}.",
    )
    below = sum(total < r.p10 for total in r.totals)
    st.write(
        f"{below:,} of {len(r.totals):,} scenarios fall below P10 ({r.p10:,.0f} views). "
        f"The average gap below target across all trials is {r.shortfall:,.0f} views."
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "plan": k,
                    "mean": z.mean,
                    "median": z.median,
                    "P10": z.p10,
                    "P90": z.p90,
                    "worst_tenth": z.worst,
                    "spend": inr(o.spend),
                }
                for k, z, o in [
                    ("Original", p.before, p.original),
                    ("Candidate", p.after, p.alternative),
                ]
            ]
        ).round(),
        hide_index=True,
        alt="Simulated views and spend for the original plan and proposed repair",
    )
    st.write(
        f"Require 3% more worst-decile views and retain 95% of mean views on both banks. Confirmation changes the worst tenth by {p.after.worst - p.before.worst:+,.0f} and mean by {p.after.mean - p.before.mean:+,.0f} views."
    )
    st.caption(
        "The search considers higher risk penalties, affordable extra posts and one-for-one swaps."
    )
    changes = [
        f"{people.name(q.creator)} {p.original.posts.get(q.creator, 0)} → {p.alternative.posts.get(q.creator, 0)}"
        for q in p.pool
        if p.original.posts.get(q.creator) != p.alternative.posts.get(q.creator)
    ]
    st.write(" · ".join(changes) or "No distinct candidate found")
    st.write(
        "Shared topic exposure · "
        + " · ".join(f"{k} {inr(z)}" for k, z in r.exposure.items())
    )
    st.write(
        "Largest losses in bottom tenth · "
        + " · ".join(
            f"{people.name(k)} {z:,.0f}"
            for k, z in sorted(r.downside.items(), key=lambda i: -i[1])[:4]
        )
    )
    st.caption(
        f"{p.assumptions.n} paired trials per bank. Each topic shares a shock across all creators. Audit indices are not failure probabilities."
    )
with proof:
    from planproof.agents import review_order

    sort_by = st.radio(
        "Review order",
        ["Value", "Risk", "Spike review"],
        horizontal=True,
        key=f"review-{v.id}",
    )
    records = {q.creator: q.audit for q in p.pool}
    ids = (
        list(records)
        if sort_by == "Value"
        else review_order(records, spikes=sort_by == "Spike review")
    )
    if sort_by != "Value":
        if sort_by == "Spike review":
            st.caption(
                "Sorted by unusual two-week increases in views. This catches more spikes but misses other issues and raises more false alarms. Allocation scores stay unchanged."
            )
        st.dataframe(
            [
                {
                    "Creator": people.name(i),
                    "Risk": round(records[i].risk, 2),
                    "Two-week rise": round(records[i].surge, 2),
                    "Posts": p.chosen.posts.get(i, 0),
                }
                for i in ids[:10]
            ],
            hide_index=True,
            alt="First ten candidates for manual review",
        )
    c = st.selectbox(
        "Inspect an eligible creator",
        ids,
        format_func=people.name,
        key=f"inspect-{v.id}-{sort_by}",
    )
    q = next(q for q in p.pool if q.creator == c)
    portrait(q, people)
    evidence(x, p, q)
    st.write(people.display(respond(p, "Why " + c + "?")))
    if st.button("Show the trade-off", key=f"why-{v.id}-{c}"):
        st.info(people.display(command(p, "Why " + c + "?", m)))
    exposure, reach, reliability = st.columns(3)
    for column, name, value, detail in [
        (
            exposure,
            "Posts selected",
            str(p.chosen.posts.get(c, 0)),
            f"{inr(q.price)} per post",
        ),
        (
            reach,
            "Views per post",
            f"{q.forecast.central:,.0f}",
            f"Usual {q.forecast.usual:,.0f}",
        ),
        (
            reliability,
            "Risk index",
            f"{q.audit.risk:.2f} / 1",
            "Higher means more unusual activity",
        ),
    ]:
        with column.container(border=True):
            st.caption(name)
            st.subheader(value, anchor=False)
            st.caption(detail)
    st.subheader("Posting consistency", anchor=False)
    for slot, weight in enumerate(q.delivery, 1):
        st.progress(
            float(weight),
            text=f"{slot} {'post' if slot == 1 else 'posts'} or more   /   {weight:.0%}",
        )
    if "burst" in q.audit.model_fields_set:
        st.caption(
            f"Two-week surge score {q.audit.burst:.2f}. Higher scores indicate a more unusual increase relative to nearby posts."
        )
    st.caption(
        "Consistency and audit signals guide ranking. They are separate from simulated miss probabilities."
    )
    st.write(
        f"Intel · usual {q.forecast.usual:,.0f} → central {q.forecast.central:,.0f} · 80% range {q.forecast.low:,.0f}–{q.forecast.high:,.0f}"
    )
    st.write(
        f"Scout · primary topic {q.topic}, growth {q.trend:.2f}×    /    Auditor · fit {q.fit:.0%}, longest gap {q.audit.gap} days, paired spike {q.audit.spike:.2f}, topic shift {q.audit.drift:.0%}"
    )
    st.write(", ".join(q.audit.flags) or "No warning thresholds crossed")
    st.caption(
        people.display(q.decision.action + " · " + ", ".join(q.decision.evidence))
    )
    if source:
        st.caption(f"Reference ID for matching records · {c}")
    st.json({"model": p.model, "calls": p.usage}, expanded=False)
with export:
    st.subheader("Decision summary", anchor=False)
    if p.brief.exclusive_video:
        st.warning(EXCLUSIVE_NOTE)
    st.caption(
        "Approval records your decision. It does not book creators or transfer funds."
    )
    st.write(
        f"Version {v.id} commits **{inr(p.chosen.spend)}** with a **{r.success:.1%}** simulated chance of reaching {p.brief.target:,} views."
    )
    latest = next(i for i, campaign, _, _ in versions if campaign == v.campaign)
    if v.approved:
        st.success("Recorded " + v.approved + " UTC")
    elif latest != v.id:
        st.info(
            f"This is an earlier version. Open v{latest} to approve the latest plan."
        )
    elif st.button("Approve this version", disabled=dirty, type="primary"):
        try:
            db.approve(v.id)
            st.rerun()
        except ValueError as e:
            st.error(str(e))
    st.divider(gap="small")
    st.subheader("Campaign files", anchor=False)
    st.caption(
        "Get creator costs and trial outcomes as CSV files, or share the decision as a PDF."
    )
    if source:
        st.caption(
            "The allocation CSV includes fictional names and reference IDs. The PDF uses fictional names."
        )
    export_key = (str(database), v.campaign, v.id, "aliases-v1")
    if s.get("export_key") != export_key:
        s.downloads = [
            (
                "Allocation",
                table(p, people=people).to_csv(index=False).encode("utf-8-sig"),
                "csv",
            ),
            ("Scenarios", scenarios(p).to_csv(index=False).encode(), "csv"),
        ]
        try:
            s.downloads.append(
                ("Report", pdf(p, people=people) if source else pdf(p), "pdf")
            )
        except (OSError, ValueError) as error:
            s.pop("export_key", None)
            st.warning(
                f"PDF unavailable. {error} You can still download both CSV files."
            )
        else:
            s.export_key = export_key
    for column, (title, content, ext) in zip(st.columns(3), s.downloads):
        column.download_button(
            "Download " + title,
            content,
            f"{title}-v{v.id}.{ext}",
            mime="application/pdf" if ext == "pdf" else "text/csv",
            icon=":material/download:",
            on_click="ignore",
            width="stretch",
        )
