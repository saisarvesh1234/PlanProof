import io
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from pypdf import PdfReader

from planproof.agents import audit, candidates, eligible, trend_test, utility
from planproof.data import freeze, history, rate, read_csv
from planproof.evaluate import corrupt, paired, realized
from planproof.guard import guard
from planproof.intel import matrix
from planproof.llm import Local, models, respond
from planproof.optimizer import optimize, validate
from planproof.pipeline import SAMPLES, Assumptions, build, setup
from planproof.reports import inr, pdf, scenarios, table
from planproof.simulation import Bank, better
from planproof.store import Store


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    return setup(tmp_path_factory.mktemp("synthetic"))


@pytest.fixture(scope="session")
def plan(data):
    x, _, day, m = data
    return build(x, day, SAMPLES[0], m[10], Assumptions())


@pytest.mark.parametrize(
    "n,v",
    [
        (0, 5000),
        (9999, 5000),
        (10000, 12000),
        (49999, 12000),
        (50000, 40000),
        (249999, 40000),
        (250000, 120000),
        (999999, 120000),
        (1000000, 300000),
    ],
)
def test_rates(n, v):
    assert rate(n) == v


def test_cap():
    pool = [SimpleNamespace(creator=c, price=5000) for c in "abcd"]
    assert validate(dict.fromkeys("abcd", 1), pool, 20000).spend == 20000
    # Exact 35% of 200,000 is 70,000, impossible at the official rates. Use independent arithmetic fixture.
    pool[0].price = 70000
    validate(dict.fromkeys("abcd", 1), pool, 200000)
    with pytest.raises(ValueError):
        validate(dict.fromkeys("abcd", 1), pool, 199999)


def test_import(tmp_path):
    path = tmp_path / "test.csv"
    path.write_text(
        "creator,date,caption,views,followers,snapshot\nu,2020-01-01,gaming,,2,2020-05-01\nu,2020-01-02,tea,3,2,2020-05-01\nu,broken,tea,-1,2,2020-05-01"
    )
    x, _, q = read_csv(path)
    assert (
        len(x) == 1
        and q["excluded"] == 2
        and x.topic.iloc[0] == "tea"
        and x.creator.iloc[0] != "u"
    )


def test_history():
    x = pd.DataFrame({"date": pd.date_range("2020-01-01", periods=9)})
    assert (
        len(history(x, "2020-01-08")) == 1 and len(history(x, "2020-01-08", False)) == 7
    )


def test_split(data):
    x, start, end, m = data
    assert (
        (end - start).days == 56
        and x.date.max() < end
        and not set(x.creator) & set(m[10]["lock"]["unseen"])
    )
    assert len(m[10]["lock"]["unseen"]) == 32


def test_mutation(data):
    x, start, _, m = data
    groups = eligible(x, start, SAMPLES[0])
    expected = candidates(groups, x, start, SAMPLES[0], m[10])
    altered = x.copy()
    altered.loc[x.date >= start, ["views", "caption", "topic"]] = [10**9, "tea", "tea"]
    assert (
        candidates(
            eligible(altered, start, SAMPLES[0]), altered, start, SAMPLES[0], m[10]
        )
        == expected
    )
    assert all(
        q.forecast.low <= q.forecast.central <= q.forecast.high for q in expected
    )


def test_cold(data):
    x, _, end, _ = data
    g = history(x[x.creator == "C303"], end).copy()
    a = matrix(g, end, 3)
    g.loc[g.index[:-3], "views"] = 0
    assert np.array_equal(a[1], matrix(g, end, 3)[1])


def test_ablation(data):
    x, start, _, m = data
    groups = eligible(x, start, SAMPLES[0])
    pool = candidates(groups, x, start, SAMPLES[0], m[10], "baseline")
    assert all(
        q.audit.risk == 0 and q.trend == 1 and q.forecast.central == q.forecast.usual
        for q in pool
    )
    assert utility(100, 70, 0, 1, 1) > utility(100, 50, 0, 1, 1)


def test_trend():
    day = pd.Timestamp("2023-03-01")
    x = pd.DataFrame(
        {"date": [day - pd.Timedelta(days=8)] * 10 + [day], "topic": "gaming"}
    )
    assert trend_test(x, day)["hits"] == 1


