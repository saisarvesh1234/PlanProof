"""End-to-end brief fields and rejection of ambiguous numeric inputs."""

import pytest

from planproof.advisor import read_goal
from planproof.briefing import extract
from planproof.decisions import edit
from planproof.llm import Local
from planproof.types import Assumptions, Brief

EXAMPLE = (
    "Promote a budget gaming headset without violent or adult content. "
    "There will be a topic shock of 0.5.with a budget of 700000."
    "expecting a taget veiw of 1000000."
    "there shouldn't be any other promotions in the same video.it can come under esports too"
)


@pytest.mark.parametrize("use_model", [True, False])
def test_full_brief_with_noise(use_model, monkeypatch):
    local = Local("stub")
    monkeypatch.setattr(
        local, "ask", lambda *args: {"topics": ["coffee"], "avoid": ["skincare"]}
    )
    b = read_goal(EXAMPLE, 123, {}, local if use_model else None, 111111)
    assert b.budget == 700000 and b.target == 1000000
    assert b.goal == EXAMPLE and b.exclusive_video
    assert b.avoid == ["violent", "adult"]
    assert set(b.topics) == {"gaming", "headset", "esports"}
    assumptions = extract(EXAMPLE).assumptions(Assumptions(miss=0.15, dependence=0.72))
    assert (
        assumptions.shock == 0.5
        and assumptions.miss == 0.15
        and assumptions.dependence == 0.72
    )
    assert Brief.model_validate_json(
        edit(b, budget=600000).model_dump_json()
    ).exclusive_video


@pytest.mark.parametrize(
    "sentence",
    [
        "Gaming. Target views: 10,00,000. Topic shock 50%. Budget INR 7,00,000.",
        "Gaming headset. 1m views with \u20b97 lakh, topic shock = .5",
        "Gaming. Spend 700k. Topic-shock strength 0.5. 10 lakh views",
        "Gaming. Budget of 700000.Target veiw of 1000000.Topic shock of 0.50.",
        "Gaming. TOPIC SHOCK 0.5, view goal 1 million and a budget of 700000.",
    ],
)
def test_field_order_units_and_punctuation(sentence):
    fields = extract(sentence)
    assert (fields.budget, fields.target, fields.stress) == (
        700000,
        1000000,
        {"shock": 0.5},
    )


@pytest.mark.parametrize(
    "condition",
    [
        "There shouldn't be any other promotions in the same video",
        "No other sponsors in this video",
        "There must not be competing promotions in the same video",
        "Do not include any other brand deals",
        "Without other promotions in the video",
    ],
)
def test_booking_terms_are_not_history_filters(condition):
    b = read_goal("Gaming for 7 lakh. " + condition, 250000, {})
    assert b.exclusive_video and b.avoid == []


def test_defaults_zero_and_percentages():
    fields = extract("Gaming, topic shock 0, miss rate 7%, repeat dependence 0.25.")
    assert fields.assumptions(Assumptions()) == Assumptions(
        shock=0, miss=0.07, dependence=0.25
    )
    assert fields.budget is None
    assert read_goal("Gaming for 800k views", 1, {}, budget=300000).target == 800000
    assert not read_goal("Promote gaming for 700000", 55, {}).exclusive_video


@pytest.mark.parametrize(
    "bad",
    [
        "topic shock 1.2",
        "topic shock -0.1",
        "topic shock 0.5.7",
        "miss probability 101%",
        "topic shock 0.3 and topic shock 0.5",
        "10 lakh views or 2 million views",
        "target view of -9000",
        "target 1.5 views",
        "budget 6 lakh or 7 lakh",
        "budget 20%",
        "budget -50000",
    ],
)
def test_rejects_ambiguous_or_invalid_numbers(bad):
    with pytest.raises(ValueError):
        read_goal("Gaming headset. " + bad, 200000, {}, budget=500000)


def test_shared_exclusion_and_optional_topic():
    b = read_goal(
        "Headset for 7 lakh. No violent or adult content, also include e-sports. 1m target views.",
        99,
        {},
    )
    assert b.target == 1000000
    assert b.avoid == ["violent", "adult"]
    assert set(b.topics) == {"headset", "esports"}
    assert not b.exclusive_video


WRITTEN = "I have seven lakhs to promote an affordable gaming headset. I want around ten million views. Avoid creators who promote betting. Prefer small esports creators, but allow one popular creator if necessary. Make sure our product is the only promotion in the video."


def test_complete_written_brief_shared_by_both_paths(monkeypatch):
    fields = extract(WRITTEN)
    assert not fields.review and fields.limit_popular
    local = Local("stub")
    monkeypatch.setattr(
        local, "ask", lambda *_: pytest.fail("Known topics need no inference")
    )
    b = read_goal(fields, 11, {}, local, budget=1000000)
    assert b == read_goal(WRITTEN, 99, {})
    assert b.limit_popular
    assert b.goal == WRITTEN and b.prefer_small and b.exclusive_video
    assert b.avoid == ["betting"]
    assert b.topics == ["gaming", "headset", "esports"]
    assert (b.budget, b.target) == (700000, 10000000)


