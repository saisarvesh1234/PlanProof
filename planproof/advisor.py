"""Campaign assistant. Resolve requests against the displayed plan only."""

import json
import re
from dataclasses import dataclass

from .briefing import (
    _AMOUNT,
    EXCLUSIVE_NOTE,
    SAFER,
    SMALL,
    Sentence,
    booking_terms,
    extract,
    money,
    parts,
    preferences,
)
from .decisions import change, command, damage, delta, edit, replan
from .reports import inr
from .types import Brief, Plan

ID = re.compile(r"\b(?:c\d+|p[a-f0-9]{12})\b", re.IGNORECASE)
SAVINGS_THRESHOLD = 0.95


def has_budget(text):
    return extract(text).budget is not None


def read_goal(text, target, profile, llm=None, budget=None):
    fields = text if isinstance(text, Sentence) else extract(text)
    if fields.budget is None and not budget:
        raise ValueError("What is your maximum spend in rupees?")
    suggestions = (
        llm.suggest_topics(fields.language) if llm and not fields.topics else ()
    )
    return fields.brief(
        target=target, budget=budget, profile=profile, suggestions=suggestions
    )


def leader(p):
    return max(p.stats.expected, key=p.stats.expected.get)


def summary(p):
    stats = p.stats
    count = sum(v >= p.brief.target for v in stats.totals)
    headline = (
        "Review the target before booking"
        if stats.success < 0.5
        else "Review the downside before booking"
        if stats.p10 < p.brief.target
        else f"Consider the {p.brief.strategy} plan"
    )
    return (
        f"{headline}. Book {sum(p.chosen.posts.values())} posts from {len(p.chosen.posts)} creators "
        f"for {inr(p.chosen.spend)}. {count:,} of {len(stats.totals):,} simulations reach "
        f"{p.brief.target:,} views ({stats.success:.1%}). "
        f"About one in ten outcomes are below {stats.p10:,.0f} views. "
        f"{leader(p)} contributes the most expected views ({stats.expected[leader(p)]:,.0f})."
    )


def conflicts(p):
    return sorted(
        (
            c
            for c in p.pool
            if c.audit.risk > 0.35
            and (c.trend > 1 or c.forecast.central > c.forecast.usual)
        ),
        key=lambda c: (c.creator not in p.chosen.posts, -c.audit.risk),
    )


def resolution(p, c):
    action = {
        "limit": "Cap at one post",
        "discount": "Reduce the ranking score by 20%",
        "balance": "Keep the standard score",
    }[c.decision.action]
    return (
        f"{c.creator}  /  Intel forecasts {c.forecast.central:,.0f} views per post "
        f"against a usual {c.forecast.usual:,.0f}. Scout projects {c.trend:.2f} times normal publishing activity. "
        f"Auditor risk is {c.audit.risk:.2f} out of 1. {action}. {c.decision.reason}. "
        f"Final booking is {p.chosen.posts.get(c.creator, 0)} post(s)."
    )


def compare_text(p, q):
    return (
        f"{inr(q.chosen.spend)} for {sum(q.chosen.posts.values())} posts. "
        f"Target chance {p.stats.success:.1%} for {p.brief.target:,} views to {q.stats.success:.1%} for {q.brief.target:,} views. "
        f"Average views {q.stats.mean:,.0f} and P10 {q.stats.p10:,.0f}. " + delta(p, q)
    )


def no_decision(p, c, m):
    """Compare a single conflict to the ordinary ranking with other evidence fixed."""
    from .agents import utility

    ordinary = c.model_copy(
        update={
            "decision": c.decision.model_copy(update={"action": "balance"}),
            "score": utility(
                c.forecast.central, c.forecast.low, c.audit.risk, c.trend, c.fit
            ),
        }
    )
    shadow = p.model_copy(
        update={"pool": [ordinary if a.creator == c.creator else a for a in p.pool]}
    )
    return replan(shadow, p.brief, m)


def recovery(p, m, creator, safer=False, *, swap=False):
    if creator not in p.chosen.posts:
        raise ValueError(
            f"{creator} is not booked. Choose a booked creator to replace."
        )
    if creator in p.brief.include:
        raise ValueError(
            f"{creator} is required. Remove that requirement before trying a replacement."
        )
    b = change(p.brief, drop=[creator])
    if safer:
        b = edit(b, strategy="Conservative")
    return replan(p, b, m, swap_from=p.chosen if swap else None)