def test_corrupt(data):
    x, _, _, _ = data
    groups = dict(list(x.groupby("creator"))[:50])
    changed, labels = corrupt(groups, 10, np.random.default_rng(10))
    assert len(labels) == 10 and sum(t == "switch" for t in labels.values()) == 4
    assert any(
        "long gap" in audit(changed[k]).flags for k, v in labels.items() if v == "gap"
    )


def test_bootstrap():
    assert (
        paired({"a": 1, "b": 2})["verdict"] == "win"
        and paired({"a": 0})["verdict"] == "inconclusive"
    )


def test_constraints(plan):
    with pytest.raises(ValueError, match="Need at least"):
        optimize(plan.pool, 5000)
    for follow in [False, True]:
        a = optimize(plan.pool, 600000, follow=follow)
        assert a.spend <= 600000 and len(a.posts) >= 4
        assert all(q.price * a.posts.get(q.creator, 0) <= 210000 for q in plan.pool)


def test_sim(plan):
    a = Assumptions()
    errors = np.arange(-10, 10)
    b = Bank(a, errors, "test")
    other = Bank(a, errors, "test")
    assert b.simulate(plan.pool, plan.chosen, 10) == other.simulate(
        plan.pool[::-1], plan.chosen, 10
    )
    assert not better(plan.before, plan.before)
    assert (
        Bank(Assumptions(miss=1), errors, "test")
        .simulate(plan.pool, plan.chosen, 10)
        .mean
        == 0
    )
    assert plan.chosen.spend > 0


def test_shared(plan):
    a = Assumptions(shock=1, miss=0)
    bank = Bank(a, np.arange(-10, 10), "test")
    c = plan.pool[0]
    same = c.model_copy(update={"creator": "another"})
    diff = c.model_copy(update={"creator": "different", "topic": "unrelated"})
    r = np.corrcoef([bank.slot(p, 0) for p in (c, same, diff)])
    assert r[0, 1] > r[0, 2] + 0.2


def test_missing():
    day = pd.Timestamp("2020-01-01")
    x = pd.DataFrame(
        {
            "creator": ["a", "a"],
            "post": ["a", "b"],
            "date": [day, day + pd.Timedelta(days=28)],
            "views": [3, 10],
        }
    )
    assert realized(x, day, SimpleNamespace(posts={"a": 3, "b": 1})) == {"a": 3, "b": 0}


def test_version(plan, tmp_path):
    path = tmp_path / "db"
    db = Store(path)
    old = db.save("name'", plan)
    new = db.save("name'", plan)
    with pytest.raises(ValueError):
        db.approve(old)
    db.approve(new)
    assert Store(path).get(new).approved and not db.get(old).approved


def test_exports(plan):
    assert inr(1000000) == "₹10,00,000"
    assert (
        table(plan).spend_INR.sum() == plan.chosen.spend
        and len(scenarios(plan)) >= 1000
    )
    assert "₹" in PdfReader(io.BytesIO(pdf(plan))).pages[0].extract_text()


def test_guard(tmp_path):
    with pytest.raises(ValueError):
        guard(tmp_path, "", False)
    freeze(tmp_path / "lock", {"v": 1})
    with pytest.raises(ValueError):
        freeze(tmp_path / "lock", {"v": 2})


def test_llm(plan, monkeypatch):
    monkeypatch.setattr(
        "planproof.llm.request",
        lambda *a: {"choices": [{"message": {"content": "{}"}}]},
    )
    assert not models()
    with pytest.raises(ValueError):
        Local("bad").parse("test")
    with pytest.raises(ValueError):
        respond(plan, "budget -1")
    assert respond(plan, "cut the budget to ₹6,00,000").budget == 600000
    assert "C152" in respond(plan, "Why C152?")


@pytest.mark.parametrize(
    "amount,expected",
    [
        ("0.29 lakh", 29000),
        ("5L", 500000),
        ("1 crore", 10000000),
        ("1.5 million", 1500000),
        ("6,00,000", 600000),
        ("600k", 600000),
    ],
)
def test_amounts(plan, amount, expected):
    assert respond(plan, f"Set budget to {amount}").budget == expected


