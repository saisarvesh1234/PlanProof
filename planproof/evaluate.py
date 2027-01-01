import json
import math

import numpy as np
import pandas as pd

from .agents import audit, eligible, trend_test
from .data import history
from .intel import samples, score
from .optimizer import optimize
from .simulation import build
from .topics import CATALOG, RULE_ID
from .types import Assumptions


def paired(delta, seed=27):
    v = np.array([delta[c] for c in sorted(delta)])
    if not len(v):
        return None
    r = np.random.default_rng(seed)
    sims = np.array([r.choice(v, len(v)).sum() for _ in range(1000)])
    l, h = np.quantile(sims, [0.025, 0.975])
    return {
        "total": v.sum(),
        "lo": l,
        "hi": h,
        "verdict": "win" if l > 0 else "loss" if h < 0 else "inconclusive",
    }


def donor_bank(groups):
    return [
        (c, t, h.tail(5))
        for c, g in groups.items()
        for t, h in g.groupby("topic")
        if t != "other" and len(h) >= 5
    ]


def corrupt(groups, n, r, bank=None):
    if bank is None:
        bank = donor_bank(groups)
    result = groups.copy()
    labels = {}
    for j, c in enumerate(r.permutation(list(groups))[:n]):
        g = groups[c].copy()
        if j < round(0.3 * n):
            dates = g.date.to_numpy()
            starts = np.flatnonzero(np.diff(dates) < np.timedelta64(14, "D"))
            if not len(starts):
                continue
            start = dates[r.choice(starts)]
            g.loc[
                (g.date >= start) & (g.date < start + np.timedelta64(14, "D")), "views"
            ] *= 5
            label = "spike"
        elif j < round(0.6 * n):
            length = len(g) // 3
            i = r.integers(len(g) - length + 1)
            g = g.drop(g.index[i : i + length])
            label = "gap"
        else:
            known = set(g.topic)
            donors = [h for k, t, h in bank if k != c and t not in known]
            if not donors:
                continue
            donor = donors[r.integers(len(donors))]
            for col in ["caption", "topic", "views"]:
                g.loc[g.index[-5:], col] = donor[col].values
            label = "switch"
        result[c] = g
        labels[c] = label
    return result, labels


def reference(g):
    v = g.views.to_numpy()
    dates = g.date.to_numpy()
    ends = history(dates, g.date)
    ok = ends >= 10
    if ok.sum() < 2:
        return 0
    u = np.median(v[ends[ok, None] + np.arange(-10, 0)], axis=1)
    ratios = (v[ok] + 1) / (u + 1)
    return np.minimum(ratios[1:], ratios[:-1]).max()


def audit_test(x, seed):
    groups = {c: g for c, g in x.groupby("creator") if len(g) >= 15}
    if len(groups) < 50:
        return {"shortfall": 50 - len(groups)}
    counts = {
        a: {"spike": 0, "gap": 0, "switch": 0, "total": 0}
        for a in ("audit", "baseline", "planted")
    }
    bank = donor_bank(groups)
    for r in map(np.random.default_rng, np.random.SeedSequence(seed).spawn(20)):
        sample = {c: groups[c] for c in r.choice(list(groups), 50, replace=False)}
        altered, labels = corrupt(sample, 10, r, bank)
        for key, fn in [
            ("audit", lambda g: audit(g).risk),
            ("baseline", reference),
            ("planted", None),
        ]:
            found = (
                set(sorted(altered, key=lambda c: -fn(altered[c]))[:10])
                if fn
                else set(labels)
            )
            for c in found.intersection(labels):
                counts[key][labels[c]] += 1
                counts[key]["total"] += 1
    # Every draw ranks ten of fifty. Untampered rows in the top ten are false alarms.
    return counts


def realized(x, date, allocation, bad=()):
    future = x[(x.date >= date) & (x.date < date + pd.Timedelta(days=28))].sort_values(
        ["date", "post"]
    )
    return {
        c: 0 if c in bad else int(future[future.creator == c].views.head(n).sum())
        for c, n in allocation.posts.items()
    }


def comparison(a, b):
    return paired({c: a.get(c, 0) - b.get(c, 0) for c in set(a) | set(b)})


def predict_baseline(x, seen, unseen, llm, root, seed):
    out = []
    for name, p in [("seen", seen), ("unseen", unseen)]:
        for i, row in p.sample(min(len(p), 100), random_state=seed).iterrows():
            post = x.loc[i]
            prior = history(x[x.creator == row.creator], row.date).views.tail(10)
            prompt = json.dumps(
                {
                    "caption": post.caption,
                    "date": str(row.date.date()),
                    "previous": prior.tolist(),
                }
            )
            try:
                guess = llm.predict(prompt)
                if type(guess) != int or guess < 0:
                    raise ValueError("Invalid baseline forecast")
            except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
                with (root / "llm-failures.jsonl").open("a") as failures:
                    failures.write(
                        json.dumps(
                            {
                                "group": name,
                                "prompt": prompt,
                                "error": type(exc).__name__,
                            }
                        )
                        + "\n"
                    )
                continue
            out.append(
                {
                    "group": name,
                    "creator": row.creator,
                    "model": llm.model,
                    "prompt": prompt,
                    "answer": guess,
                    "error": abs(math.log1p(guess) - math.log1p(row.views)),
                    "intel": row.error,
                    "zero": row.base,
                }
            )
    (root / "llm-private.json").write_text(json.dumps(out))
    if not out:
        return {"n": 0, "shortfall": 200}
    f = pd.DataFrame(out)
    return {
        "n": len(f),
        "shortfall": 200 - len(f),
        "mae": f.error.mean(),
        "intel": f.intel.mean(),
        "zero": f.zero.mean(),
        "paired": paired((f.error - f.intel).groupby(f.creator).sum().to_dict()),
    }