@pytest.mark.parametrize(
    "amount,expected",
    [
        ("seven lakhs", 700000),
        ("seven lakh fifty thousand", 750000),
        ("one crore twenty-five lakh", 12500000),
        ("seven and a half lakhs", 750000),
        ("seven hundred thousand", 700000),
        ("six point five lakh", 650000),
        ("half a million", 500000),
        ("a lakh", 100000),
        ("six lacs", 600000),
        ("seven lakh rupees", 700000),
    ],
)
@pytest.mark.parametrize(
    "views,expected_views",
    [
        ("ten million views", 10000000),
        ("one and a half million views", 1500000),
        ("two point five million views", 2500000),
        ("target views of one crore", 10000000),
        ("1,00,00,000 views", 10000000),
    ],
)
def test_units_independent_of_order(amount, expected, views, expected_views):
    for detail in (f"Budget {amount}. {views}", f"{views}. Spend {amount}"):
        b = read_goal(f"Promote gaming. {detail}.", 123, {}, budget=456)
        assert (b.budget, b.target) == (expected, expected_views)


@pytest.mark.parametrize(
    "bad",
    [
        "six or seven lakh",
        "not ten lakh",
        "budget seven lakh or eight lakh",
        "seven to eight lakh views",
        "two million views or one million views",
        "prefer growth and conservative",
        "avoid small esports creators",
        "exclude gaming with five lakh",
        "budget minus seven lakh",
    ],
)
def test_clarify_instead_of_assuming_defaults(bad):
    with pytest.raises(ValueError):
        read_goal("Gaming. " + bad, 100, {}, budget=1000000)


def test_word_stress_and_unsupported_counts_do_not_become_money():
    fields = extract(
        "Gaming. 4 creators over 2 weeks. Topic shock zero point five. Miss rate seven percent. Repeat dependence thirty-five percent."
    )
    assert fields.stress == {"shock": 0.5, "miss": 0.07, "dependence": 0.35}
    assert fields.budget is None and fields.review == ("4 creators", "2 weeks")
    with pytest.raises(ValueError, match="maximum spend"):
        read_goal(fields, 1, {})


def test_model_only_suggests_unknown_topics(monkeypatch):
    local = Local("stub")

    def answer(task, text, schema):
        assert set(schema) == {"topics"}
        assert "betting" not in text and "views" not in text and "700000" not in text
        return {
            "topics": ["audio", "audio", "gaming"],
            "budget": 123,
            "avoid": ["headset"],
        }

    monkeypatch.setattr(local, "ask", answer)
    text = "Wireless listening gear with seven lakh for one million views. Avoid influencers who promote betting."
    b = read_goal(text, 1, {"avoid": ["gaming"]}, local)
    assert b.topics == ["audio"] and b.avoid == ["gaming", "betting"]
    assert b.budget == 700000 and b.target == 1000000
    with pytest.raises(ValueError, match="Which topic"):
        read_goal(text, 1, {})


def test_unrelated_words_and_qualifiers():
    b = read_goal(
        "Launch Xbox One for seven lakh and ten million views. Avoid creators promoting gambling or adult content, but include gaming.",
        123,
        {},
    )
    assert b.budget == 700000 and b.target == 10000000
    assert set(b.topics) == {"gaming", "consoles"} and b.avoid == ["gambling", "adult"]


def test_limit_and_nested_amounts():
    text = (
        "Spend no more than seven lakh and fifty thousand rupees on gaming. "
        "Target one million two hundred thousand views. Topic shock point five."
    )
    fields = extract(text)
    assert fields.budget == 750000 and fields.target == 1200000
    assert fields.stress == {"shock": 0.5}
    assert not fields.avoid


def test_profiles_without_amounts_and_missing_topics():
    fields = extract("Wireless listening gear. Prefer smaller creators. Avoid betting.")
    settings = fields.settings({"avoid": ["adult"], "strategy": "Conservative"})
    assert settings == {
        "avoid": ["adult", "betting"],
        "prefer_small": True,
        "topics": [],
        "strategy": "Conservative",
    }
    assert fields.budget is fields.target is None


@pytest.mark.parametrize(
    "phrase",
    [
        "allow one popular creator if necessary",
        "allow up to 1 popular influencer",
        "at most one popular creator",
        "no more than 1 popular creator",
    ],
)
def test_optional_popular_creator(phrase):
    fields = extract("Gaming for 7 lakh. " + phrase + ". 2 weeks.")
    assert fields.review == ("2 weeks",)
    b = fields.brief()
    assert b.limit_popular and b.budget == 700000 and not b.avoid
    assert edit(b, budget=600000).limit_popular
    assert Brief.model_validate_json(b.model_dump_json()).limit_popular


def test_popular_cap_is_not_an_exact_count():
    fields = extract("Gaming for 7 lakh. Require exactly one popular creator.")
    assert fields.review == ("one popular creator",) and not fields.limit_popular
    with pytest.raises(ValueError):
        extract("Gaming for 7 lakh. Don't allow one popular creator.")