@pytest.mark.parametrize(
    "amount",
    ["6,0,0", "2.1.5 lakh", "6.5 rupees", "20%", "1e6", "500k views", "USD 50000"],
)
def test_invalid_amount(plan, amount):
    with pytest.raises(ValueError):
        respond(plan, f"Set budget to {amount}")


def test_sentence_exclusions(monkeypatch):
    local = Local("stub")
    monkeypatch.setattr(
        local,
        "ask",
        lambda *args: {
            "goal": "Launch tea",
            "topics": ["coffee", "tea", "yoga"],
            "avoid": [],
            "budget": 1000000,
        },
    )
    sentence = "Launch tea without coffee for 5L"
    brief = local.parse(sentence)
    assert brief.budget == 500000 and brief.goal == sentence
    assert brief.avoid == ["coffee"] and brief.topics == ["tea"]
    assert local.parse("Launch tea for six lakh").budget == 600000
    with pytest.raises(ValueError):
        local.parse("Launch tea for -5 lakh")
    with pytest.raises(ValueError):
        type(brief)(goal="   ", topics=["tea"])


def test_follower_reserves_minimum():
    pool = [
        SimpleNamespace(creator=str(i), price=price, followers=500000 - i)
        for i, price in enumerate([120000, 120000, 120000, 40000, 40000])
    ]
    baseline = optimize(pool, 360000, follow=True)
    assert set(baseline.posts) == {"0", "1", "3", "4"}
    assert baseline.spend <= 360000


def test_model_discovery(monkeypatch):
    monkeypatch.setattr(
        "planproof.llm.request",
        lambda *a: {"data": [None, {}, {"id": "qwen"}, {"id": "qwen"}, {"id": 9}]},
    )
    assert models() == ["qwen"]
    monkeypatch.setattr("planproof.llm.request", lambda *a: [])
    with pytest.raises(TypeError):
        Local("bad").parse("Launch tea")


def test_mixed_dates_and_id_whitespace(tmp_path):
    path = tmp_path / "posts.csv"
    path.write_text(
        "creator,post,date,caption,views,followers,snapshot\n"
        "u,p,2020-01-01,tea,2,500,2021-02-01\n"
        " u ,p ,2020-01-01,tea,2,500,2021-02-01\n"
        "w,t,2020-01-01T15:45:00Z,tea,2,500,2021-02-01\n"
    )
    x, _, quality = read_csv(path)
    assert quality["duplicate"] == 2 and quality["date"] == 0
    assert len(x) == 1 and x.date.iloc[0] == pd.Timestamp("2020-01-01")
    with pytest.raises(ValueError, match="Multiple input"):
        read_csv(path, {"post": "creator"})


def test_budget_edit_during_model_outage(plan):
    local = Local("offline")
    local.offline = True
    assert respond(plan, "Set budget to 5L", local).budget == 500000
    assert "C152" in respond(plan, "Why C152?", local)
    assert "Worst tenth" in respond(plan, "What is the biggest risk?", local)


def test_sentence_budget_units(monkeypatch):
    local = Local("stub")
    monkeypatch.setattr(
        local,
        "ask",
        lambda *args: {
            "goal": "Launch tea",
            "topics": ["tea"],
            "avoid": [],
            "budget": 1000000,
        },
    )
    assert local.parse("Launch tea for 500000").budget == 500000
    with pytest.raises(ValueError):
        local.parse("Launch tea for 500k views")
    with pytest.raises(ValueError):
        local.parse("Launch tea for $70000")


def test_change_and_stress(data, plan):
    from planproof.decisions import command, damage, replan

    m = data[3][10]
    old = next(iter(plan.chosen.posts))
    new = min(
        (c for c in plan.pool if c.creator not in plan.chosen.posts),
        key=lambda c: c.price,
    ).creator
    b = command(plan, f"Replace {old} with {new}", m)
    q = replan(plan, b, m)
    for a in (q.original, q.alternative):
        assert old not in a.posts and new in a.posts
        assert validate(a.posts, q.pool, b.budget) == a
    assert command(q, "use more small creators", m).prefer_small
    assert command(q, "make it safer", m).strategy == "Conservative"
    assert command(q, "cut budget by 12.5%", m).budget == 875000
    assert command(q, "compare plans", m) == "compare"
    assert command(q, f"What if {new} fails?", m) == ("failure", [new])
    with pytest.raises(ValueError):
        command(q, "reduce budget by 100%", m)
    assert damage(q, m)["P10"] == round(q.stats.p10)
    assert damage(q, m, absent=q.chosen.posts)["Mean views"] == 0
    assert damage(q, m, topic=next(iter(q.stats.exposure)), loss=1)[
        "Mean views"
    ] <= round(q.stats.mean)