def opportunities(p, m):
    """Screen a small fixed set of alternatives. Never silently change the plan."""
    if p.model != m.get("id", "local"):
        raise ValueError(
            "Recalculate this saved version to compare it with the active model."
        )
    top = leader(p)
    loss = damage(p, m, absent=[top])
    options = {}
    attempted = []
    if p.stats.success >= SAVINGS_THRESHOLD:
        for percent in (60, 80):
            cap = p.brief.budget * percent // 100
            if not 0 < cap < p.chosen.spend:
                continue
            attempted.append(cap)
            try:
                q = replan(p, edit(p.brief, budget=cap), m)
            except ValueError:
                continue
            if q.stats.success >= SAVINGS_THRESHOLD and q.chosen.spend < p.chosen.spend:
                options["Save " + inr(p.chosen.spend - q.chosen.spend)] = q
                break
    else:
        for strategy in ("Growth", "Conservative", "Balanced"):
            if strategy == p.brief.strategy:
                continue
            q = replan(p, edit(p.brief, strategy=strategy), m)
            if q.stats.success > p.stats.success and q.stats.success > max(
                (v.stats.success for v in options.values()), default=0
            ):
                options = {"Improve target chance": q}
    try:
        options[f"Backup without {top}"] = recovery(p, m, top)
        reason = ""
    except ValueError as e:
        reason = str(e)
    return loss, options, attempted, reason


def executive(p, loss, options, llm=None):
    """Qwen chooses the emphasis and order. All factual text comes from plan records."""
    top = leader(p)
    facts = {
        "plan": summary(p),
        "risk": f"If {top} misses every post, full cost still applies. Simulated mean falls to "
        f"{loss['Mean views']:,} and target chance becomes {loss['Target %']:.1f}%.",
        "decision": (
            "A repair improved the average in the worst tenth while retaining at least 95% of mean views."
            if p.accepted
            else "No tested repair passed both downside and mean-view checks."
        ),
    }
    if p.brief.exclusive_video:
        facts["booking"] = EXCLUSIVE_NOTE
    cases = conflicts(p)
    if cases:
        facts["agents"] = resolution(p, cases[0])
    for i, (label, q) in enumerate(options.items()):
        facts[f"alternative{i}"] = label + ". " + compare_text(p, q)
    first = "risk" if p.stats.p10 < p.brief.target else "plan"
    if llm:
        choice = llm.ask(
            "Select the most important decision for the manager to read first. "
            "Consider the goal, possible savings and risk of missing the target.",
            json.dumps({"goal": p.brief.goal[:200], "facts": facts}),
            {"first": {"enum": list(facts)}},
        )
        if choice.get("first") not in facts:
            raise ValueError("The local model could not select a supported conclusion.")
        first = choice["first"]
    return "\n\n".join(
        [
            facts.pop(first),
            *facts.values(),
            "Simulation only. Prices are fictional. Audience demographics, paid lift and sales are unverified.",
        ]
    )


@dataclass
class Reply:
    text: str
    creator: str | None = None
    preview: Plan | None = None
    update: Brief | None = None
    action: str = ""


