"""Assistant acceptance checks on synthetic records only."""

import pytest

from planproof.advisor import (
    compare_text,
    conflicts,
    converse,
    executive,
    leader,
    no_decision,
    opportunities,
    parts,
    read_goal,
    resolution,
    summary,
)
from planproof.decisions import edit, replan
from planproof.pipeline import SAMPLES, Assumptions, build, setup
from planproof.store import Store


@pytest.fixture(scope="module")
def case(tmp_path_factory):
    x, _, day, models = setup(tmp_path_factory.mktemp("assistant"))
    m = models[10]
    return build(x, day, SAMPLES[0], m, Assumptions()), m


@pytest.mark.parametrize(
    "sentence,budget,target",
    [
        ("Sunscreen with 6 lakh for 1 million views", 600000, 1000000),
        ("Sunscreen for 500k views. Spend INR 2,50,000", 250000, 500000),
        (
            "Launch sunscreen for students with \u20b910 lakh. Target 1.5M views.",
            1000000,
            1500000,
        ),
        ("Sunscreen SPF 50 for 10 lakh views, budget 8 lakh", 800000, 1000000),
    ],
)
def test_goal(sentence, budget, target):
    b = read_goal(sentence, 100, {})
    assert b.budget == budget and b.target == target and b.goal == sentence
    assert "sunscreen" in b.topics


def test_clarify_and_remember_brand(tmp_path):
    db = Store(tmp_path / "brand.sqlite")
    assert not db.preferences()
    db.save_preferences("Orbit", "Growth", True, ["medical claims"])
    prefs = Store(tmp_path / "brand.sqlite").preferences()
    assert not Store(tmp_path / "other.sqlite").preferences()
    with pytest.raises(ValueError, match="maximum spend"):
        read_goal("Launch sunscreen for 1 million views", 33, prefs)
    with pytest.raises(ValueError, match="single view"):
        parts("100k views or 250k views")
    b = read_goal("Launch sunscreen. Avoid gambling.", 111, prefs, budget=800000)
    assert (
        b.strategy == "Growth"
        and b.prefer_small
        and b.avoid == ["medical claims", "gambling"]
    )
    assert (
        read_goal("Balanced sunscreen campaign with 6 lakh", 111, prefs).strategy
        == "Balanced"
    )


def test_memory_and_preview(case):
    p, m = case
    top = leader(p)
    first = converse(p, "Who is our most important creator?", m)
    assert first.creator == top
    with pytest.raises(ValueError, match="Which creator"):
        converse(p, "What if they fail?", m)
    second = converse(p, "What if they fail?", m, focus=first.creator)
    assert second.preview and top not in second.preview.chosen.posts
    assert second.creator == top and top in p.chosen.posts
    third = converse(p, "Replace them with someone safer", m, focus=second.creator)
    assert third.preview.brief.strategy == "Conservative" and third.update is None
    assert top in third.preview.brief.exclude
    assert "alternative" in third.text.lower()


def test_compound_and_conditional(case):
    p, m = case
    changed = converse(p, "Reduce my budget by 20% and make it safer", m).update
    assert changed.budget == 800000 and changed.strategy == "Conservative"
    assert changed.avoid == p.brief.avoid
    assert converse(p, "Cut the budget by 2 lakh", m).update.budget == 800000
    q = converse(p, "What if I cut the budget to 6 lakh?", m)
    assert q.preview.brief.budget == 600000 and not q.update
    assert converse(p, "Set target to 800k views", m).update.target == 800000
    assert converse(
        p, "Keep the same budget and use more small creators", m
    ).update.prefer_small
    assert "cannot" in converse(p, "Can you guarantee sales?", m).text


@pytest.mark.parametrize(
    "text",
    [
        "Cut budget by 120%",
        "Set budget to 6 or 8 lakh",
        "Why C99999?",
        "Set budget to -600000",
        "Do not cut my budget to 4 lakh",
    ],
)
def test_ambiguous_edits_rejected(case, text):
    with pytest.raises(ValueError):
        converse(case[0], text, case[1])