def test_sentence_and_topics():
    from planproof.decisions import infer_brief, money_summary
    from planproof.discovery import related, tags

    sentence = (
        "Launch SPF 50 and skincare for students with 4 lakh. Avoid medical claims."
    )
    b = infer_brief(sentence)
    assert b.budget == 400000 and set(b.topics) == {"sunscreen", "skincare"}
    assert b.avoid == ["medical claims"]
    assert money_summary(sentence) == ("Awareness", "students")
    assert tags("SPF50 sunblock and skin care") == ["sunscreen", "skincare"]
    assert "makeup" in related(b.topics)
    assert "gaming" not in related(b.topics)


def test_local_signal():
    from planproof.agents import local_spike

    g = pd.DataFrame(
        {"date": pd.date_range("2020-01-01", periods=12), "views": [10] * 12}
    )
    assert local_spike(g) == 0
    g.loc[10:, "views"] = 1000
    assert local_spike(g) > 4


def test_spike_review_order():
    from planproof.agents import review_order, window_lift

    g = pd.DataFrame(
        {"date": pd.date_range("2020-01-01", periods=48), "views": [100] * 48}
    )
    assert window_lift(g) == 0
    g.loc[12:25, "views"] = 500
    assert window_lift(g) > 0
    people = {
        i: SimpleNamespace(surge=i if i > 7 else 0, risk=1 - i / 10) for i in range(10)
    }
    assert review_order(people, spikes=True) == [9, 8, *range(8)]
    assert review_order(people) == list(range(10))


def test_feature_cutoff(data):
    from planproof.benchmark import features

    x, start, _, _ = data
    g = max((g for _, g in x.groupby("creator")), key=len)
    before = features(g, [start])
    altered = g.copy()
    altered.loc[
        altered.date > start - pd.Timedelta(days=7), ["views", "topic", "caption"]
    ] = [10**8, "gaming", "Changed"]
    after = features(altered, [start])
    for a, b in zip(before, after, strict=True):
        np.testing.assert_allclose(a, b)
    assert before[1].shape == (1, 36)


def test_popular_limit_across_planning_and_repairs(plan):
    from planproof.decisions import edit
    from planproof.simulation import assemble

    pool = [
        plan.pool[0].model_copy(
            update={
                "creator": str(i),
                "followers": n,
                "price": rate(n),
                "score": 100 * (i + 1),
            }
        )
        for i, n in enumerate([1000, 2000, 49999, 50000, 60000, 80000])
    ]
    b = edit(plan.brief, limit_popular=True, budget=700000)

    def popular(allocation):
        return set(allocation.posts) & {"3", "4", "5"}

    for follow in (True, False):
        allocation = optimize(pool, b.budget, follow=follow, brief=b)
        assert len(popular(allocation)) == 1
        assert len(popular(optimize(pool, b.budget, follow=follow))) == 3
    # Repeat posts count once, but another distinct popular creator is invalid.
    validate({"0": 1, "1": 1, "2": 1, "3": 3}, pool, b.budget, brief=b)
    with pytest.raises(ValueError, match="At most one"):
        validate({"0": 1, "1": 1, "2": 1, "3": 1, "4": 1}, pool, b.budget, brief=b)
    with pytest.raises(ValueError, match="At most one"):
        optimize(pool[1:], b.budget, brief=b)
    with pytest.raises(ValueError, match="At most one"):
        optimize(pool, b.budget, brief=edit(b, include=["4", "5"]))
    small = pool[:3] + [
        pool[3].model_copy(update={"followers": 49999, "price": rate(49999)})
    ]
    assert len(optimize(small, b.budget, brief=b).posts) == 4
    result = assemble(
        pool,
        pd.Timestamp(plan.date),
        b,
        {"lock": {"mode": "demo"}, "errors": np.zeros(1000)},
        Assumptions(),
        [],
    )
    assert len(popular(result.original)) == len(popular(result.alternative)) == 1
    assert "1 booked" in result.popular_summary