def modify(p, s, *, exclusive=False, popular=False):
    """Validate all requested changes together, or apply none."""
    clean, target = parts(s)
    changes = preferences(clean)
    if exclusive:
        changes["exclusive_video"] = True
    if popular:
        changes["limit_popular"] = True
    if target:
        changes["target"] = target
    if re.search(r"\b(?:do not|don't|not|never|instead of|except|unless|or)\b", clean):
        raise ValueError("I need one clear instruction. Which setting should change?")
    pct = re.findall(
        r"(cut|reduce|decrease|raise|increase|lower|drop|trim)\s+(?:(?:the|my|our|this)\s+)?(?:budget|spend|it)?\s*(?:by\s*)?(\d+(?:\.\d+)?)\s*%",
        clean,
    )
    if "%" in clean:
        if len(pct) != 1 or clean.count("%") != 1 or len(_AMOUNT.findall(clean)) != 1:
            raise ValueError("Use one percentage, for example 'Reduce budget by 20%'.")
        direction, n = pct[0]
        factor = 1 + (1 if direction in ("raise", "increase") else -1) * float(n) / 100
        if not 0 < factor * p.brief.budget <= 100_000_000:
            raise ValueError("That change is outside the supported budget range.")
        changes["budget"] = round(p.brief.budget * factor)
    elif _AMOUNT.search(clean):
        if not re.search(
            r"\b(?:budget|spend|cut|reduce|lower|raise|increase|trim|rupees|inr|rs|use)\b|\u20b9",
            clean,
        ):
            raise ValueError("Is that a budget in rupees or a target in views?")
        amounts = money(clean)
        if len(amounts) != 1:
            raise ValueError("What single budget should I use?")
        n = amounts[0]
        if re.search(r"\bby\s*(?:inr|rs\.?|\u20b9)?\s*\d", clean):
            if not re.search(
                r"\b(?:cut|reduce|lower|trim|decrease|raise|increase)\b", clean
            ):
                raise ValueError("Should I increase or reduce the budget?")
            n = p.brief.budget + (
                n if re.search(r"\b(?:raise|increase)\b", clean) else -n
            )
        changes["budget"] = n
    elif re.search(r"\b(?:budget|spend)\b", clean) and not re.search(
        r"\b(?:same|keep|unchanged)\b", clean
    ):
        raise ValueError("What budget should I use? Try 'Set budget to 6 lakh'.")
    if not changes:
        return None
    return edit(p.brief, **changes)


def explain(p, c, m, question, llm):
    """Contrast the actual allocation with the opposite booking constraint."""
    cid = c.creator
    selected = cid in p.chosen.posts
    if selected:
        reason = f"Booked {p.chosen.posts[cid]} post(s) from {cid}."
        b = change(p.brief, drop=[cid])
    else:
        if cid in p.brief.exclude:
            why = "is excluded by your brief"
        elif c.price * 100 > 35 * p.brief.budget:
            why = f"exceeds the per-creator cap of {inr(p.brief.budget * 35 // 100)}"
        else:
            why = "was outside the optimized mix under the active budget and risk rules"
        reason = f"{cid} {why}."
        b = change(p.brief, add=[cid])
    facts = {
        "forecast": f"Central forecast {c.forecast.central:,.0f} views per post",
        "trust": f"Audit risk {c.audit.risk:.2f} out of 1",
        "price": f"{inr(c.price)} per post",
    }
    focus = (
        "price"
        if re.search(r"\b(cost|price|fee|afford|expensive)\b", question, re.IGNORECASE)
        else "forecast"
    )
    attribution = ""
    if llm:
        try:
            # The creator and action have already been resolved. Only ask for
            # the evidence to lead with. Never let generated text supply figures.
            result = llm.ask(
                "What is the user asking about? Choose price for fees, affordability or cost, "
                "trust for reliability, and forecast for expected views or reach. "
                "Choose general for an unclear question.",
                question.replace(cid, "this creator"),
                {"focus": {"enum": ["price", "trust", "forecast", "general"]}},
            )
            if result.get("focus") in facts:
                focus = result["focus"]
                label = {"price": "price", "trust": "reliability", "forecast": "reach"}[
                    focus
                ]
                name = (
                    "Qwen 0.5B"
                    if getattr(llm, "model", "").startswith("Qwen2.5-0.5B")
                    else "Local model"
                )
                attribution = f"{name} identified {label} as the focus. "
        except (OSError, TypeError, ValueError, KeyError, AttributeError):
            pass
    if (
        not selected
        and cid not in p.brief.exclude
        and c.price * 100 > 35 * p.brief.budget
    ):
        cap = p.brief.budget * 35 // 100
        return Reply(
            f"{attribution}{cid} charges {inr(c.price)} per post at our simulated rate. "
            f"Your 35% cap is {inr(cap)} per creator. One post would exceed it by {inr(c.price - cap)}.",
            cid,
        )
    note = (
        attribution
        + reason
        + " "
        + " / ".join([facts.pop(focus), *facts.values()])
        + ". "
        + c.decision.reason
        + ". "
    )
    try:
        q = replan(p, b, m)
    except ValueError as error:
        return Reply(note + "The opposite choice is infeasible. " + str(error), cid)
    return Reply(
        note + ("Without " if selected else "With ") + cid + ", here is the tradeoff.",
        cid,
        q,
    )


