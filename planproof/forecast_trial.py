"""Compare public creator forecasters on development posts only."""

import argparse
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from .data import digest, freeze, history
from .discovery import EXTRA, PILOT
from .intel import fit_predictor, samples, score

ROOT = Path("runs/experiments/forecast-v3")
BASE = Path("runs/competition")
RULE = "PlanProof public forecast experiment v3\nUse only local YouNiverse development data. Keep pilot split, original artifacts, Qwen 0.5B, official evaluation, planner weights and three-post model unchanged.\nFit through 2019-04-14 inclusive using the original pilot plus eligible extra creators, excluding all pilot identities from the expansion. Strict seven-day outcome delay. No features from the current post other than date. No identity or follower inputs.\nA uses the existing 21-feature model with extra examples. B adds up to 60 mature posts for medium-term levels, dispersion, activity and weekday patterns. Fit both on identical examples. Use the original pilot calibration dates 2019-04-21 through 2019-06-02 to calibrate quantiles and select the lower log MAE candidate. Break ties in favor of A.\nEvaluate that selected candidate once on pilot tuning dates 2019-06-09 through 2019-08-03, never on the protected period or reserved creators. Keep for the public development dashboard only if mean absolute log error is lower than the current model and last-ten mean and median, nominal 80% coverage lies in [78%,82%], and mean log width does not exceed the original unconditional baseline. Otherwise retain the existing model. Report paired creator bootstrap 95% intervals for error savings. Do not tune to the results.\nUse Qwen 0.5B only as an additional benchmark on a fixed sample of 100 tuning posts, seed 27, with the same available numeric history. It has no role in model selection. Keep raw predictions private.\n"


def extra_training(path, pilot, lock, cutoff):
    extra = pd.read_csv(
        path,
        dtype={"creator": str, "post": str},
        parse_dates=["date", "snapshot"],
        keep_default_na=False,
    )
    if (extra.date >= pd.Timestamp(lock["test"])).any() or extra.creator.isin(
        lock["unseen"]
    ).any():
        raise ValueError("Expansion includes protected records")
    if (
        extra.creator.isin(pilot.creator).any()
        or extra.post.isin(pilot.post).any()
        or extra.duplicated(["creator", "post"]).any()
    ):
        raise ValueError("Expansion must be disjoint from the pilot and unique")
    start = pd.Timestamp(lock["snapshot"])
    if (
        not extra.snapshot.between(start, start + pd.Timedelta(days=30)).all()
        or (extra.date > extra.snapshot).any()
    ):
        raise ValueError("Unexpected collection dates")
    if (
        extra.views.isna().any()
        or (extra.views < 0).any()
        or not extra.views.mod(1).eq(0).all()
    ):
        raise ValueError("Invalid public view counts")
    rows = (
        history(extra, cutoff)
        .sort_values(["creator", "date", "post"])
        .reset_index(drop=True)
    )
    # Use the same keyword vocabulary as read_csv for pilot training.
    rows["topic"] = (
        rows.caption.str.lower()
        .str.extract(r"\b(" + "|".join(lock["topics"]) + r")\b", expand=False)
        .fillna("other")
    )
    return rows


def savings(rows, reference, seed=27):
    """Paired log MAE savings with a creator-block percentile interval."""
    values = pd.DataFrame({"creator": rows.creator, "delta": reference - rows.error})
    groups = values.groupby("creator").delta.agg(["sum", "size"]).to_numpy()
    rng = np.random.default_rng(seed)
    totals = groups[rng.integers(len(groups), size=(1000, len(groups)))].sum(axis=1)
    limits = np.quantile(totals[:, 0] / totals[:, 1], [0.025, 0.975])
    return {"mae_saved": float(values.delta.mean()), "interval95": limits.tolist()}


def qualifies(result):
    after = result["candidate"]
    return (
        after["mae"]
        < min(result["current"]["mae"], result["median10"], result["mean10"])
        and 0.78 <= after["coverage"] <= 0.82
        and after["width"] <= result["current"]["baseline_width"]
    )


def check_inputs():
    from .benchmark import development

    if (BASE / "final").exists():
        raise ValueError("Official run sealed")
    x, tune, current = development()
    lock = current["lock"]
    if (
        lock["fingerprint"] != PILOT
        or lock["tune"] != "2019-06-09"
        or lock["test"] != "2019-08-04"
    ):
        raise ValueError("Expected the fixed YouNiverse development split")
    return x.reset_index(drop=True), tune, current


def run():
    x, tune, current = check_inputs()
    lock = current["lock"]
    ROOT.mkdir(parents=True, exist_ok=True)
    rule_path = ROOT / "selection.txt"
    if rule_path.exists() and rule_path.read_text(encoding="utf8") != RULE:
        raise ValueError("Selection rule changed")
    rule_path.write_text(RULE, encoding="utf8")
    cal = tune - pd.Timedelta(days=49)
    extra = extra_training(EXTRA, x, lock, cal)
    original = samples(history(x, tune), 10, context=True)
    train = history(original, cal)
    hold = original.loc[original.date >= cal]
    new = samples(extra, 10, context=True)
    combined = pd.concat([train, new], ignore_index=True).sort_values(
        "date", kind="stable"
    )
    report = {
        "rule_sha256": digest(RULE.encode()),
        "pilot_sha256": PILOT,
        "base_sha256": digest((BASE / "intel-v2.pkl").read_bytes()),
        "extra_sha256": digest(EXTRA.read_bytes()),
        "fit_through": str(combined.date.max().date()),
        "pilot_training": len(train),
        "extra_training": len(new),
        "extra_creators": new.creator.nunique(),
        "total_training": len(combined),
        "calibration": len(hold),
        "calibration_mae": {"current": score(current, hold)[0]["mae"]},
    }
    print(report, flush=True)
    candidates = {}
    for name in ["A", "B"]:
        model = fit_predictor(combined, hold, lock, context=name == "B")
        candidates[name] = model
        report["calibration_mae"][name] = score(model, hold)[0]["mae"]
        print("Calibration", name, report["calibration_mae"][name], flush=True)
    chosen = min(candidates, key=report["calibration_mae"].get)
    model = candidates[chosen]
    report["selected"] = chosen
    report["features"] = model.get("feature_count", 21)
    raw = pickle.dumps(model)
    report["sha256"] = digest(raw)
    # Save the selected recipe before creating any tuning targets.
    freeze(ROOT / "selection.json", report)
    (ROOT / "candidate.pkl").write_bytes(raw)
    write_comparison(x, tune, current, model, report)


