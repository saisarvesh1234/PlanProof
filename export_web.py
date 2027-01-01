"""Export anonymous, derived development scenarios for the browser planner.

Run python export_web.py after preparing the public dashboard model.
Each binary contains little-endian float32 views in bank, creator, slot, trial
order. No post histories, raw channel identifiers or model weights are included.
"""

import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np

from planproof.agents import candidates, eligible
from planproof.data import TOPICS
from planproof.discovery import WORDS, enrich
from planproof.forecast_trial import dashboard_model
from planproof.identities import Directory
from planproof.pipeline import SAMPLES, setup
from planproof.products import PHRASES
from planproof.simulation import Bank
from planproof.topics import subjects
from planproof.types import Assumptions, Brief

FILTERS = (
    "adult",
    "violent",
    "violence",
    "gambling",
    "betting",
    "alcohol",
    "politics",
    "political",
    "medical claims",
    "extreme dieting",
    "tobacco",
    "smoking",
    "drugs",
    "crypto",
    "horror",
    "weapons",
    "blood",
    "controversy",
    "sponsored",
    "giveaway",
    "weight loss",
    "casino",
    "nudity",
    "guns",
)


def catalog(frame, day, model, names, assumptions, output):
    brief = Brief(goal="General product discovery", topics=TOPICS)
    groups = eligible(frame, day, brief)
    pool = candidates(groups, frame, day, brief, model)
    # Partition by most frequent subject so a visitor only loads the blocks
    # that contain candidates for the selected categories.
    pool.sort(key=lambda c: c.topic)
    cards = []
    blocks = []
    for start in range(0, len(pool), 60):
        batch = pool[start : start + 60]
        block = scenarios(batch, model["errors"], assumptions)
        path = f"cohort-{len(blocks)}.bin"
        (output / path).write_bytes(block)
        blocks.append(
            {
                "path": path,
                "size": len(batch),
                "version": sha256(block).hexdigest()[:12],
            }
        )
        for offset, c in enumerate(batch):
            recent = groups[c.creator].tail(20)
            mixes = Counter(
                tuple(sorted(set(s).intersection(TOPICS))) for s in subjects(recent)
            )
            labels = [[list(tags), count] for tags, count in mixes.items() if tags]
            titles = recent.caption.str.casefold().tolist()
            cards.append(
                {
                    "name": names.name(c.creator),
                    "price": c.price,
                    "topic": c.topic,
                    "risk": round(c.audit.risk, 2),
                    "flag": c.audit.flags[:3],
                    "base": c.score / (0.9 + 0.1 * c.fit),
                    "delivery": list(c.delivery),
                    "views": c.forecast.central,
                    "low": c.forecast.low,
                    "action": c.decision.action,
                    "labels": labels,
                    "sample": len(recent),
                    "blocked": [
                        f for f in FILTERS if any(f in title for title in titles)
                    ],
                    "block": len(blocks) - 1,
                    "offset": offset,
                }
            )
    package = {
        "creators": cards,
        "blocks": blocks,
        "trials": assumptions.n,
        "terms": {**WORDS, **PHRASES},
        "topics": TOPICS,
        "filters": FILTERS,
    }
    raw = json.dumps(
        package, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    if re.search(
        r"\bP[0-9a-f]{12}\b|https?://|@|caption|followers|snapshot|user_id", raw
    ):
        raise ValueError("Unexpected private fields")
    (output / "catalog.json").write_text(raw, encoding="utf8")
    print("Products", len(cards), len(blocks))


def scenarios(pool, errors, assumptions):
    rows = []
    for phase in ("development", "confirmation"):
        bank = Bank(assumptions, errors, phase)
        for c in pool:
            for slot in range(3):
                rows.append(bank.slot(c, slot))
    views = np.asarray(rows, dtype="<f4")
    if not np.isfinite(views).all() or np.any(views < 0):
        raise ValueError("Invalid simulation output")
    return views.tobytes()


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
    assumptions = Assumptions(shock=0.45)
    public = {}
    output = Path("docs")
    output.mkdir(exist_ok=True)
    catalog(frame, day, model, names, assumptions, output)
    for key, brief in [
        (
            "gaming",
            SAMPLES[1].model_copy(update={"topics": ["gaming", "headset", "esports"]}),
        ),
        ("beauty", SAMPLES[0]),
        ("snack", SAMPLES[2]),
    ]:
        pool = candidates(eligible(frame, day, brief), frame, day, brief, model)
        cards = [
            {
                "name": names.name(c.creator),
                "price": c.price,
                "topic": c.topic,
                "fit": round(c.fit, 2),
                "risk": round(c.audit.risk, 2),
                "flag": c.audit.flags[:3],
                "score": c.score,
                "delivery": list(c.delivery),
                "views": c.forecast.central,
                "low": c.forecast.low,
                "action": c.decision.action,
            }
            for c in pool
        ]
        block = scenarios(pool, model["errors"], assumptions)
        (output / f"{key}.bin").write_bytes(block)
        public[key] = {
            "creators": cards,
            "topics": brief.topics,
            "avoid": brief.avoid,
            "trials": assumptions.n,
            "version": sha256(block).hexdigest()[:12],
        }
        print(key, len(pool), len(block), flush=True)
    raw = json.dumps(public, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    if re.search(
        r"\bP[0-9a-f]{12}\b|https?://|@|caption|followers|snapshot|user_id", raw
    ):
        raise ValueError("Unexpected private fields")
    (output / "forecasts.json").write_text(raw, encoding="utf8")


if __name__ == "__main__":
    main()
