"""Reproduce the 120-campaign development replay from the project root."""

import logging
import os

for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from planproof.data import rate
from planproof.evaluate import realized
from planproof.optimizer import optimize
from planproof.pipeline import SAMPLES, setup
from planproof.reports import pdf, table
from planproof.simulation import better, build
from planproof.types import Assumptions, Brief

BRIEFS = SAMPLES + [
    Brief(goal="Promote a hiking holiday", topics=["travel", "hiking", "adventure"]),
    Brief(
        goal="Launch a summer clothing collection",
        topics=["fashion", "shoes", "styling"],
    ),
    Brief(
        goal="Promote a financial literacy course",
        topics=["finance", "savings", "education"],
    ),
]
NAMES = ["Sunscreen", "Headset", "Protein snack", "Travel", "Fashion", "Finance"]
BUDGETS = [250000, 500000, 750000, 1000000]
PROFILES = [
    ("Standard", 0.07, 0.32, 0.5),
    ("Miss risk", 0.18, 0.32, 0.5),
    ("Topic shock", 0.07, 0.60, 0.5),
    ("Repeat risk", 0.07, 0.32, 0.85),
    ("Combined", 0.18, 0.60, 0.85),
]
OUT = Path("runs/campaigns-120")


def init(frame, start, model):
    global x, first, m
    x, first, m = frame, start, model


def run(job):
    i, j, k = job
    day = first + pd.Timedelta(weeks=k)
    num = 1 + i * 20 + j * 5 + k
    budget = BUDGETS[j]
    b = BRIEFS[i].model_copy(update={"budget": budget, "target": budget})
    profile, miss, shock, dep = PROFILES[(i + j + k) % 5]
    a = Assumptions(miss=miss, shock=shock, dependence=dep, seed=27 + num)
    row = {
        "id": f"C{num:03}",
        "category": NAMES[i],
        "goal": b.goal,
        "topics": "|".join(b.topics),
        "avoid": "|".join(b.avoid),
        "date": str(day.date()),
        "budget": budget,
        "target": b.target,
        "profile": profile,
        "miss": miss,
        "shock": shock,
        "dependence": dep,
        "seed": a.seed,
        "trials": a.n,
    }
    try:
        p = build(x, day, b, m, a)
        pool = {c.creator: c for c in p.pool}
        follower = optimize(p.pool, budget, follow=True)
        for label, allocation in [
            ("original", p.original),
            ("candidate", p.alternative),
            ("followers", follower),
        ]:
            posts = allocation.posts
            costs = {c: rate(pool[c].followers) * n for c, n in posts.items()}
            checks = {
                "min_creators": len(posts) >= 4,
                "post_count": all(
                    type(n) is int and 1 <= n <= 3 for n in posts.values()
                ),
                "mega": sum(pool[c].followers >= 1000000 for c in posts) <= 2,
                "cap": max(costs.values()) * 100 <= 35 * budget,
                "budget": sum(costs.values()) == allocation.spend <= budget,
            }
            for key, ok in checks.items():
                if not ok:
                    raise ValueError(f"{label} failed {key}")
        z = p.stats
        totals = np.array(z.totals)
        if len(totals) != a.n or not np.isfinite(totals).all() or totals.min() < 0:
            raise ValueError("Scenario values")
        if not np.isclose(z.success, (totals >= b.target).mean()) or not np.isclose(
            z.mean, totals.mean()
        ):
            raise ValueError("Scenario summary")
        if p.accepted and not better(p.before, p.after):
            raise ValueError("Repair threshold")
        alloc = table(p)
        if alloc.spend_INR.sum() != p.chosen.spend:
            raise ValueError("Allocation export")
        plan_views = sum(realized(x, day, p.chosen).values())
        follower_views = sum(realized(x, day, follower).values())
        document = pdf(p)
        if not document.startswith(b"%PDF"):
            raise ValueError("PDF export")
        row.update(
            status="PASS",
            eligible=len(pool),
            creators=len(p.chosen.posts),
            posts=sum(p.chosen.posts.values()),
            spend=p.chosen.spend,
            unused=budget - p.chosen.spend,
            max_share=max(
                pool[c].price * n / budget for c, n in p.chosen.posts.items()
            ),
            repair=p.accepted,
            mean=round(z.mean),
            p10=round(z.p10),
            p90=round(z.p90),
            worst_tenth=round(z.worst),
            target_probability=round(z.success, 5),
            replay=plan_views,
            target_met=plan_views >= b.target,
            followers=follower_views,
            follower_spend=follower.spend,
            delta=plan_views - follower_views,
            original_replay=sum(realized(x, day, p.original).values()),
            error="",
        )
        alloc.insert(0, "campaign", row["id"])
        return row, alloc, document
    except Exception as exc:
        logging.getLogger(__name__).exception("Campaign %s failed", row["id"])
        row.update(status="FAIL", error=f"{type(exc).__name__}: {exc}")
        return row, None, None


if __name__ == "__main__":
    x, t, end, models = setup()
    if t + pd.Timedelta(days=56) > end:
        raise RuntimeError("Incomplete development period")
    OUT.mkdir(exist_ok=True, parents=True)
    jobs = [(i, j, k) for i in range(6) for j in range(4) for k in range(5)]
    rows, allocs = [], []
    (OUT / "model.txt").write_text(models[10]["id"])
    with (
        ProcessPoolExecutor(
            3, initializer=init, initargs=(x, t, models[10])
        ) as workers,
        zipfile.ZipFile(
            OUT / "campaign-pdfs.zip", "w", zipfile.ZIP_DEFLATED
        ) as archive,
    ):
        for row, alloc, doc in workers.map(run, jobs):
            rows.append(row)
            if doc:
                archive.writestr(row["id"] + ".pdf", doc)
                allocs.append(alloc)
            else:
                print(row["id"], row["error"], flush=True)
            if len(rows) % 10 == 0:
                pd.DataFrame(rows).to_csv(OUT / "campaigns.csv", index=False)
                print(len(rows), "processed", len(allocs), "passed", flush=True)
    if allocs:
        pd.concat(allocs).to_csv(OUT / "allocations.csv", index=False)
    print(pd.DataFrame(rows).status.value_counts())
    if len(allocs) != len(jobs):
        raise SystemExit("Some campaigns failed. Review the errors in campaigns.csv.")