def write_comparison(x, tune, current, model, report):
    tuning = samples(x, 10, context=True, start=tune)
    before, old = score(current, tuning)
    after, rows = score(model, tuning)
    mean_err = (np.log1p(rows.views) - np.log1p(rows.average)).abs()
    report.update(
        current=before,
        candidate=after,
        mean10=mean_err.mean(),
        median10=rows.base.mean(),
        creators=rows.creator.nunique(),
        from_date=str(rows.date.min().date()),
        to_date=str(rows.date.max().date()),
        savings={
            name: savings(rows, v)
            for name, v in [
                ("current", old.error),
                ("mean10", mean_err),
                ("median10", rows.base),
            ]
        },
    )
    report["keep"] = bool(qualifies(report))
    freeze(ROOT / "result.json", report)
    print(json.dumps(report, indent=2))


def load_candidate(report):
    raw = (ROOT / "candidate.pkl").read_bytes()
    if (
        digest(raw) != report["sha256"]
        or digest((BASE / "intel-v2.pkl").read_bytes()) != report["base_sha256"]
    ):
        raise ValueError("Candidate or original model changed")
    return pickle.loads(raw)


def revision():
    """Invalidate the dashboard cache on new results or missing artifacts."""
    return tuple(
        path.stat().st_mtime_ns if path.is_file() else None
        for path in (
            ROOT / "result.json",
            ROOT / "candidate.pkl",
            ROOT / "selection.json",
        )
    )


def dashboard_model(current):
    """Return an accepted, source-matched forecaster or keep the pilot intact."""
    result = ROOT / "result.json"
    if current["lock"]["fingerprint"] != PILOT or not result.exists():
        return current
    report = json.loads(result.read_text())
    if not report.get("keep"):
        return current
    decision = json.loads((ROOT / "selection.json").read_text())
    if (
        not qualifies(report)
        or report["pilot_sha256"] != PILOT
        or report["base_sha256"] != current["id"]
        or report["rule_sha256"] != digest(RULE.encode())
        or any(report.get(k) != value for k, value in decision.items())
        or not EXTRA.is_file()
        or report["extra_sha256"] != digest(EXTRA.read_bytes())
    ):
        raise ValueError("Forecast experiment source or selection changed")
    candidate = load_candidate(report)
    if candidate["lock"] != current["lock"]:
        raise ValueError("Forecast experiment split changed")
    return {**candidate, "id": report["sha256"], "version": "v3"}


def compare_qwen():
    """Matched numeric inputs only. Send no names, captions or outcomes."""
    from .llm import Local, models

    name = "Qwen2.5-0.5B-Instruct-Q4_K_M"
    if name not in models():
        raise ValueError("Start the existing local Qwen 0.5B server first.")
    llm = Local(name)
    x, tune, current = check_inputs()
    report = json.loads((ROOT / "selection.json").read_text())
    model = load_candidate(report)
    p = samples(x, 10, context=True, start=tune).sample(n=100, random_state=27)
    _, old = score(current, p)
    _, rows = score(model, p)
    contexts = {c: g for c, g in x.groupby("creator")}
    count = 60 if model.get("context") else 10
    fields = list(range(report["features"]))
    errors = []
    for i, (idx, row) in enumerate(rows.iterrows(), start=1):
        g = history(contexts[row.creator], row.date).tail(count)
        prompt = json.dumps(
            {
                "date": str(row.date.date()),
                "prior_views_oldest_first": g.views.tolist(),
                "features_in_model_order": row[fields].astype(float).round(4).tolist(),
            },
            separators=(",", ":"),
        )
        try:
            guess = llm.predict(prompt)
            if guess > 2**53 - 1:
                raise ValueError("Guess too large")
        except (ValueError, TypeError, OSError):
            if llm.offline:
                raise
            continue
        truth = np.log1p(row.views)
        errors.append(
            {
                "qwen": abs(np.log1p(guess) - truth),
                "candidate": row.error,
                "current": old.at[idx, "error"],
                "mean10": abs(np.log1p(row.average) - truth),
                "median10": row.base,
            }
        )
        if i % 10 == 0:
            print(i, "attempted,", len(errors), "valid", flush=True)
    result = {
        "model": name,
        "candidate_sha256": report["sha256"],
        "attempted": len(p),
        "n": len(errors),
        "mae": pd.DataFrame(errors).mean().to_dict(),
    }
    print(result)
    (ROOT / "qwen.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--qwen",
        action="store_true",
        help="Benchmark a matched tuning subset on local Qwen 0.5B",
    )
    args = parser.parse_args()
    if args.qwen:
        compare_qwen()
    else:
        run()
