import numpy as np
import pandas as pd

from planproof.data import read_csv
from planproof.evaluate import audit_test, comparison
from planproof.intel import samples, score


class Constant:
    def predict(self, x):
        return np.zeros(len(x))


def test_three_post_reference_stays_in_scorer():
    g = pd.DataFrame(
        {
            "creator": "X",
            "date": pd.date_range("2020-01-01", periods=11, freq="7D"),
            "topic": "tea",
            "views": [9] * 7 + [99] * 4,
        }
    )
    p = samples(g, 3)
    assert p.u.iloc[0] == 99 and p.ref.iloc[0] == 9
    m = {"tree": Constant(), "scale": Constant(), "q": [-1, 1], "base": [-1, 1]}
    a, _ = score(m, p)
    assert a["mae"] < 1e-8 and a["zero"] > 2


def test_audit_fixture():
    rows = []
    for i in range(55):
        for j in range(42):
            rows.append(
                (
                    str(i),
                    pd.Timestamp("2020-01-01") + pd.Timedelta(days=3 * j),
                    str(i % 5),
                    "fixture",
                    100,
                )
            )
    x = pd.DataFrame(rows, columns=["creator", "date", "topic", "caption", "views"])
    result = audit_test(x, 27)
    assert result["planted"] == {"spike": 60, "gap": 60, "switch": 80, "total": 200}
    assert result["audit"]["switch"] == 80


def test_pair_order():
    assert comparison({"a": 10, "b": 20}, {"c": 6}) == comparison(
        {"b": 20, "a": 10}, {"c": 6}
    )


def test_duplicate(tmp_path):
    f = tmp_path / "sample.csv"
    row = "c,p1,2020-01-01,tea,1,10,2021-01-01\n"
    f.write_text(
        "creator,post,date,caption,views,followers,snapshot\n"
        + row
        + row
        + row.replace("p1", "p2")
    )
    x, _, r = read_csv(f)
    assert r["duplicate"] == 2 and len(x) == 1


def test_independent_scoring_fixture(tmp_path):
    from planproof.evaluate import evaluate
    from planproof.types import Brief

    # Independent weekly toy series. No project data or held-out files.
    rows = []
    for i in range(8):
        for j in range(24):
            rows.append(
                (
                    str(i),
                    str(j),
                    pd.Timestamp("2020-01-01") + pd.Timedelta(days=7 * j),
                    "tea",
                    "tea",
                    100,
                    6000,
                )
            )
    x = pd.DataFrame(
        rows,
        columns=["creator", "post", "date", "topic", "caption", "views", "followers"],
    )
    m = {
        "tree": Constant(),
        "scale": Constant(),
        "q": [-0.2, 0.2],
        "base": [-0.2, 0.2],
        "errors": np.arange(-10, 10),
        "lock": {"seed": 27, "mode": "demo", "unseen": ["7"]},
    }
    r = evaluate(
        x,
        pd.Timestamp("2020-04-22"),
        {10: m, 3: m},
        Brief(goal="test tea", topics=["tea"], budget=20000),
        tmp_path,
        final=True,
    )
    assert r["unseen3"]["n"] == 8 and r["seen10"]["n"] == 56
    assert r["sample_shortfalls"] == {"seen": 44, "unseen": 92}
    assert r["totals"]["full"] == 2000 and r["llm"] == "unavailable"
