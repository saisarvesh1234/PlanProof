"""The public display layer must not change the creator being booked."""

import re
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest

from planproof.identities import Directory
from planproof.portraits import avatar
from planproof.reports import table


def test_aliases_cover_a_workspace_and_stay_stable_across_orders():
    ids = [f"P{i:012x}" for i in range(5000)]
    people = Directory(ids)
    assert len(set(people.names.values())) == len(ids)
    assert people.names == Directory(reversed(ids)).names
    assert not Directory(["C303"]).names
    assert people.display("C303 and photos") == "C303 and photos"
    assert people.name(ids[5]) in people.display("Booking " + ids[5] + ".")
    assert people.display(ids[5] + "/intel") == people.name(ids[5]) + "/intel"


def test_name_resolution_handles_collisions_and_rejects_other_pools():
    people = Directory(f"P{i:012x}" for i in range(5000))
    cid, name = next(
        (cid, name) for cid, name in people.names.items() if len(name.split()) == 3
    )
    first, _, last = name.split()
    other = people.by_name[f"{first} {last}".casefold()]
    pool = [SimpleNamespace(creator=i) for i in [cid, other]]
    question = f"Replace {name.upper()} with {first.lower()}  {last}"
    assert people.resolve(question, pool) == f"Replace {cid} with {other}"
    assert people.resolve(f"Why {name}?", pool) == f"Why {cid}?"
    assert people.resolve(f"Why {cid}?", pool) == f"Why {cid}?"
    assert people.resolve("Why " + name + "ville?", pool) == "Why " + name + "ville?"
    with pytest.raises(ValueError, match="outside"):
        people.resolve(f"Why {name}?", pool[1:])
    with pytest.raises(ValueError, match="full names"):
        people.resolve(f"Replace {name} with Unknown Creator", pool)


def test_portable_portrait_contains_no_link_to_creator():
    for i in range(120):
        cid = f"P{i:012x}"
        art = avatar(cid)
        assert art == avatar(cid)
        assert cid not in art
        assert not re.search("script|image|href", art, re.IGNORECASE)
        assert ET.fromstring(art).attrib["viewBox"] == "0 0 100 100"


def test_display_export_preserves_record_and_cost():
    cid = "P0123456789ab"
    people = Directory([cid])
    candidate = SimpleNamespace(
        creator=cid,
        topic="audio",
        price=5000,
        forecast=SimpleNamespace(low=120, high=720),
    )
    p = SimpleNamespace(
        mode="competition",
        pool=[candidate],
        chosen=SimpleNamespace(posts={cid: 2}),
        stats=SimpleNamespace(expected={cid: 800}),
    )
    result = table(p, people=people)
    assert result.iloc[0].fictional_name == people.name(cid)
    assert result.iloc[0].spend_INR == 10000
    assert result.drop(columns="fictional_name").equals(table(p))
    assert list(p.chosen.posts) == [cid]


def test_all_topic_markers_are_supported():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string("""
from planproof.data import TOPICS
from planproof.portraits import topic_badge
for topic in TOPICS:
    topic_badge(topic)
""").run(timeout=25)
    assert not app.exception