def test_verified_opportunities(case):
    p, m = case
    loss, options, attempted, reason = opportunities(p, m)
    assert not reason and loss["Mean views"] < p.stats.mean
    assert 600000 in attempted
    saving = next(q for title, q in options.items() if title.startswith("Save "))
    assert saving.chosen.spend < p.chosen.spend and saving.stats.success >= 0.95
    assert saving.brief.avoid == p.brief.avoid
    assert leader(p) in summary(p)
    assert f"{loss['Mean views']:,}" in executive(p, loss, options)

    class FakeModel:
        def ask(self, *args):
            return {"first": "invented 999999999"}

    with pytest.raises(ValueError):
        executive(p, loss, options, FakeModel())
    mandatory = replan(p, edit(p.brief, include=[leader(p)]), m)
    _, choices, _, note = opportunities(mandatory, m)
    assert "required" in note
    assert all(leader(p) in option.chosen.posts for option in choices.values())


def test_real_decision_comparisons(case):
    p, m = case
    c = conflicts(p)[0]
    assert c.audit.risk > 0.35 and c.creator in resolution(p, c)
    assert no_decision(p, c, m).brief == p.brief
    alternative = next(c.creator for c in p.pool if c.creator not in p.chosen.posts)
    answer = converse(p, "Why not " + alternative + "?", m)
    assert answer.creator == alternative and "With " + alternative in answer.text
    assert "P10" in compare_text(p, p)


def test_scope_and_context(case):
    p, m = case
    q = replan(p, edit(p.brief, budget=600000), m)
    result = converse(
        q, "Keep the previous budget, but use more small creators", m, previous=p
    )
    assert result.update.budget == p.brief.budget and result.update.prefer_small
    reply = converse(p, "Add makeup", m)
    assert reply.action == "rebuild" and "makeup" in reply.update.topics
    assert "makeup" not in p.brief.topics
    reply = converse(p, "Avoid gambling", m)
    assert reply.action == "rebuild" and reply.update.avoid == [
        "medical claims",
        "gambling",
    ]
    with pytest.raises(ValueError):
        converse(p, "Add makeup and cut budget by 20%", m)
    assert converse(p, "Switch to Growth", m).update.strategy == "Growth"


def test_hypothetical_booking(case):
    p, m = case
    top = leader(p)
    result = converse(p, f"Why {top}?", m)
    assert result.preview and top not in result.preview.chosen.posts
    assert top in p.chosen.posts and not result.update


def test_budget_neutral_replacement(case):
    p, m = case
    original = p.model_dump()
    costs = {c.creator: c.price * p.chosen.posts.get(c.creator, 0) for c in p.pool}
    other = min(costs, key=costs.get)
    result = converse(
        p,
        "I don't like the most expensive creator. Replace them without increasing my budget.",
        m,
        focus=other,
    )
    q = result.preview
    assert q and result.update is None and p.model_dump() == original
    out = result.creator
    assert costs[out] == max(costs.values())
    assert q.brief == edit(p.brief, exclude=[out])
    assert q.chosen.spend <= p.chosen.spend <= q.brief.budget
    assert q.stats.expected.keys() == q.chosen.posts.keys()
    assert q.assumptions == p.assumptions
    for booking in (q.original, q.alternative):
        assert booking.spend <= p.chosen.spend
        assert p.chosen.posts.keys() - booking.posts.keys() == {out}
        assert len(booking.posts.keys() - p.chosen.posts.keys()) == 1
        assert all(booking.posts[k] == n for k, n in p.chosen.posts.items() if k != out)
    (incoming,) = q.chosen.posts.keys() - p.chosen.posts.keys()
    assert incoming in result.text and out in result.text
    assert "budget" in result.text.lower()
    who = converse(p, "Who is the most expensive creator?", m)
    assert who.creator == out and who.preview is None
    again = converse(p, "Swap them for the same budget", m, focus=who.creator)
    assert again.preview.chosen == q.chosen


