"""The public experimental model must respect the original forecast information boundary."""

import numpy as np
import pandas as pd
import pytest

from planproof.data import history
from planproof.forecast_trial import extra_training, qualifies, savings
from planproof.intel import fit_predictor, infer, matrix, samples, score


def series():
    return pd.DataFrame(
        {
            "creator": "A",
            "date": pd.date_range("2019-01-01", periods=160),
            "views": np.arange(160) ** 2,
            "topic": ["gaming", "tea"] * 80,
        }
    )


def test_extended_features_cannot_see_recent_or_future_results():
    g = series()
    date = g.date.iloc[100]
    base, short = matrix(g, date, 10)
    level, long = matrix(g, date, 10, context=True)
    assert long.shape == (1, 43) and np.isfinite(long).all()
    np.testing.assert_array_equal(base, level)
    np.testing.assert_array_equal(long[:, :21], short)
    # Only indices 34 through 93 are permitted, including the seventh day.
    g.loc[(g.index < 34) | (g.index > 93), ["views", "topic"]] = [999999999, "new"]
    np.testing.assert_allclose(matrix(g, date, 10, context=True)[1], long)
    g.loc[34, "views"] = 999999999
    assert not np.array_equal(matrix(g, date, 10, context=True)[1], long)
    # Ten predecessors suffice, and the first 21 columns still match.
    _, early = matrix(g, g.date.iloc[16], 10, context=True)
    assert early[0, 21] == 10 and np.isfinite(early).all()


def test_training_and_live_inputs_agree():
    g = series()
    p = samples(g, 10, context=True)
    m = fit_predictor(p.iloc[:80], p.iloc[90:120], {"seed": 27}, context=True)
    later = samples(g, 10, context=True, start=g.date.iloc[145])
    stats, rows = score(m, later)
    assert stats["n"] == 15 and m["feature_count"] == 43
    for i in [145, 159]:
        date = g.at[i, "date"]
        _, f = matrix(history(g, date), date, 10, context=True)
        np.testing.assert_allclose(f[0], later.loc[i, list(range(43))].astype(float))
        assert infer(m, f)[0, 0] == pytest.approx(rows.at[i, "pred"])


@pytest.mark.parametrize(
    "change",
    [
        {"creator": "held"},
        {"creator": "pilot"},
        {"post": "old"},
        {"date": "2019-08-04"},
        {"snapshot": "2020-01-01"},
        {"views": -1},
    ],
)
def test_external_records_fail_closed(tmp_path, change):
    lock = {
        "test": "2019-08-04",
        "snapshot": "2019-10-29",
        "unseen": ["held"],
        "topics": ["gaming"],
    }
    pilot = pd.DataFrame({"creator": ["pilot"], "post": ["old"]})
    row = {
        "creator": "other",
        "post": "new",
        "date": "2019-04-14",
        "snapshot": "2019-11-02",
        "views": 10,
        "caption": "gaming",
    }
    path = tmp_path / "extra.csv"
    cutoff = pd.Timestamp("2019-04-21")
    pd.DataFrame([row, {**row, "date": "2019-04-15", "post": "late"}]).to_csv(
        path, index=False
    )
    assert extra_training(path, pilot, lock, cutoff).post.tolist() == ["new"]
    pd.DataFrame([{**row, **change}]).to_csv(path, index=False)
    with pytest.raises(ValueError):
        extra_training(path, pilot, lock, cutoff)


def test_selection_limits_and_bootstrap():
    result = {
        "candidate": {"mae": 0.9, "coverage": 0.8, "width": 2.8},
        "current": {"mae": 1, "baseline_width": 3},
        "median10": 1.1,
        "mean10": 1.2,
    }
    assert qualifies(result)
    for field, value in [
        ("coverage", 0.77),
        ("coverage", 0.83),
        ("width", 3.01),
        ("mae", 1),
    ]:
        assert not qualifies(
            {**result, "candidate": {**result["candidate"], field: value}}
        )
    rows = pd.DataFrame({"creator": ["A", "B", "B"], "error": [0.5, 0.5, 0.5]})
    delta = savings(rows, pd.Series([1.0, 1.0, 1.0]))
    assert delta["interval95"] == [0.5, 0.5]


def test_dashboard_requires_matching_artifacts(tmp_path, monkeypatch):
    import json
    import pickle

    from planproof import forecast_trial as trial
    from planproof.data import digest

    monkeypatch.setattr(trial, "ROOT", tmp_path)
    monkeypatch.setattr(trial, "BASE", tmp_path)
    extra = tmp_path / "extra"
    monkeypatch.setattr(trial, "EXTRA", extra)
    extra.write_bytes(b"extra")
    (tmp_path / "intel-v2.pkl").write_bytes(b"base")
    base = {"lock": {"fingerprint": trial.PILOT}, "id": digest(b"base")}
    assert trial.dashboard_model(base) is base
    raw = pickle.dumps({"lock": base["lock"], "context": True})
    report = {
        "pilot_sha256": trial.PILOT,
        "base_sha256": base["id"],
        "extra_sha256": digest(b"extra"),
        "rule_sha256": digest(trial.RULE.encode()),
        "sha256": digest(raw),
    }
    (tmp_path / "candidate.pkl").write_bytes(raw)
    (tmp_path / "selection.json").write_text(json.dumps(report))
    report.update(
        keep=True,
        current={"mae": 1, "baseline_width": 3},
        candidate={"mae": 0.9, "coverage": 0.8, "width": 2.8},
        median10=1.1,
        mean10=1.2,
    )
    (tmp_path / "result.json").write_text(json.dumps(report))
    assert trial.dashboard_model(base)["id"] == digest(raw)
    assert "context" not in base
    (tmp_path / "candidate.pkl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        trial.dashboard_model(base)
