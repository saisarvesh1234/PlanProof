"""Explicit integration check. Requires optional loopback model."""

import json
from pathlib import Path

from planproof.llm import Local, models, respond
from planproof.pipeline import Assumptions, build, setup

available = models()
if not available:
    raise SystemExit(
        "No local model available. Start the model with run_demo.bat and retry."
    )
x, _, day, m = setup()
l = Local(available[0])
b = l.parse("Launch daily sunscreen for 10 lakh without medical claims")
print(b)
assert "sunscreen" in b.topics and "medical claims" in b.avoid and b.budget == 1000000
p = build(x, day, b, m[10], Assumptions(), l)
assert len(l.log) > 1
c = next(q.creator for q in p.pool if q.creator not in p.chosen.posts)
print(respond(p, f"Why did you reject {c}?", l))
new = respond(p, "Cut the budget to ₹6,00,000", l)
assert new.budget == 600000
q = build(x, day, new, m[10], Assumptions(), l)
assert q.chosen.spend <= 600000
print(q.chosen)
guess = l.predict(
    json.dumps(
        {
            "caption": "Synthetic tea review",
            "date": "2020-01-01",
            "previous": [100] * 10,
        }
    )
)
assert type(guess) == int and guess >= 0
print("Synthetic prediction interface returned a valid integer")
Path("runs/integration.json").write_text(json.dumps(l.log, indent=2))
