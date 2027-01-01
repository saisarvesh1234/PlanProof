"""Chronological research comparisons. Never runs the sealed evaluation."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from threadpoolctl import threadpool_limits

from .data import digest, history, read_csv
from .intel import infer, load, matrix
from .llm import Local, models

OUT = Path("runs/experiments")


def development():
    root = Path("runs/competition")
    if (root / "final").exists():
        raise ValueError("Official run sealed")
    lock = json.loads((root / "split.json").read_text())
    src = Path("data/pilot.csv")
    if digest(src.read_bytes()) != lock["fingerprint"]:
        raise ValueError("Pilot changed")
    data = read_csv(src)[0]
    data = data[(data.date < lock["test"]) & ~data.creator.isin(lock["unseen"])]
    return (
        data.sort_values(["creator", "date", "post"]),
        pd.Timestamp(lock["tune"]),
        load(root, lock)[10],
    )


def features(g, dates):
    dates = np.atleast_1d(np.asarray(dates, dtype="datetime64[ns]"))
    u, f = matrix(g, dates, 10)
    d = g.date.to_numpy()
    pos = history(d, dates)[:, None] + np.arange(-10, 0)
    v = g.views.to_numpy()[pos]
    z = np.log1p(v) - np.log1p(u[:, None])
    types = g.topic.to_numpy()[pos]
    same = types == types[:, [-1]]
    length = g.caption.str.len().to_numpy()[pos]
    weekday = (dates.astype("datetime64[D]").astype(int) + 3) % 7
    month = dates.astype("datetime64[M]").astype(int) % 12
    day = (d[pos].astype("datetime64[D]").astype(int) + 3) % 7
    age = (dates[:, None] - d[pos]) / np.timedelta64(1, "D")
    extra = np.column_stack(
        [
            np.log1p(v.mean(1)),
            z[:, -3:].mean(1) - z[:, :3].mean(1),
            (same * z).sum(1) / same.sum(1),
            length.mean(1),
            length[:, -1],
            (z > np.log(3)).mean(1),
            np.where(z > np.log(3), age, 999).min(1),
            (z * (day == weekday[:, None])).sum(1)
            / np.maximum(1, (day == weekday[:, None]).sum(1)),
            np.sin(2 * np.pi * month / 12),
            np.cos(2 * np.pi * month / 12),
            np.sin(2 * np.pi * weekday / 7),
            np.cos(2 * np.pi * weekday / 7),
            np.log1p(age[:, 0]),
            np.quantile(z, 0.25, axis=1),
            np.quantile(z, 0.75, axis=1),
        ]
    )
    return u, np.column_stack([f, extra]), v


def benchmark():
    OUT.mkdir(parents=True, exist_ok=True)
    x, start, m = development()
    pieces = []
    for _, g in x.groupby("creator"):
        dates = g.date.to_numpy()
        ok = history(dates, dates) >= 10
        if not ok.any():
            continue
        u, f, v = features(g, dates[ok])
        pieces.append((dates[ok], f, v, np.log1p(g.views.to_numpy()[ok]), u))
    dates, f, v, y, u = [np.concatenate(a) for a in zip(*pieces, strict=True)]
    train = dates <= (start - pd.Timedelta(days=56))
    test = dates >= start
    offset = np.log1p(u[test])
    base = infer(m, f[test, :21])
    guesses = {
        "median10": offset,
        "average10": np.log1p(v[test].mean(1)),
        "current": offset + base[:, 0],
    }
    result = {
        "train": int(train.sum()),
        "test": int(test.sum()),
        "coverage": float(
            ((y[test] >= offset + base[:, 1]) & (y[test] <= offset + base[:, 2])).mean()
        ),
        "log_mae": {},
    }

    def save():
        result["log_mae"] = {
            k: float(np.abs(pred - y[test]).mean()) for k, pred in guesses.items()
        }
        (OUT / "forecast.json").write_text(json.dumps(result, indent=2))
        print(result, flush=True)

    save()
    candidates = {
        "expanded_hist": HistGradientBoostingRegressor(
            loss="absolute_error",
            max_iter=115,
            max_leaf_nodes=23,
            random_state=27,
            early_stopping=False,
        ),
        "forest": RandomForestRegressor(
            n_estimators=32,
            max_depth=12,
            min_samples_leaf=35,
            n_jobs=2,
            random_state=27,
            max_samples=0.55,
        ),
    }
    sys.path.insert(0, str(OUT / "packages"))
    try:
        from catboost import CatBoostRegressor

        candidates["catboost"] = CatBoostRegressor(
            iterations=160,
            loss_function="MAE",
            verbose=False,
            thread_count=2,
            random_seed=27,
            allow_writing_files=False,
        )
    except ImportError:
        print("CatBoost unavailable")
    try:
        from lightgbm import LGBMRegressor

        candidates["lightgbm"] = LGBMRegressor(
            n_estimators=125, objective="mae", n_jobs=2, verbosity=-1, random_state=27
        )
    except ImportError:
        print("LightGBM unavailable")
    for name, model in candidates.items():
        with threadpool_limits(2):
            model.fit(f[train], y[train] - np.log1p(u[train]))
            guesses[name] = offset + model.predict(f[test])
        save()
    guesses["blend"] = np.mean([guesses[k] for k in ["current", *candidates]], axis=0)
    save()
    names = models()
    if not names:
        print("No local LLM. Rerun with local inference running.")
        return
    llm = Local(names[0])
    rows = []
    for i in np.random.default_rng(27).choice(
        len(offset), min(40, len(offset)), replace=False
    ):
        prompt = json.dumps(
            {
                "prior_views_oldest_first": v[test][i].tolist(),
                "features_in_model_order": f[test, :21][i].round(4).tolist(),
                "date": str(dates[test][i])[:10],
            }
        )
        try:
            answer = llm.predict(prompt)
        except (OSError, ValueError, TypeError):
            continue
        rows.append(
            {k: float(abs(pred[i] - y[test][i])) for k, pred in guesses.items()}
            | {"llm": float(abs(np.log1p(float(answer)) - y[test][i]))}
        )
        result["matched"] = {
            "model": names[0],
            "n": len(rows),
            "log_mae": pd.DataFrame(rows).mean().to_dict(),
        }
        (OUT / "forecast.json").write_text(json.dumps(result, indent=2))
    print(result.get("matched", "No successful LLM calls"))


if __name__ == "__main__":
    benchmark()
