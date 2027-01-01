"""Export anonymous, derived development scenarios for the browser planner.

Run python export_web.py after preparing the public dashboard model.
Each binary contains little-endian float32 views in bank, creator, slot, trial
order. No post histories, raw channel identifiers or model weights are included.
"""

import json
import re
from hashlib import sha256
from pathlib import Path

import numpy as np

from planproof.agents import candidates, eligible
from planproof.discovery import enrich
from planproof.forecast_trial import dashboard_model
from planproof.identities import Directory
from planproof.pipeline import SAMPLES, setup
from planproof.simulation import Bank
from planproof.types import Assumptions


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