def change_scope(b, s):
    """Topic and exclusion changes require a fresh eligibility pass."""
    from .products import product_topics as tags

    avoid = re.fullmatch(r"(?:please )?(?:avoid|exclude|block)\s+(.+)", s)
    topic = re.fullmatch(
        r"(?:please )?(add|include|focus on|switch to|change topics? to)(?: the)?(?: topics?)? (.+)",
        s,
    )
    if not (avoid or topic):
        return None
    if re.search(
        r"[?%\d]|\b(?:budget|target|safer|views|remove|instead|except|not|only)\b", s
    ):
        raise ValueError(
            "Change one topic or exclusion at a time. For example, 'Add skincare' or 'Avoid medical claims'."
        )
    if avoid:
        fields = extract(s)
        if (
            not fields.avoid
            or fields.budget
            or fields.target
            or fields.strategy
            or fields.prefer_small
        ):
            raise ValueError("Change the exclusions separately from other settings.")
        return edit(b, avoid=list(dict.fromkeys([*b.avoid, *fields.avoid])))
    if re.search(SAFER, s) or re.search(SMALL, s) or topic[2] in ("balanced", "growth"):
        return None
    items = [tags(part) for part in re.split(r",|\s+and\s+", topic[2])]
    if not all(items):
        raise ValueError(
            "I could not identify every topic. Choose them in Edit campaign brief."
        )
    requested = [t for group in items for t in group]
    if set(requested) & {name.lower() for name in b.avoid}:
        raise ValueError("That topic is also excluded. Review your exclusions first.")
    old = b.topics if topic[1] in ("add", "include") else []
    return edit(b, topics=list(dict.fromkeys(old + requested)))


_COSTLIEST = re.compile(
    r"\b(?:(?:the|my|our) )?(?:most expensive|priciest|costliest|highest[- ]priced) "
    r"(?:creator|influencer|booking)\b"
)
_SAME_SPEND = re.compile(
    r"(?:without (?:increasing|raising|changing|going over) (?:my |our |the )?(?:budget|spend)"
    r"|without spending more|(?:for|with|within|at) the same budget"
    r"|(?:and )?keep (?:my |our |the )?budget (?:the same|unchanged))$"
)


def booking_request(p, s, m, focus):
    """Resolve a price reference within this turn before using prior chat focus."""
    s = " ".join(s.rstrip("? …").split())
    highest = _COSTLIEST.search(s)
    limit = _SAME_SPEND.search(s)
    if not highest and not (limit and re.search(r"\b(?:replace|swap)\b", s)):
        return None
    if limit:
        s = s[: limit.start()].rstrip(" ,.")
    costs = {
        c.creator: c.price * p.chosen.posts[c.creator]
        for c in p.pool
        if c.creator in p.chosen.posts
    }
    if highest:
        peak = max(costs.values())
        tied = [cid for cid, cost in costs.items() if cost == peak]
        # For a tie, prefer a replaceable booking with the least expected views.
        focus = min(
            tied, key=lambda cid: (cid in p.brief.include, p.stats.expected[cid], cid)
        )
        s = _COSTLIEST.sub(focus.lower(), s)
        reason = (
            "shares the highest booking cost" if len(tied) > 1 else "costs the most"
        )
        count = p.chosen.posts[focus]
        note = f"{focus} {reason} at {inr(peak)} for {count} {'post' if count == 1 else 'posts'}. "
        if re.fullmatch(rf"(?:(?:who is|who's|which is|show me) )?{focus.lower()}", s):
            return Reply(
                note + "You can ask me to replace them without spending more.", focus
            )
    else:
        note = ""

    # A negative opinion is distinct from a negated command ("don't replace").
    dislike = re.match(
        r"i (?:don't like|do not like|dislike|don't want) (\w+)\b[.,! ]+", s
    )
    if dislike:
        focus = dislike[1]
        s = s[dislike.end() :].removeprefix("and ")
    request = re.fullmatch(
        r"(?:(?:can|could|would) you )?(?:please )?(?:replace|swap(?: out)?) "
        r"(\w+)(?: with someone else)?",
        s,
    )
    if not request:
        raise ValueError(
            "Try 'Replace the most expensive creator without spending more'."
        )
    ref = request[1]
    if ref in ("them", "him", "her"):
        ref = (focus or "").lower()
    cid = next((key for key in costs if key.lower() == ref), None)
    if not cid or (dislike and ref != dislike[1]):
        raise ValueError("Which booked creator should I replace? Use their name or ID.")
    q = recovery(p, m, cid, swap=True)
    if highest and len(tied) > 1:
        note += "Among tied creators you can replace, this one has the fewest expected views. "
    (incoming,) = q.chosen.posts.keys() - p.chosen.posts.keys()
    cost = costs[cid] + q.chosen.spend - p.chosen.spend
    count = q.chosen.posts[incoming]
    saving = p.chosen.spend - q.chosen.spend
    spend = (
        f"You save {inr(saving)}, bringing spend to {inr(q.chosen.spend)}."
        if saving
        else f"Total spend stays at {inr(q.chosen.spend)}."
    )
    note += (
        f"I suggest replacing {cid} with {incoming} for {inr(cost)} "
        f"({count} {'post' if count == 1 else 'posts'}). Other bookings stay the same. "
        f"{spend} Your budget stays at {inr(p.brief.budget)}."
    )
    replacement = next(c for c in q.pool if c.creator == incoming)
    if replacement.decision.action == "discount":
        share = cost / p.brief.budget
        note += (
            f" {replacement.fit:.0%} of recent posts by {incoming} match the brief. "
            f"Audit risk {replacement.audit.risk:.2f}/1 is a review score. "
            f"The optimizer selected this plan after a 20% score cut. This booking uses {share:.1%} of your budget "
            f"(35% cap). Check the flagged activity before booking."
        )
    return Reply(note, cid, q)


