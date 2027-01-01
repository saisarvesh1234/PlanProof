import pandas as pd
import pytest

from planproof.agents import eligible, trend_test, trends
from planproof.pipeline import SAMPLES
from planproof.topics import CATALOG, RULE_ID, affinity, labels

DAY = pd.Timestamp("2019-06-09")


def test_catalog_and_overlap():
    assert len(set(CATALOG)) == len(CATALOG) >= 50
    assert RULE_ID == "0c5dc08fa3428faab5e685af7677048fc803d3831779669a0909dfff9f820ea5"
    assert set(labels("Music + FORTNITE Fortnite #headphones", "music")) == {
        "music",
        "gaming",
        "fortnite",
        "headset",
    }
    assert not labels("endgame and gamesmanship", "other")


def test_active_history_and_fit():
    rows = []
    for creator in ["good", "too_new", "too_few", "blocked", "inactive", "one_match"]:
        ages = [90, 80, 70, 60, 50, 40, 30, 28, 14, 7]
        if creator == "too_new":
            ages[-1] = 6
        if creator == "too_few":
            ages = ages[1:]
        if creator == "inactive":
            ages[-3] = 29
        for i, age in enumerate(ages):
            text = "music"
            if i == 0 or (i == 9 and creator != "one_match"):
                text = "music headphones Fortnite gameplay"
            if i == 4 and creator == "blocked":
                text = "adult"
            rows.append((creator, DAY - pd.Timedelta(days=age), text, "music"))
        rows.append((creator, DAY, "gaming adult", "gaming"))
    x = pd.DataFrame(rows, columns=["creator", "date", "caption", "topic"])
    b = SAMPLES[1]
    groups = eligible(x, DAY, b)
    assert list(groups) == ["good"]
    assert affinity(groups["good"], b.topics) == ("gaming", 0.2)
    assert len(groups["good"]) == 10


def test_trend_windows_and_topic_deduplication():
    ages = [56] * 5 + [28] * 4 + [1] + [57, 0, -27, -28]
    x = pd.DataFrame(
        {
            "date": [DAY - pd.Timedelta(days=n) for n in ages],
            "caption": "Fortnite Fortnite",
            "topic": "other",
        }
    )
    t = trends(x, DAY)
    assert set(t.index) == {"gaming", "fortnite"}
    assert t.loc["gaming", "recent"] == 5
    assert t.loc["gaming", "previous"] == 1
    assert t.loc["gaming", "projected"] == pytest.approx(
        (0.55 * 5 + 0.25 * 5 + 0.4 + 5) / 10
    )
    assert trends(x.drop(index=0), DAY).empty
    changed = x.copy()
    changed.loc[changed.date >= DAY, "caption"] = "makeup"
    pd.testing.assert_frame_equal(t, trends(changed, DAY))


def test_truth_only_counts_next_28_days():
    posts = [
        (age, keyword)
        for keyword in ("tea", "gaming", "travel", "music", "comedy")
        for age in range(1, 11)
    ]
    posts.extend(
        [(0, "tea"), (-27, "tea"), (-1, "gaming"), (-28, "gaming"), (-29, "gaming")]
    )
    x = pd.DataFrame(
        {
            "date": [DAY - pd.Timedelta(days=n) for n, _ in posts],
            "topic": [t for _, t in posts],
        }
    )
    r = trend_test(x, DAY)
    assert r["eligible"] == 5 and r["fastest"] == ["tea"]
    assert r["random"] == 2 and r["hits"] == 1
    assert r["top10"] == sorted(r["top10"])
    assert r == trend_test(x.sample(frac=1, random_state=3), DAY)


def test_trend_allows_no_matching_topics():
    x = pd.DataFrame({"date": [DAY - pd.Timedelta(days=1)], "topic": ["other"]})
    r = trend_test(x, DAY)
    assert r["eligible"] == 0 and r["shortfall"] == 10


def test_equal_post_votes():
    from planproof.agents import mixed_growth

    # Fortnite appears twice but contributes one subject alongside gaming.
    posts = pd.DataFrame(
        {
            "topic": ["other", "tea", "other"],
            "caption": ["Fortnite Fortnite", "tea", "unknown"],
        }
    )
    assert mixed_growth(
        posts, {"gaming": 1.4, "fortnite": 1.2, "tea": 0.7}
    ) == pytest.approx(1.0)
    # An unqualified subject still receives its share, at neutral growth.
    assert mixed_growth(posts.iloc[:1], {"gaming": 1.4}) == pytest.approx(1.2)
    assert mixed_growth(posts, {}) == 1
    assert mixed_growth(posts.iloc[:0], {"tea": 0.8}) == 1


def test_mix_uses_only_last_twenty_and_preserves_primary_topic():
    from planproof.agents import mixed_growth

    posts = pd.DataFrame({"topic": ["gaming"] + ["tea"] * 15 + ["audio"] * 5})
    assert mixed_growth(
        posts, {"tea": 1.2, "audio": 0.8, "gaming": 5}
    ) == pytest.approx(1.1)
    assert affinity(posts, ["tea", "audio"]) == ("tea", 1.0)