def test_replacement_guards(case):
    p, m = case
    for request in (
        "Do not replace the most expensive creator",
        "Replace the most expensive creator and increase the budget to 12 lakh",
        "Replace the most expensive creator without increasing my budget by 20%",
    ):
        with pytest.raises(ValueError):
            converse(p, request, m)
    pinned = p.model_copy(update={"brief": edit(p.brief, include=list(p.chosen.posts))})
    with pytest.raises(ValueError, match="required"):
        converse(pinned, "Replace the most expensive creator", m)
    full = p.model_copy(
        update={"pool": [c for c in p.pool if c.creator in p.chosen.posts]}
    )
    with pytest.raises(ValueError, match="replacement"):
        converse(full, "Swap out the most expensive creator", m)


def test_swap_counts_all_posts_and_protects_unused_budget(case):
    from planproof.optimizer import validate

    p, m = case
    base = next(c for c in p.pool if c.decision.action != "limit")
    pool = [
        base.model_copy(update={"creator": f"C{i}", "price": price})
        for i, price in enumerate([5000, 12000, 5000, 5000, 40000])
    ]
    booked = validate({"C0": 3, "C1": 1, "C2": 1, "C3": 1}, pool, p.brief.budget)
    plan = p.model_copy(
        update={
            "pool": pool,
            "original": booked,
            "accepted": False,
            "before": p.before.model_copy(
                update={"expected": dict.fromkeys(booked.posts, 1)}
            ),
        }
    )
    assert converse(plan, "Who is the most expensive creator?", m).creator == "C0"
    # C4 is affordable under the campaign budget but would raise current spend.
    with pytest.raises(ValueError, match="current spend"):
        converse(plan, "Replace the most expensive creator", m)


@pytest.mark.parametrize("focus", ["price", "unknown", None])
def test_price_question_uses_checked_amounts(case, focus):
    from planproof.advisor import explain
    from planproof.reports import inr

    class LocalFocus:
        model = "Qwen2.5-0.5B-Instruct"

        def ask(self, instruction, question, schema):
            assert "price" in schema["focus"]["enum"]
            if focus is None:
                raise OSError("offline")
            return {"focus": focus, "price": 99999999}

    p, m = case
    cap = p.brief.budget * 35 // 100
    c = next(c for c in p.pool if c.creator not in p.chosen.posts)
    c = c.model_copy(update={"price": cap + 55000})
    reply = explain(
        p, c, m, "Why not this creator? Is the price too high?", LocalFocus()
    )
    assert inr(cap) in reply.text and inr(55000) in reply.text
    assert inr(c.price) in reply.text and "99999999" not in reply.text
    assert ("Qwen 0.5B identified price" in reply.text) == (focus == "price")


@pytest.mark.parametrize(
    "product,topic",
    [
        ("smartwatch", "gadgets"),
        ("air fryer", "cooking"),
        ("UPI payment app", "finance"),
        ("online language course", "education"),
        ("electric scooter", "gadgets"),
        ("perfume", "beauty"),
    ],
)
def test_product_brief(product, topic):
    b = read_goal(
        f"Launch a {product} for college students aged 18-25 with ₹6.5 lakh. Target 1 million views. Prefer trustworthy creators.",
        100,
        {},
    )
    assert topic in b.topics
    if topic != "education":
        assert "education" not in b.topics
    assert b.budget == 650000 and b.target == 1000000 and b.strategy == "Conservative"


def test_followups_keep_verified_context(case):
    p, m = case

    def ask(text, **kwargs):
        return converse(p, text, m, **kwargs)

    answer = ask("How much budget is left?")
    assert "Remaining" in answer.text and answer.update is None
    risk = ask("Who has the highest audit risk?")
    assert risk.creator in p.chosen.posts and "fraud probability" in risk.text
    assert ask("How much do they charge?", focus=risk.creator).creator == risk.creator
    hypothetical = ask("How about ₹6.5 lakh?")
    assert hypothetical.preview.brief.budget == 650000 and hypothetical.update is None
    assert "previous" in ask("What changed?", previous=hypothetical.preview).text
    assert "first version" in ask("What changed?").text
    assert ask("Can we still hit the goal?").text == summary(p)
    assert ask("Cut it by 10%").update.budget == round(p.brief.budget * 0.9)
    assert ask("Switch to smartwatches").update.topics == ["gadgets"]