def plan_question(p, text, previous):
    """Answer read-only questions from the current or preceding saved version."""
    question = text.rstrip(" ?")
    if re.fullmatch(
        r"(?:what (?:has )?changed|compare (?:this |it )?(?:to |with )?(?:the )?(?:last|previous|earlier) (?:version|plan)|how (?:does this|is this) (?:compare|different))",
        question,
    ):
        if previous is None:
            return Reply(
                "This is your first version. There is no previous plan to compare."
            )
        return Reply(
            f"Compared with the previous plan, {delta(previous, p)} "
            f"Target chance {previous.stats.success:.1%} to {p.stats.success:.1%}."
        )
    if re.fullmatch(
        r"(?:what(?:'s| is) (?:our |my |the )?(?:remaining budget|budget|spend|cost|total cost|total spend|left|left over)|how much (?:money |budget )?(?:is left|is (?:still )?available|(?:have (?:we|i)|do (?:we|i)) (?:have )?left|are we spending|have we spent|does (?:it|this|the plan) cost))(?: (?:in|of|from) (?:my |our |the )?budget)?",
        question,
    ):
        return Reply(
            f"Planned spend {inr(p.chosen.spend)} of {inr(p.brief.budget)}. "
            f"Remaining {inr(p.brief.budget - p.chosen.spend)}. No payments have been made."
        )
    if re.fullmatch(
        r"(?:who (?:is|has) |who's |which creator (?:has |is ))(?:the )?(?:riskiest|highest (?:audit )?risk|least reliable)(?: creator| booking)?",
        question,
    ):
        worst = max(
            (c for c in p.pool if c.creator in p.chosen.posts),
            key=lambda c: c.audit.risk,
        )
        flags = ", ".join(worst.audit.flags) or "no specific flags"
        return Reply(
            f"{worst.creator} has the highest review score among booked creators "
            f"({worst.audit.risk:.2f}/1). The review shows {flags}. This is not a fraud probability. "
            "Ask 'What if they miss delivery?' or 'Replace them without spending more'.",
            worst.creator,
        )
    if re.fullmatch(
        r"(?:how (?:likely|confident) (?:are we|is it).*|(?:can|will|could) (?:we|i|this plan|this) (?:still )?(?:hit|reach|meet|achieve) (?:the |my |our )?(?:goal|target)|(?:how many|what) views (?:are we expecting|can i expect|can we expect|do we expect)|(?:what(?:'s| is) )?(?:our |the )?(?:projected|expected|estimated|forecast) (?:views|reach))",
        question,
    ) and not _AMOUNT.search(text):
        return Reply(summary(p))
    return None


