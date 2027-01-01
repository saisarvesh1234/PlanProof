from pathlib import Path

from .data import digest, prepare
from .intel import fit, load
from .simulation import build
from .store import Store
from .types import Assumptions, Brief

SAMPLES = [
    Brief(
        goal="Launch daily sunscreen. Avoid medical claims.",
        topics=["sunscreen", "skincare", "beauty"],
        avoid=["medical claims"],
    ),
    Brief(
        goal="Promote a budget gaming headset without violent or adult content.",
        topics=["headset", "gaming", "audio"],
        avoid=["violent", "adult"],
    ),
    Brief(
        goal="Introduce a protein snack without extreme dieting.",
        topics=["protein", "snacks", "nutrition"],
        avoid=["extreme dieting"],
    ),
]


def setup(root=Path("runs/demo"), source=None, seed=27, mapping=None, train=False):
    x, tune, date, lock = prepare(root, source, seed, mapping)
    models = (
        fit(x, tune, root, lock)
        if train or not (root / "training-v2.json").exists()
        else load(root, lock)
    )
    models[10]["id"] = digest((root / "intel-v2.pkl").read_bytes())
    return x, tune, date, models


def demonstrate(root, x, date, m):
    from .llm import respond
    from .reports import pdf, scenarios, table

    db = Store(root / "example.sqlite")
    p = build(x, date, SAMPLES[0], m, Assumptions())
    db.save("Sunscreen", p)
    c = next(v.creator for v in p.pool if v.creator not in p.chosen.posts)
    print("Rejection", respond(p, "Why did you reject " + c + "?"))
    b = respond(p, "Cut the budget to ₹6,00,000")
    q = build(x, date, b, m, Assumptions())
    j = db.save("Sunscreen", q)
    db.approve(j)
    assert (
        db.get(j).approved
        and max(v.price * q.chosen.posts.get(v.creator, 0) for v in q.pool) <= 210000
    )
    for key, plan in [("initial", p), ("revised", db.get(j).plan)]:
        table(plan).to_csv(root / (key + ".csv"), index=False, encoding="utf-8-sig")
        scenarios(plan).to_csv(root / (key + "-scenarios.csv"), index=False)
        (root / (key + ".pdf")).write_bytes(pdf(plan))
        print(
            key,
            plan.chosen,
            plan.stats.model_dump(exclude={"totals", "downside", "expected"}),
            "repair",
            plan.accepted,
            "worst",
            plan.before.worst,
            plan.after.worst,
        )
