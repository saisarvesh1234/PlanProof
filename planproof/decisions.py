"""Auditable plan edits. Compare the same candidates under the same random shocks."""

import re
from decimal import Decimal

import numpy as np
import pandas as pd

from .agents import eligible
from .discovery import related
from .evaluate import realized
from .llm import respond
from .optimizer import optimize
from .simulation import Bank, assemble
from .types import POPULAR_THRESHOLD, Brief

STRATEGIES = ["Growth", "Balanced", "Conservative"]


def edit(b, **updates):
    return Brief(**{**b.model_dump(), **updates})


def change(b, add=(), drop=()):
    if set(add) & set(drop):
        raise ValueError("Choose different creators.")
    return edit(
        b,
        include=sorted((set(b.include) | set(add)) - set(drop)),
        exclude=sorted((set(b.exclude) | set(drop)) - set(add)),
    )


def replan(p, b, m, *, swap_from=None):
    if p.model != m.get("id", "local"):
        raise ValueError("Recalculate first to use the current model.")
    return assemble(
        p.pool, pd.Timestamp(p.date), b, m, p.assumptions, p.usage, swap_from=swap_from
    )


def delta(p, q):
    ids = set(p.chosen.posts) | set(q.chosen.posts)
    moves = [
        f"{i} {p.chosen.posts.get(i, 0)} to {q.chosen.posts.get(i, 0)}"
        for i in sorted(ids)
        if p.chosen.posts.get(i) != q.chosen.posts.get(i)
    ]
    return (
        f"Mean {q.stats.mean - p.stats.mean:+,.0f} views, P10 {q.stats.p10 - p.stats.p10:+,.0f}, cost INR {q.chosen.spend - p.chosen.spend:+,}. Post changes / "
        + (", ".join(moves) or "none")
    )


def command(p, text, m, llm=None):
    text = text.strip()
    s = text.casefold().rstrip(".! ")
    if not s:
        raise ValueError("Enter a request first.")
    b = p.brief
    if s in ("undo", "undo my previous change", "undo last change", "go back"):
        return "undo"
    if re.search(
        r"\b(alternatives?|strategies|best value|better value|compare plans)\b", s
    ):
        return "compare"
    chosen = p.chosen.posts
    known = {c.creator.lower(): c.creator for c in p.pool}
    matches = re.findall(r"\b(?:c\d+|p[a-f0-9]{12})\b", s)
    if any(i not in known for i in matches):
        raise ValueError("Use an eligible creator ID from Decision evidence.")
    ids = [known[i] for i in matches]
    if re.search(r"\b(?:fails?|misses?|unavailable)\b", s):
        if not ids or not set(ids) <= set(chosen):
            raise ValueError("Name a selected creator for the failure simulation.")
        return ("failure", ids)
    if s.startswith(
        ("remove ", "exclude ", "drop ", "include ", "add ", "replace ", "swap ")
    ):
        if not ids or "?" in s:
            raise ValueError("Specify creator IDs for this edit.")
        if s.startswith(("replace ", "swap ")):
            if len(ids) != 2 or ids[0] not in chosen or ids[1] in chosen:
                raise ValueError("Replace a selected ID with an unselected ID.")
            return change(b, [ids[1]], [ids[0]])
        if s.startswith(("remove ", "exclude ", "drop ")):
            return change(b, drop=ids)
        return change(b, add=ids)
    if s in (
        "use more small creators",
        "use smaller creators",
        "prefer smaller creators",
        "use more small influencers",
    ):
        return edit(b, prefer_small=True)
    if s in (
        "make this campaign safer",
        "make it safer",
        "reduce risk",
        "safer",
        "play it safe",
    ):
        return edit(b, strategy="Conservative")
    for option in STRATEGIES:
        if s in [
            option.lower(),
            "use " + option.lower(),
            "switch to " + option.lower(),
        ]:
            return edit(b, strategy=option)
    pct = re.fullmatch(
        r"(cut|reduce|increase|raise) (?:the |my )?budget by (\d+(?:\.\d+)?)\s*%", s
    )
    if pct:
        factor = (
            1 + Decimal(pct[2]) * (1 if pct[1] in ("increase", "raise") else -1) / 100
        )
        if not 0 < factor * b.budget <= 100000000:
            raise ValueError("Use a whole rupee budget between 1 and 100000000.")
        return edit(b, budget=round(b.budget * factor))
    if len(ids) == 1 and ("why" in s or "instead" in s):
        c = ids[0]
        explanation = respond(p, text)
        alternative = change(b, drop=ids) if c in chosen else change(b, add=ids)
        try:
            q = replan(p, alternative, m)
        except ValueError as e:
            return explanation + " Alternative infeasible. " + str(e)
        return (
            explanation
            + (" Without " if c in chosen else " With ")
            + c
            + ". "
            + delta(p, q)
        )
    return respond(p, text, llm)


def damage(p, m, absent=(), topic=None, loss=0, dependence=None):
    a = (
        p.assumptions
        if dependence is None
        else p.assumptions.model_copy(update={"dependence": dependence})
    )
    bank = Bank(a, m["errors"], "confirmation")
    totals = np.zeros(a.n)
    for c in p.pool:
        if c.creator in absent:
            continue
        weight = 1 - loss if c.topic == topic else 1
        for j in range(p.chosen.posts.get(c.creator, 0)):
            totals += weight * bank.slot(c, j)
    return {
        "Mean views": round(totals.mean()),
        "P10": round(np.quantile(totals, 0.1)),
        "Target %": round(100 * (totals >= p.brief.target).mean(), 1),
    }


def outcome(x, p):
    day = pd.Timestamp(p.date)
    rival = optimize(
        [c for c in p.pool if c.creator not in p.brief.exclude],
        p.brief.budget,
        follow=True,
        brief=p.brief,
    )
    first = realized(x, day, p.chosen)
    second = realized(x, day, rival)
    return first, second, rival.spend


def coverage(x, day, b):
    groups = eligible(x, day, b)
    threshold, cap = (POPULAR_THRESHOLD, 1) if b.limit_popular else (1_000_000, 2)
    followers = [g.followers.iloc[-1] for c, g in groups.items() if c not in b.exclude]
    limited = sum(n >= threshold for n in followers)
    return len(followers), len(followers) - max(0, limited - cap)


def suggestion(x, day, b):
    blocked = {phrase.strip().casefold() for phrase in b.avoid}
    more = [t for t in related(b.topics) if t not in blocked]
    proposal = edit(b, topics=list(dict.fromkeys(b.topics + more)))
    if b.topics == proposal.topics:
        return None
    return proposal, coverage(x, day, proposal)[1]


def infer_brief(text, llm=None):
    from .briefing import extract

    return llm.parse(text) if llm else extract(text).brief()


def money_summary(text):
    from .discovery import audience_request

    audience, _ = audience_request(text)
    objective = (
        "Sales"
        if re.search(r"\b(?:sales|purchases|conversions)\b", text, re.IGNORECASE)
        else "Awareness"
    )
    return objective, audience