def evaluate(x, start, models, b, root, final=False, llm=None):
    m = models[10]
    lock = m["lock"]
    seed = lock["seed"]
    unseen = set(lock["unseen"])
    report = {
        "stage": "final" if final else "tuning",
        "mode": lock["mode"],
        "brief": b.model_dump(),
        "topics": {
            "catalog": CATALOG,
            "keyword_sha256": RULE_ID,
            "eligibility": "3 posts in previous 28 days, at least 10 mature posts, 20% of last 20 mature posts matching any brief topic, excluded phrases veto",
        },
        "dates": {},
    }
    scored = {}
    for k in [10, 3] if final else [10]:
        p = samples(x, k)
        p = p[p.date >= start]
        for name, part in [
            ("seen", p[~p.creator.isin(unseen)]),
            ("unseen", p[p.creator.isin(unseen)]),
        ]:
            if (not final and name == "unseen") or (k == 3 and name == "seen"):
                continue
            metrics, rows = score(models[k], part)
            if not rows.empty:
                metrics["paired"] = paired(
                    (rows.base - rows.error).groupby(rows.creator).sum().to_dict()
                )
            report[name + str(k)] = metrics
            if k == 10:
                scored[name] = rows
    if final:
        report["sample_shortfalls"] = {
            n: max(0, 100 - len(p)) for n, p in scored.items()
        }
        report["llm"] = (
            predict_baseline(x, scored["seen"], scored["unseen"], llm, root, seed)
            if llm
            else "unavailable"
        )
    report["audit"] = audit_test(x, seed)
    totals = {}
    # Additional development diagnostic. Never alter the fixed official brief.
    constrained = {"budget": b.budget // 2, "dates": {}}
    smaller = (
        b.model_copy(update={"budget": constrained["budget"]})
        if b.budget >= 2
        else None
    )
    matched = {}
    hits = []
    for week in range(5):
        day = start + pd.Timedelta(weeks=week)
        trend = trend_test(x, day)
        hits.append(trend)
        groups = eligible(x, day, b)
        d = {"trend": trend, "eligible": len(groups)}
        report["dates"][str(day.date())] = d
        if not final and smaller:
            key_date = str(day.date())
            try:
                half = build(x, day, smaller, m, Assumptions(seed=seed), groups=groups)
                follower_plan = optimize(half.pool, smaller.budget, follow=True)
                ours = realized(x, day, half.chosen)
                theirs = realized(x, day, follower_plan)
                constrained["dates"][key_date] = {
                    "full": sum(ours.values()),
                    "followers": sum(theirs.values()),
                    "spend": half.chosen.spend,
                    "follower_spend": follower_plan.spend,
                }
                for c in set(ours) | set(theirs):
                    matched[c] = matched.get(c, 0) + ours.get(c, 0) - theirs.get(c, 0)
            except ValueError as error:
                constrained["dates"][key_date] = {"unavailable": str(error)}
        tampered, labels = corrupt(
            groups,
            round(len(groups) * 0.2),
            np.random.default_rng(seed + week),
            donor_bank(dict(list(history(x, day).groupby("creator")))),
        )
        d["altered_count"] = len(labels)
        for name, remove in [
            ("full", ""),
            ("baseline", "baseline"),
            ("no_intel", "intel"),
            ("no_trend", "trend"),
            ("no_audit", "audit"),
            ("altered", ""),
            ("altered_no_audit", "audit"),
        ]:
            dirty = name.startswith("altered")
            try:
                p = build(
                    x,
                    day,
                    b,
                    m,
                    Assumptions(seed=seed),
                    groups=tampered if dirty else groups,
                    remove=remove,
                )
                if {c.creator for c in p.pool} != set(groups):
                    raise RuntimeError("A comparison changed the eligible pool")
                allocations = {name: p.chosen}
                if name == "full":
                    allocations.update(
                        followers=optimize(p.pool, b.budget, follow=True),
                        original=p.original,
                        alternative=p.alternative,
                    )
                for key, allocation in allocations.items():
                    d.setdefault("purchases", {})[key] = {
                        "creators": len(allocation.posts),
                        "posts": sum(allocation.posts.values()),
                        "spend": allocation.spend,
                    }
                    if key == "followers":
                        d["identical_to_followers"] = allocation.posts == p.chosen.posts

                    results = realized(x, day, allocation, labels if dirty else ())
                    d[key] = sum(results.values())
                    running = totals.setdefault(key, {})
                    for c, v in results.items():
                        running[c] = running.get(c, 0) + v
            except ValueError as e:
                d[name] = str(e)
    if not final:
        constrained["paired"] = (
            paired(matched, seed)
            if all("full" in row for row in constrained["dates"].values())
            else None
        )
        report["half_budget"] = constrained
    report["trend_mean"] = {
        k: np.mean([t[k] for t in hits]) for k in ["hits", "previous", "random"]
    }
    report["totals"] = {k: sum(v.values()) for k, v in totals.items()}
    report["comparisons"] = {}
    for key, other in totals.items():
        anchor = "altered" if key.startswith("altered") else "full"
        if (
            key != anchor
            and anchor in totals
            and all(
                type(d.get(key)) == type(d.get(anchor)) == int
                for d in report["dates"].values()
            )
        ):
            report["comparisons"][anchor + " vs " + key] = comparison(
                totals[anchor], other
            )
    (root / ("scores.json" if final else "scores-v2.json")).write_text(
        json.dumps(report, indent=2, default=int)
    )
    return report
