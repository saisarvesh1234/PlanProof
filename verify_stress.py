"""Offline stress checks on synthetic data. All histories live in a temporary folder."""

import io
import itertools
import random
import tempfile
import time
import traceback
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as Obj

import numpy as np
from pypdf import PdfReader

from planproof.data import rate
from planproof.decisions import edit
from planproof.optimizer import optimize, validate
from planproof.pipeline import SAMPLES, Assumptions, build, setup
from planproof.reports import pdf, scenarios, table
from planproof.store import Store
from planproof.types import Brief


def check_allocations():
    """Enumerate minimum-size bookings to test feasibility independently of the solver."""
    r = random.Random(2026)
    stats = Counter()
    for i in range(1200):
        pool = []
        for j in range(r.randint(4, 10)):
            n = r.choice(
                [5, 9999, 10000, 49999, 50000, 220000, 250000, 1000000, 1100000]
            )
            pool.append(
                Obj(
                    creator=str(j),
                    price=rate(n),
                    followers=n,
                    score=r.randint(1, 40),
                    topic=str(j % 3),
                    delivery=[1] * 3,
                    decision=Obj(action="balance"),
                    forecast=Obj(central=1, low=0.9),
                )
            )
        ids = [c.creator for c in pool]
        r.shuffle(ids)
        b = Brief(
            goal="gaming",
            topics=["gaming"],
            include=ids[: r.randint(0, 5)],
            exclude=ids[-1:] if i % 5 == 0 else [],
            limit_popular=i % 2 == 0,
            budget=r.choice(
                [20000, 50000, 120000, 200000, 345000, 600000, 875000, 1500000, 2000000]
            ),
        )

        def feasible(combo, b=b):
            ids = {p.creator for p in combo}
            return (
                set(b.include) <= ids
                and not (set(b.exclude) & ids)
                and sum(p.price for p in combo) <= b.budget
                and max(p.price for p in combo) * 100 <= 35 * b.budget
                and sum(p.followers >= 1000000 for p in combo) <= 2
                and (
                    not b.limit_popular or sum(p.followers >= 50000 for p in combo) <= 1
                )
            )

        possible = any(
            feasible(t) for t in itertools.combinations(pool, max(4, len(b.include)))
        )
        for follow in (True, False):
            try:
                a = optimize(pool, b.budget, brief=b, follow=follow)
            except ValueError as e:
                if possible:
                    raise AssertionError(
                        f"Feasible case {i} rejected with follow={follow}"
                    ) from e
                stats["missed" if possible else "correct infeasible"] += 1
            else:
                good = (
                    possible
                    and feasible([p for p in pool if p.creator in a.posts])
                    and validate(a.posts, pool, b.budget, brief=b) == a
                )
                stats["valid" if good else "invalid"] += 1
    print(stats)
    assert stats["invalid"] == stats["missed"] == 0


def check_campaigns():
    """Exercise the complete campaign workflow, including delivery extremes."""
    start = time.perf_counter()
    results = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        x, _, day, models = setup(root)
        m = models[10]
        db = Store(root / "stress.sqlite")

        for i in range(108):
            b = edit(
                SAMPLES[i % 3],
                budget=[400000, 700000, 1000000, 1800000][i // 3 % 4],
                strategy=["Growth", "Conservative", "Balanced"][i // 12 % 3],
                prefer_small=bool(i % 2),
                limit_popular=i // 36 == 1,
                exclusive_video=i % 4 == 0,
            )
            a = Assumptions(
                miss=[0, 0.07, 0.25, 1][(i + i // 12) % 4],
                shock=[0, 0.5, 1][(i + i // 3) % 3],
                dependence=[0, 0.5, 1][(i + i // 6) % 3],
                seed=i,
            )
            try:
                p = build(x, day, b, m, a)
                for alloc in [p.original, p.alternative, p.chosen]:
                    assert validate(alloc.posts, p.pool, b.budget, brief=b) == alloc
                assert (
                    p.stats.worst
                    <= p.stats.p10 + 1e-6
                    <= p.stats.median + 1e-6
                    <= p.stats.p90 + 1e-6
                )
                if a.miss == 1:
                    assert max(p.stats.totals) == 0 and p.stats.success == 0
                assert abs(np.mean(p.stats.totals) - p.stats.mean) < 1e-6
                k = db.save(str(i), p)
                assert db.get(k).plan == p
                db.approve(k)
                assert db.get(k).approved
                assert (
                    table(p).spend_INR.sum() == p.chosen.spend
                    and len(scenarios(p)) == a.n
                )
                if i % 6 == 0:
                    assert len(PdfReader(io.BytesIO(pdf(p))).pages) > 0
                    results["pdf"] += 1
                results["passed"] += 1
            except (AssertionError, ValueError, RuntimeError, OSError):
                if results["failed"] < 3:
                    traceback.print_exc(limit=4)
                results["failed"] += 1
            if i % 18 == 17:
                print(
                    i + 1, results, "elapsed s", round(time.perf_counter() - start, 2)
                )
    print(results)
    assert results["passed"] == 108


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so that assertions are enabled.")
    check_allocations()
    check_campaigns()
