from hashlib import blake2b

import numpy as np

from .agents import candidates, eligible
from .optimizer import optimize, validate
from .types import Plan, Simulation


class Bank:
    def __init__(self, a, errors, stage):
        self.a = a
        self.errors = np.sort(errors)
        self.stage = stage
        self.cache = {}

    def rng(self, *keys):
        return np.random.default_rng(
            int.from_bytes(
                blake2b(
                    str((self.a.seed, self.stage, *keys)).encode(), digest_size=8
                ).digest(),
                "little",
            )
        )

    def slot(self, p, j):
        key = (p.creator, j)
        if key not in self.cache:
            a = self.a
            c = p.creator
            topic = self.rng("topic", p.topic).normal(size=a.n)
            common = self.rng("creator", c).normal(size=a.n)
            rng = self.rng("slot", c, j)
            z = rng.choice(self.errors, a.n)
            z = z / max(0.01, np.std(self.errors))
            sigma = np.log((p.forecast.high + 1) / (p.forecast.low + 1)) / 2.563
            noise = np.sqrt(a.dependence) * common + np.sqrt(1 - a.dependence) * z
            factor = np.exp(np.clip(a.shock * topic + sigma * noise, -4, 4))
            self.cache[key] = p.forecast.central * factor * (rng.random(a.n) >= a.miss)
        return self.cache[key]

    def simulate(self, pool, plan, target):
        rows = {}
        exposure = {}
        for p in sorted(pool, key=lambda p: p.creator):
            k = plan.posts.get(p.creator, 0)
            if k:
                rows[p.creator] = sum(self.slot(p, j) for j in range(k))
                exposure[p.topic] = exposure.get(p.topic, 0) + k * p.price
        totals = sum(rows.values())
        tail = totals.argsort()[: len(totals) // 10]
        return Simulation(
            mean=totals.mean(),
            median=np.median(totals),
            p10=np.quantile(totals, 0.1),
            p90=np.quantile(totals, 0.9),
            success=(totals >= target).mean(),
            worst=totals[tail].mean(),
            shortfall=np.maximum(0, target - totals).mean(),
            exposure=exposure,
            downside={c: r.mean() - r[tail].mean() for c, r in rows.items()},
            expected={c: r.mean() for c, r in rows.items()},
            totals=totals.tolist(),
        )


def better(a, b):
    return b.worst > a.worst and b.worst >= a.worst * 1.03 and b.mean >= a.mean * 0.95


def build(x, date, b, m, a, llm=None, groups=None, remove=""):
    pool = candidates(
        eligible(x, date, b) if groups is None else groups, x, date, b, m, remove, llm
    )
    return assemble(pool, date, b, m, a, llm.log.copy() if llm else [], remove)


def assemble(pool, date, b, m, a, usage, remove="", *, swap_from=None):
    def solve(risk):
        return optimize(pool, b.budget, risk, brief=b, swap_from=swap_from)

    original = solve(0)
    # Only the constrained solves preserve the other bookings during a swap.
    available = (
        [] if swap_from is not None else [p for p in pool if p.creator not in b.exclude]
    )
    errors = (
        m["errors"]
        if remove not in ("intel", "baseline")
        else np.random.default_rng(27).normal(size=5000)
    )
    dev = Bank(a, errors, "development")
    initial = dev.simulate(pool, original, b.target)
    alternatives = [solve(r) for r in (0.25, 0.55, 1)]
    # Explore adding an affordable slot as well as replacing one.
    for incoming in available:
        count = original.posts.get(incoming.creator, 0)
        if count and incoming.decision.action == "limit":
            continue
        if count < 3 and original.spend + incoming.price <= b.budget:
            try:
                alternatives.append(
                    validate(
                        {**original.posts, incoming.creator: count + 1},
                        pool,
                        b.budget,
                        brief=b,
                    )
                )
            except ValueError:
                continue
    # Try local exchanges using the same scenario rows. Preserve all hard limits.
    for outgoing in sorted(initial.downside, key=initial.downside.get, reverse=True)[
        :5
    ]:
        if outgoing in b.include and original.posts[outgoing] == 1:
            continue
        for incoming in available[:24]:
            c = incoming.creator
            if c == outgoing or (
                incoming.decision.action == "limit" and c in original.posts
            ):
                continue
            posts = original.posts.copy()
            posts[outgoing] -= 1
            if not posts[outgoing]:
                del posts[outgoing]
            posts[c] = posts.get(c, 0) + 1
            try:
                alternative = validate(posts, pool, b.budget, brief=b)
            except ValueError:
                continue
            alternatives.append(alternative)

    def quality(plan):
        s = dev.simulate(pool, plan, b.target)
        return s.worst if s.mean >= 0.95 * initial.mean else -1

    alt = max(
        [v for v in alternatives if v.posts != original.posts] or [original],
        key=quality,
    )
    check = Bank(a, errors, "confirmation")
    before, after = [check.simulate(pool, p, b.target) for p in (original, alt)]
    return Plan(
        brief=b,
        mode=m["lock"]["mode"],
        date=str(date.date()),
        model=m.get("id", "local"),
        pool=pool,
        original=original,
        alternative=alt,
        before=before,
        after=after,
        accepted=better(initial, dev.simulate(pool, alt, b.target))
        and better(before, after),
        assumptions=a,
        usage=usage,
    )
