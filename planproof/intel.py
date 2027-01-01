import json
import pickle

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from .data import digest, history


def context_features(d, views, dates, ends, usual):
    """Summarize at most 60 mature posts, with the same cutoff as the short history."""
    positions = ends[:, None] + np.arange(-60, 0)
    valid = positions >= 0
    pos = np.maximum(positions, 0)
    age = (
        np.asarray(dates, dtype="datetime64[ns]").reshape(-1, 1) - d[pos]
    ) / np.timedelta64(1, "D")
    z = np.log1p(views[pos]) - np.log1p(usual[:, None])
    values = np.where(valid, z, np.nan)
    same_day = valid & (age % 7 == 0)
    recent = valid & (age < 35)
    count = valid.sum(1)

    # Shrink weekday and recent contrasts toward the short-history median
    # when few observations are available.
    def contrast(mask):
        return np.where(mask, z, 0).sum(1) / (2 + mask.sum(1))

    q10, q25, median, q75, q90 = np.nanquantile(
        values, [0.1, 0.25, 0.5, 0.75, 0.9], axis=1
    )
    weekday = (np.asarray(dates, dtype="datetime64[D]").reshape(-1).astype(int) + 3) % 7
    return np.column_stack(
        [
            count,
            median,
            np.nanmean(values, axis=1),
            np.nanstd(values, axis=1),
            q10,
            q25,
            q75,
            q90,
            q75 - q25,
            np.nanmedian(values[:, -25:], axis=1),
            np.nanmedian(np.abs(values), axis=1),
            np.where(valid, age, 0).max(1),
            recent.sum(1),
            contrast(recent),
            same_day.sum(1),
            contrast(same_day),
            contrast(same_day & recent),
            (valid & (z > np.log(3))).sum(1) / count,
            (valid & (z < -np.log(3))).sum(1) / count,
            (valid[:, 1:] & valid[:, :-1] & (np.diff(age, axis=1) == 0)).sum(1) / count,
            np.sin(2 * np.pi * weekday / 7),
            np.cos(2 * np.pi * weekday / 7),
        ]
    )


def matrix(g, dates, k, *, context=False):
    d = g.date.to_numpy()
    ends = history(d, dates, True)
    ends = np.atleast_1d(ends)
    if (ends < k).any():
        raise ValueError("Insufficient permitted history")
    pos = ends[:, None] + np.arange(-k, 0)
    v = g.views.to_numpy()[pos]
    t = g.topic.to_numpy()[pos]
    usual = np.median(v, axis=1)
    z = np.log1p(v) - np.log1p(usual[:, None])
    gaps = np.diff(d[pos], axis=1) / np.timedelta64(1, "D")
    lag = (np.asarray(dates, dtype="datetime64[ns]") - d[pos[:, -1]]) / np.timedelta64(
        1, "D"
    )
    features = np.column_stack(
        [
            np.log1p(usual),
            z.std(1),
            z[:, -1],
            z[:, -2:].mean(1),
            z[:, 0],
            z.mean(1),
            gaps.mean(1),
            lag,
            (t == t[:, [-1]]).mean(1),
            np.median(np.abs(z), axis=1),
            np.median(z[:, -3:], axis=1),
            z.max(1),
            z.min(1),
            np.abs(np.diff(z, axis=1)).mean(1),
            (z[:, -1] - z[:, -2]),
            z[:, -min(4, k) :].mean(1),
            np.median(gaps, axis=1),
            gaps[:, -1],
            lag / (1 + gaps.mean(1)),
            (t[:, 1:] != t[:, :-1]).mean(1),
            (z * np.linspace(-1, 1, k)).mean(1),
        ]
    )

    if context:
        extras = context_features(d, g.views.to_numpy(), dates, ends, usual)
        features = np.column_stack([features, extras])
    return usual, features


def samples(x, k, *, context=False, start=None):
    parts = []
    for _, g in x.groupby("creator"):
        d = g.date.to_numpy()
        ok = history(d, g.date, True) >= 10
        if start is not None:
            ok &= d >= np.datetime64(start)
        if not ok.any():
            continue
        u, f = matrix(g, d[ok], k, context=context)
        ref = u if k == 10 else matrix(g, d[ok], 10)[0]
        p = g.loc[ok, ["creator", "date", "views"]].copy()
        p["u"] = u
        p["ref"] = ref
        if context:
            pos = history(d, d[ok])[:, None] + np.arange(-10, 0)
            p["average"] = g.views.to_numpy()[pos].mean(axis=1)
        parts.append(pd.concat([p, pd.DataFrame(f, index=p.index)], axis=1))
    if not parts:
        raise ValueError("No posts with ten permitted predecessors")
    return pd.concat(parts).sort_values("date")


