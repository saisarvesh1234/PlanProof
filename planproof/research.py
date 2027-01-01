"""Unsealed development diagnostics. Never open future test outcomes."""

import json

import numpy as np
import pandas as pd

from .agents import audit, candidates, eligible, review_order
from .benchmark import OUT, development
from .decisions import outcome
from .discovery import FAMILIES, enrich
from .evaluate import audit_test, corrupt, donor_bank, paired
from .simulation import assemble
from .types import Assumptions, Brief


def specialist(x, seed):
    groups = {c: g for c, g in x.groupby("creator") if len(g) >= 15}
    bank = donor_bank(groups)
    found = {"spike": 0, "gap": 0, "switch": 0}
    for rng in map(np.random.default_rng, np.random.SeedSequence(seed).spawn(20)):
        sample = {c: groups[c] for c in rng.choice(list(groups), 50, replace=False)}
        altered, labels = corrupt(sample, 10, rng, bank)
        records = {c: audit(g) for c, g in altered.items()}
        for c in review_order(records, spikes=True)[:10]:
            if c in labels:
                found[labels[c]] += 1
    found["total"] = sum(found.values())
    return found


def diagnostics(x):
    tests = {}
    for seed in [27, 97, 143]:
        result = audit_test(x, seed)
        if "shortfall" in result:
            raise ValueError("Need 50 eligible histories for this experiment")
        result["spike_review"] = specialist(x, seed)
        for name in ["audit", "baseline", "spike_review"]:
            result[name]["false_alarms"] = 200 - result[name]["total"]
            result[name]["false_positive_rate"] = result[name]["false_alarms"] / (
                1000 - result["planted"]["total"]
            )
        tests[str(seed)] = result
    (OUT / "warnings.json").write_text(json.dumps(tests, indent=2))
    print(tests)


def replays(x, start, m):
    rows = []
    deltas = {}
    for day in [start, start + pd.Timedelta(days=28)]:
        for topics in FAMILIES:
            b = Brief(goal="Test " + topics[0], topics=topics)
            groups = eligible(x, day, b)
            pool = candidates(groups, x, day, b, m) if len(groups) >= 4 else []
            print(day.date(), topics[0], len(groups), flush=True)
            for budget in [100000, 250000, 500000, 1000000]:
                row = {
                    "date": str(day.date()),
                    "brief": topics[0],
                    "budget": budget,
                    "eligible": len(groups),
                }
                rows.append(row)
                if not pool:
                    row["error"] = "Fewer than four eligible creators"
                    continue
                try:
                    p = assemble(
                        pool,
                        day,
                        b.model_copy(update={"budget": budget}),
                        m,
                        Assumptions(),
                        [],
                    )
                    ours, other, spent = outcome(x, p)
                except ValueError as exc:
                    row["error"] = str(exc)
                    continue
                row.update(
                    views=sum(ours.values()),
                    followers=sum(other.values()),
                    spend=p.chosen.spend,
                    comparison_spend=spent,
                    delta=sum(ours.values()) - sum(other.values()),
                    mean=p.stats.mean,
                    p10=p.stats.p10,
                )
                for k in ["all", str(budget)]:
                    bank = deltas.setdefault(k, {})
                    for c in set(ours) | set(other):
                        bank[c] = bank.get(c, 0) + ours.get(c, 0) - other.get(c, 0)
    summary = {}
    for k, bank in deltas.items():
        part = [
            r for r in rows if "delta" in r and (k == "all" or str(r["budget"]) == k)
        ]
        d = pd.DataFrame(part)
        summary[k] = {
            "count": len(part),
            "wins": int((d.delta > 0).sum()),
            "ties": int((d.delta == 0).sum()),
            "losses": int((d.delta < 0).sum()),
            "median_delta": float(d.delta.median()),
            "creator_bootstrap": paired(bank),
        }
    report = {
        "scope": "Development only. Two disjoint 28-day windows. Reused dates and creators across briefs and budgets. Prices simulated, views observed snapshots. Bootstrap groups by creator.",
        "creators": x.creator.nunique(),
        "posts": len(x),
        "summary": summary,
        "replays": rows,
    }
    (OUT / "replays.json").write_text(json.dumps(report, default=int, indent=2))
    print(summary)


if __name__ == "__main__":
    import sys

    OUT.mkdir(parents=True, exist_ok=True)
    x, start, m = development()
    if "--replays" not in sys.argv:
        diagnostics(x)
    if "--audit" not in sys.argv:
        replays(enrich(x, m["lock"]), start, m)
