"""Export only fictional aliases and derived planning figures for the public web demo.

Run after the Windows public dashboard has prepared the development workspace:
python export_web.py
"""

import json
from pathlib import Path

from planproof.advisor import recovery
from planproof.agents import candidates, eligible
from planproof.decisions import replan
from planproof.discovery import enrich
from planproof.forecast_trial import dashboard_model
from planproof.identities import Directory
from planproof.pipeline import SAMPLES, setup
from planproof.simulation import assemble
from planproof.types import Assumptions


def main():
    root = Path("runs/competition")
    if (root / "final").exists():
        raise SystemExit("Use a separate development workspace.")
    data, _, day, models = setup(root, Path("data/pilot.csv"))
    model = dashboard_model(models[10])
    if model.get("version") != "v3":
        raise SystemExit("Prepare the public forecast before exporting.")
    frame = enrich(data, model["lock"])
    names = Directory(frame.creator.unique())
    public = {}
    for key, brief in [
        (
            "gaming",
            SAMPLES[1].model_copy(update={"topics": ["gaming", "headset", "esports"]}),
        ),
        ("beauty", SAMPLES[0]),
        ("snack", SAMPLES[2]),
    ]:
        pool = candidates(eligible(frame, day, brief), frame, day, brief, model)
        # All IDs below are positions in the exported demo, never channel IDs.
        ranks = {c.creator: i for i, c in enumerate(pool)}

        def pack(plan, ranks=ranks):
            stats = plan.stats
            return {
                "orders": [[ranks[c], k] for c, k in plan.chosen.posts.items()],
                "mean": round(stats.mean),
                "p10": round(stats.p10),
                "p90": round(stats.p90),
                "hits": sum(v >= 1000000 for v in stats.totals),
                "quantiles": [round(v) for v in sorted(stats.totals)[7::15]],
            }

        cards = [
            {
                "name": names.name(c.creator),
                "price": c.price,
                "topic": c.topic,
                "fit": round(c.fit, 2),
                "trend": round(c.trend, 3),
                "risk": round(c.audit.risk, 2),
                "flag": c.audit.flags[:3],
                "score": round(c.score, 2),
                "delivery": [round(e, 3) for e in c.delivery],
                "views": round(c.forecast.central),
                "low": round(c.forecast.low),
                "high": round(c.forecast.high),
                "action": c.decision.action,
            }
            for c in pool
        ]
        saved = {}
        revisions = {}
        for budget in [
            700000,
            600000,
            400000,
            1000000,
            500000,
            800000,
            560000,
            300000,
            200000,
            900000,
            1200000,
        ]:
            task = brief.model_copy(update={"budget": budget})
            try:
                plan = assemble(pool, day, task, model, Assumptions(shock=0.45), [])
            except ValueError:
                continue
            saved[str(budget)] = pack(plan)
            largest = max(
                plan.chosen.posts,
                key=lambda i: plan.chosen.posts[i] * pool[ranks[i]].price,
            )
            try:
                swap = recovery(plan, model, largest, swap=True)
                saved[str(budget)]["swap"] = [ranks[largest], pack(swap)]
                if budget == 700000:
                    revised = replan(
                        swap, swap.brief.model_copy(update={"budget": 600000}), model
                    )
                    revisions[f"600000-{ranks[largest]}"] = pack(revised)
            except ValueError:
                pass
            print(
                key,
                budget,
                len(pool),
                plan.chosen.spend,
                round(plan.stats.mean),
                flush=True,
            )
        public[key] = {
            "creators": cards,
            "plans": saved,
            "revisions": revisions,
            "topics": brief.topics,
            "avoid": brief.avoid,
        }
    raw = json.dumps(public, ensure_ascii=False, separators=(",", ":"))
    import re

    if re.search(
        r"\bP[0-9a-f]{12}\b|https?://|@|caption|followers|snapshot|user_id", raw
    ):
        raise ValueError("Unexpected private fields")
    path = Path("docs/forecasts.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(raw, encoding="utf8")


if __name__ == "__main__":
    main()
