"""Re-evaluate the five published tuning dates with the accepted dashboard model.
No training, model selection, reserved creators or official evaluation.
"""

import json
import os
from pathlib import Path

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"

import pandas as pd

from planproof.agents import eligible
from planproof.data import digest
from planproof.evaluate import realized
from planproof.forecast_trial import BASE, check_inputs, dashboard_model
from planproof.optimizer import optimize, validate
from planproof.pipeline import SAMPLES
from planproof.simulation import build
from planproof.types import Assumptions


def main():
    data, start, current = check_inputs()
    current["id"] = digest((BASE / "intel-v2.pkl").read_bytes())
    model = dashboard_model(current)
    if (
        model.get("version") != "v3"
        or model["id"] != json.loads(Path("evidence/result.json").read_text())["sha256"]
    ):
        raise ValueError("Expected the published accepted forecast")
    lock = model["lock"]
    end = pd.Timestamp(lock["test"])
    if data.date.max() >= end or data.creator.isin(lock["unseen"]).any():
        raise ValueError("Only development records are allowed")
    brief = SAMPLES[1]
    assumptions = Assumptions(seed=lock["seed"])
    dates = {}
    for week in range(5):
        date = start + pd.Timedelta(weeks=week)
        if date + pd.Timedelta(days=28) > end:
            raise ValueError("Outcome window exceeds development period")
        prior = data[data.date < date]
        groups = eligible(prior, date, brief)
        plans = {}
        for key, remove in [
            ("full", ""),
            ("optimizer_only", "baseline"),
            ("without_intel", "intel"),
            ("without_scout", "trend"),
            ("without_auditor", "audit"),
        ]:
            p = build(
                prior, date, brief, model, assumptions, groups=groups, remove=remove
            )
            if {c.creator for c in p.pool} != set(groups):
                raise ValueError("Mismatched creators")
            plans[key] = p.chosen
            if key == "full":
                pool = p.pool
                plans["followers"] = optimize(pool, brief.budget, follow=True)
        results = {}
        for key, plan in plans.items():
            validate(plan.posts, pool, brief.budget, brief=brief)
            results[key] = {
                "views": sum(realized(data, date, plan).values()),
                "spend": plan.spend,
                "posts": sum(plan.posts.values()),
                "creators": len(plan.posts),
                "changed_creators": sum(
                    plans["full"].posts.get(c) != plan.posts.get(c)
                    for c in set(plan.posts) | set(plans["full"].posts)
                ),
            }
        dates[date.date().isoformat()] = {"eligible": len(groups), "results": results}
        print(
            date.date(),
            len(groups),
            {k: v["views"] for k, v in results.items()},
            flush=True,
        )
    totals = {k: sum(d["results"][k]["views"] for d in dates.values()) for k in plans}
    print(totals)
    report = {
        "stage": "development replay",
        "forecast": model["id"],
        "cohort": "Original pilot, excluding reserved creators",
        "brief": brief.model_dump(),
        "assumptions": assumptions.model_dump(),
        "dates": dates,
        "totals": totals,
        "limits": "Overlapping 28-day windows. Later snapshots and simulated fees. Historical organic views cannot establish sponsored lift. Model selected on development data.",
    }
    Path("evidence/campaign-v3.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
