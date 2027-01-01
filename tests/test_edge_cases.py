"""Failures found by exercising complete briefs and individual revisions."""

from types import SimpleNamespace

import pandas as pd
import pytest

from planproof.advisor import converse
from planproof.agents import eligible
from planproof.briefing import extract
from planproof.data import rate, read_csv
from planproof.optimizer import optimize, validate
from planproof.store import Store
from planproof.types import Brief


@pytest.fixture
def campaign():
    return SimpleNamespace(
        pool=[],
        chosen=SimpleNamespace(posts={}),
        brief=Brief(goal="Gaming headset", topics=["gaming"], budget=700000),
    )


@pytest.mark.parametrize(
    "request_text",
    [
        "Use 4 small creators",
        "Use 2 micro influencers",
        "Use four small creators",
        "Set budget to minus six lakh",
        "Set budget to 1 billion",
        "Set budget to 7 lak",
        "Set budget to negative 600000",
        "Set budget to 3 lakh and use 4 creators",
    ],
)
def test_no_accidental_budget_edit(campaign, request_text):
    with pytest.raises(ValueError):
        converse(campaign, request_text, {})
    assert campaign.brief.budget == 700000


@pytest.mark.parametrize(
    "text",
    [
        "Gaming. Budget 1 billion",
        "Gaming. Budget 7 lak",
        "Gaming. Target 1 billion views",
        "Gaming. Target 1bn views",
        "Gaming. Budget 10 million lakh",
        "Gaming. Budget 20 million million",
    ],
)
def test_scales_are_not_truncated(text):
    with pytest.raises(ValueError):
        extract(text)


@pytest.mark.parametrize(
    "text,budget",
    [
        ("5G smartphone with budget of 7 lakh", 700000),
        ("iPhone 15 with budget 7 lakh", 700000),
        ("Gaming with 5 lakh 50 thousand", 550000),
        ("Gaming budget 7 hundred thousand", 700000),
    ],
)
def test_product_numbers_and_compound_spend(text, budget):
    parsed = extract(text + ". Target 1.5mn views")
    assert (parsed.budget, parsed.target) == (budget, 1500000)


@pytest.mark.parametrize(
    "details",
    [
        "topic shock 0.5 miss rate 7% repeat dependence 0.2",
        "0.5 topic shock, 7% miss probability, 0.2 repeat dependence",
    ],
)
def test_adjacent_settings(details):
    parsed = extract("Gaming budget 700000 target 1000000 " + details)
    assert (parsed.budget, parsed.target) == (700000, 1000000)
    assert parsed.stress == {"shock": 0.5, "miss": 0.07, "dependence": 0.2}


def test_follow_up_keeps_all_booking_terms(campaign):
    b = converse(
        campaign,
        "Set budget to 6 lakh and allow one popular creator. No other promotions.",
        {},
    ).update
    assert b.budget == 600000 and b.limit_popular and b.exclusive_video
    assert extract(
        "Gaming 6 lakh. 1 popular creator maximum. Exclusively promote our product."
    ).limit_popular


@pytest.mark.parametrize(
    "request_text,excluded",
    [
        ("Avoid creators who promote betting", ["betting"]),
        ("Avoid adult or violent content", ["adult", "violent"]),
        ("Avoid alcohol and no gambling", ["alcohol", "gambling"]),
        ("Avoid violent content for teens", ["violent"]),
    ],
)
def test_same_exclusion_in_follow_up_and_sentence(campaign, request_text, excluded):
    reply = converse(campaign, request_text, {})
    assert reply.action == "rebuild"
    assert (
        reply.update.avoid == excluded == list(extract("Gaming. " + request_text).avoid)
    )


def test_exclusions_only_within_one_caption():
    df = pd.DataFrame(
        {
            "creator": "A",
            "date": pd.date_range("2021-01-01", periods=20),
            "caption": ["gaming medical", "claims gaming"] * 10,
            "topic": "gaming",
            "views": 10,
            "followers": 1000,
            "post": range(20),
        }
    )
    day = pd.Timestamp("2021-01-31")
    b = Brief(goal="Gaming", topics=["gaming"], avoid=["medical claims"])
    assert "A" in eligible(df, day, b)
    df.loc[15, "caption"] = "gaming MEDICAL CLAIMS"
    assert "A" not in eligible(df, day, b)


def test_mandatory_and_excluded_creators_apply_to_follower_comparison():
    b = Brief(
        goal="Gaming",
        topics=["gaming"],
        limit_popular=True,
        include=["4"],
        exclude=["0"],
        budget=700000,
    )
    pool = [
        SimpleNamespace(creator=str(i), price=rate(n), followers=n)
        for i, n in enumerate([500, 20000, 23000, 49999, 60000, 150000, 2000000])
    ]
    a = optimize(pool, b.budget, follow=True, brief=b)
    assert set(a.posts) == {"1", "2", "3", "4"}
    with pytest.raises(ValueError, match="required"):
        validate(dict.fromkeys("1235", 1), pool, b.budget, brief=b)
    with pytest.raises(ValueError, match="excluded"):
        validate(dict.fromkeys("0124", 1), pool, b.budget, brief=b)


def test_csv_exact_counts_and_literal_identifiers(tmp_path):
    f = tmp_path / "posts.csv"
    header = "creator,post,date,caption,views,followers,snapshot"

    def row(i, value):
        return f"NA,{i},2020-01-01,gaming,{value},1000,2020-02-01"

    f.write_text(
        "\n".join(
            [
                header,
                row(1, "20.0"),
                row(2, "2.0000000000000001"),
                row(3, "1e20"),
                row(4, "inf"),
            ]
        )
    )
    df, _, report = read_csv(f)
    assert df.views.tolist() == [20] and report["views"] == 3
    f.write_text(header + ",views\n" + row(1, "10") + ",20\n")
    with pytest.raises(ValueError, match="Duplicate"):
        read_csv(f)


@pytest.mark.parametrize(
    "value", ["{broken", "[]", '{"strategy":"wrong"}', '{"avoid":null}']
)
def test_preferences_recover_without_overwriting_saved_versions(tmp_path, value):
    db = Store(tmp_path / "prefs.sqlite")
    db.save_preferences("Tea", "Growth", False, [])
    with db.connection() as conn:
        conn.execute("UPDATE preferences SET body=?", (value,))
    with pytest.raises(ValueError):
        db.preferences()
    db.save_preferences("Brand", "Balanced", True, ["betting"])
    assert db.preferences()["avoid"] == ["betting"]


def test_csv_rejects_shifted_record(tmp_path):
    path = tmp_path / "extra.csv"
    path.write_text(
        "creator,post,date,caption,views,followers,snapshot\nextra,c,p,2020-01-01,tea,12,40,2020-02-01\n"
    )
    with pytest.raises(ValueError, match="more fields"):
        read_csv(path)


def test_database_releases_file_after_errors(tmp_path):
    path = tmp_path / "history.sqlite"
    db = Store(path)
    with pytest.raises(ValueError):
        db.approve(999)
    assert db.versions() == []
    path.rename(tmp_path / "moved.sqlite")
    memory = Store(":memory:")
    memory.save_preferences("Tea", "Growth", False, [])
    assert memory.preferences()["name"] == "Tea"