FEATURES = list(range(21))


def central(m, f):
    base = m["tree"].predict(f[:, :9])
    if not m.get("weight"):
        return base
    return base + m["weight"] * (m["expanded"].predict(f) - base)


def infer(m, f):
    with threadpool_limits(limits=1):
        y = central(m, f)
        spread = np.exp(m["scale"].predict(f)).clip(0.08, 2)
    return np.column_stack((y, y + spread * m["q"][0], y + spread * m["q"][1]))


def score(m, p):
    if p.empty:
        return {}, p
    a = (
        infer(m, p[list(range(m.get("feature_count", len(FEATURES))))].values)
        + np.log((p.u.values + 1) / (p.ref.values + 1))[:, None]
    )
    y = np.log((p.views + 1) / (p.ref + 1))
    p = p.assign(error=abs(y - a[:, 0]), base=abs(y), pred=a[:, 0])
    return {
        "n": len(p),
        "mae": p.error.mean(),
        "zero": p.base.mean(),
        "coverage": ((a[:, 1] <= y) & (y <= a[:, 2])).mean(),
        "width": (a[:, 2] - a[:, 1]).mean(),
        "baseline_width": float(np.ptp(m["base"])),
    }, p


def fit_predictor(valid, hold, lock, *, context=False):
    """Fit the point model on early targets and calibrate on a disjoint later window."""
    if len(valid) < 50 or len(hold) < 20:
        raise ValueError("Need 50 training and 20 calibration targets")
    columns = [col for col in valid if isinstance(col, int)] if context else FEATURES
    y = np.log((valid.views + 1) / (valid.u + 1)).values
    f = valid[columns].values

    def tree(leaves=15, steps=75):
        return HistGradientBoostingRegressor(
            max_iter=steps,
            max_leaf_nodes=leaves,
            learning_rate=0.07,
            early_stopping=False,
            random_state=lock["seed"],
        )

    with threadpool_limits(limits=1):
        # The pilot's original blend stays fixed. Give extra history more
        # influence only in the separate long-history candidate.
        weight = 0.8 if context else 0.5
        model = tree().set_params(loss="absolute_error").fit(f[:, :9], y)
        expanded = (
            (tree(23, 100) if context else tree())
            .set_params(loss="absolute_error")
            .fit(f, y)
        )
        predictor = {"tree": model, "expanded": expanded, "weight": weight}
        scale = tree().fit(f, np.log(abs(y - central(predictor, f)) + 0.05))
        h = hold[columns].values
        residual = np.log((hold.views + 1) / (hold.u + 1)) - central(predictor, h)
        std = residual / np.exp(scale.predict(h)).clip(0.08, 2)
    m = dict(
        **predictor,
        scale=scale,
        q=np.quantile(std, [0.1, 0.9]),
        base=np.quantile(y, [0.1, 0.9]),
        errors=std.values,
        lock=lock,
    )
    if context:
        m.update(context=True, feature_count=len(columns))
    return m


def fit(x, tune, root, lock):
    models = {}
    metrics = {}
    for k in [10, 3]:
        p = samples(history(x, tune), k)
        cal = tune - pd.Timedelta(days=49)
        valid = history(p, cal)
        hold = p[p.date >= cal]
        m = fit_predictor(valid, hold, lock)
        models[k] = m
        metrics[k] = {
            "feature_count": len(FEATURES),
            "blend_weight": m["weight"],
            "training": len(valid),
            "calibration": len(hold),
            "validation": score(m, hold)[0],
        }
    raw = pickle.dumps(models)
    (root / "intel-v2.pkl").write_bytes(raw)
    (root / "training-v2.json").write_text(
        json.dumps({"metrics": metrics, "sha256": digest(raw), "lock": lock}, indent=2)
    )
    return models


def load(root, lock):
    meta = json.loads((root / "training-v2.json").read_text())
    raw = (root / "intel-v2.pkl").read_bytes()
    if meta["lock"] != lock or digest(raw) != meta["sha256"]:
        raise ValueError("Training provenance mismatch")
    return pickle.loads(raw)