def converse(p, text, m, llm=None, focus=None, previous=None):
    s = text.casefold().replace("’", "'").strip().rstrip(".! ")
    if not s:
        raise ValueError("Ask a question or describe one change.")
    if len(s) > 500:
        raise ValueError("Please shorten this to 500 characters.")
    if re.search(
        r"\b(?:guarantee\w*|sales|conversions?|revenue|roi|demographics?)\b", s
    ):
        return Reply(
            "I can estimate views only. Sales, demographics and guaranteed results cannot be verified. "
            + summary(p)
        )
    answer = plan_question(p, s, previous)
    if answer:
        return answer
    # Resolve short hypothetical amounts only when a rupee denomination
    # or explicit scale is present. Bare numbers still need clarification.
    amount = re.fullmatch(
        r"(?:what (?:if|about)|how about|could we (?:do it|manage) (?:for|with)|can we (?:do it|manage) (?:for|with))\s+((?:₹|rs\.?|inr)?\s*\d[\d,.]*\s*(?:lakh[s]?|lac[s]?|k|l|crore[s]?)?)\??",
        s,
    )
    if amount and re.search(r"[a-z₹]", amount[1]):
        s = f"what if the budget is {amount[1]}?"
    s = re.sub(
        r"^((?:please )?(?:raise|increase|lower|cut|reduce|trim)) it (by|to) ",
        r"\1 the budget \2 ",
        s,
    )
    if re.fullmatch(
        r"(?:and |also )?(?:how much (?:do they|does (?:he|she)) (?:cost|charge)|what(?:'s| is) their (?:fee|price|cost)|their fee)\??",
        s,
    ):
        s = "what is their price?"
    booking = booking_request(p, s, m, focus)
    if booking:
        return booking
    lookup = {c.creator.lower(): c for c in p.pool}
    ids = ID.findall(s)
    if any(i not in lookup for i in ids):
        raise ValueError(
            "That ID is outside this eligible pool. Pick a creator in Decision evidence."
        )
    if not ids and re.search(
        r"\b(?:they|them|their|that creator|this creator|he|she|him|her)\b", s
    ):
        if not focus or focus.casefold() not in lookup:
            raise ValueError("Which creator do you mean? Try 'Why " + leader(p) + "?'")
        s = re.sub(
            r"\b(?:they|them|their|that creator|this creator|he|she|him|her)\b",
            focus.lower(),
            s,
        )
        ids = [focus.lower()]
    if not ids and re.search(
        r"(?:top|leading|main|most important|best|biggest|largest) (?:creator|contributor|booking)|who .*most",
        s,
    ):
        top = leader(p)
        if not re.search(r"fail|miss|replace|remove|unavailable", s):
            return Reply(
                f"{top} leads with {p.stats.expected[top]:,.0f} expected views from "
                f"{p.chosen.posts[top]} post(s). Ask 'What if they fail?'",
                top,
            )
        ids = [top.lower()]
        s = re.sub(
            r"(?:top|leading|main|most important|best|biggest|largest) (?:creator|contributor|booking)",
            top.lower(),
            s,
        )
    if ids:
        c = lookup[ids[0]]
        cid = c.creator
        if re.search(
            r"\b(?:budget|spend|target|avoid|topics?)\b", s
        ) and not s.startswith("why"):
            raise ValueError(
                "Please change the creator and the campaign settings in separate steps."
            )
        if re.search(
            r"\b(?:fails?|miss(?:es|ed)?|unavailable|drops? out|no.show|cancel\w*)\b", s
        ):
            absent = list(dict.fromkeys(lookup[k].creator for k in ids))
            if not set(absent) <= set(p.chosen.posts):
                raise ValueError("Only booked creators can miss a delivery.")
            result = damage(p, m, absent=absent)
            note = (
                f"If {', '.join(absent)} miss delivery, the cost stays {inr(p.chosen.spend)}. "
                f"Mean views fall to {result['Mean views']:,}, P10 to {result['P10']:,}, "
                f"and target chance to {result['Target %']:.1f}%."
            )
            if len(absent) > 1:
                return Reply(note)
            try:
                q = recovery(p, m, cid)
            except ValueError as e:
                return Reply(note + " No backup available. " + str(e), cid)
            return Reply(
                note + " Before booking, you could switch to this backup.", cid, q
            )
        if re.search(r"\b(?:never|don't|do not|not remove)\b", s):
            raise ValueError(
                "No edits made. Specify which creator to include or remove."
            )
        if len(ids) == 1 and re.search(
            r"\b(?:replace|swap|alternative|substitute)\b", s
        ):
            safe = bool(re.search(SAFER, s))
            q = recovery(p, m, cid, safe)
            note = f"Alternative without {cid}."
            if safe:
                note += (
                    " The worst tenth improves."
                    if q.stats.worst > p.stats.worst
                    else " This conservative alternative does not improve the worst tenth."
                )
            return Reply(note, cid, q)
        if re.search(
            r"\b(?:remove|include|exclude|add|drop)\b.*\b(?:remove|include|exclude|add|drop)\b",
            s,
        ):
            raise ValueError("Use 'Replace ID with ID' to swap two creators.")
        if re.match(
            r"^(?:please )?(?:remove|exclude|drop|add|include|replace|swap)\b", s
        ):
            if re.search(SAFER, s) or re.search(SMALL, s):
                raise ValueError("Change the creator first, then the strategy.")
            b = command(p, s.removeprefix("please "), m)
            return Reply("Updated the creator requirements.", cid, update=b)
        if len(ids) > 1:
            raise ValueError(
                "Ask about one creator at a time, or use 'Replace ID with ID'."
            )
        # Inspect a forced alternative without committing it.
        return explain(p, c, m, text, llm)
    if re.fullmatch(
        r"(?:undo|undo (?:my previous|last) change|go back|compare(?: plans| strategies)?)",
        s,
    ):
        return Reply("", action="compare" if s.startswith("compare") else "undo")
    if re.fullmatch(
        r"(?:what is |what's )?(?:the |our )?(?:main |biggest |largest |worst )?risks?\??",
        s,
    ):
        return converse(p, "What if " + leader(p) + " fails?", m)
    if re.search(r"\bprevious budget\b", s):
        if not previous:
            raise ValueError("There is no previous budget for this campaign.")
        if _AMOUNT.search(s):
            raise ValueError("Choose the previous budget or a new amount.")
        s = s.replace("previous budget", f"budget to {previous.brief.budget}")
    s, exclusive, popular, counts = booking_terms(s)
    if counts:
        raise ValueError(
            "I cannot set exact booking counts or durations. Your plan is unchanged."
        )
    s = s.strip(" .")
    change_requested = change_scope(p.brief, s)
    if change_requested:
        if exclusive or popular:
            change_requested = edit(
                change_requested,
                limit_popular=popular or p.brief.limit_popular,
                exclusive_video=exclusive or p.brief.exclusive_video,
            )
        return Reply("Recheck eligibility", update=change_requested, action="rebuild")
    if not _AMOUNT.search(s) and re.search(
        r"\b(?:summary|summari[sz]e|feasible|realistic|achievable|enough|on track|chances?)\b",
        s,
    ):
        return Reply(summary(p))
    if re.search(
        r"\b(?:avoid|exclude|remove|include|without|add|topics?|swap|replace|drop)\b", s
    ):
        raise ValueError(
            "For topic or phrase changes, open Edit campaign brief. For a creator, include their ID."
        )
    if re.search(r"\b(?:cheaper|save money|save on|spend less)\b", s):
        return Reply(
            "See the checks below for tested savings and tradeoffs.", action="savings"
        )
    if (
        re.search(r"\b(?:posts?|creators?)\b", s)
        and _AMOUNT.search(s)
        and not re.search(SMALL, s)
    ):
        raise ValueError("Please change the budget separately from booking counts.")
    b = modify(p, s, exclusive=exclusive, popular=popular)
    if b:
        if b == p.brief:
            return Reply("Those settings are already active.")
        if "?" in s or re.match(r"what if|could|would|can |is |will |are ", s):
            return Reply(
                "Here is a preview. Your current version is unchanged.",
                preview=replan(p, b, m),
            )
        return Reply("Updated the brief.", update=b)
    result = command(p, text, m, llm)
    if isinstance(result, Brief):
        return Reply("Updated the brief.", update=result)
    if result == "compare":
        return Reply("", action="compare")
    return Reply(result)
