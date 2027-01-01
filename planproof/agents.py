import math

import numpy as np
import pandas as pd

from .data import history, rate
from .intel import infer, matrix
from .topics import CATALOG, affinity, matches, subjects
from .types import Audit, Candidate, Decision, Prediction


def trends(x, date):
    # Only prior publication dates and captions enter the forecast.
    hist = x[(x.date >= date - pd.Timedelta(days=56)) & (x.date < date)]
    weekly = (
        pd.DataFrame(
            {"week": ((date - hist.date).dt.days - 1) // 7, "label": subjects(hist)}
        )
        .explode("label")
        .dropna()
        .reset_index(drop=True)
    )
    bins = pd.crosstab(weekly.label, weekly.week).reindex(
        index=CATALOG, columns=range(8), fill_value=0
    )
    recent = bins.iloc[:, :4].sum(axis=1)
    past = bins.iloc[:, 4:].sum(axis=1)
    # Shrink short spikes toward the 8 week weekly mean
    forecast = 0.55 * recent + 0.25 * past + 0.2 * bins.iloc[:, :2].sum(axis=1) * 2
    return pd.DataFrame(
        {
            "projected": (forecast + 5) / (recent + 5),
            "previous": (recent + 5) / (past + 5),
            "recent": recent,
        }
    )[recent + past >= 10]


def trend_test(x, date):
    t = trends(x, date)
    later = x[(x.date >= date) & (x.date < date + pd.Timedelta(days=28))]
    future = subjects(later).explode().value_counts()
    t["actual"] = (future.reindex(t.index, fill_value=0) + 5) / (t.recent + 5)

    def top(c, n):
        return (
            t.sort_index()
            .sort_values(c, ascending=False, kind="stable")
            .head(n)
            .index.tolist()
        )

    leaders = top("actual", math.ceil(len(t) * 0.2))
    projected = top("projected", 10)
    previous = top("previous", 10)
    truth = set(leaders)
    return {
        "fixed_topics": len(CATALOG),
        "eligible": len(t),
        "top10": projected,
        "previous10": previous,
        "fastest": leaders,
        "hits": len(truth.intersection(projected)),
        "previous": len(truth.intersection(previous)),
        # Page 14 defines the random score explicitly, even for rounded fifths.
        "random": 2,
        "shortfall": max(0, 10 - len(t)),
    }


def burst_strength(g, v):
    """Scan two-week runs against a local, out-of-window reference."""
    if len(v) < 8:
        return 0.0
    days = g.date.to_numpy().astype("datetime64[D]").astype(int)
    starts = np.flatnonzero(np.r_[True, np.diff(days) > 0])
    ends = np.searchsorted(days, days[starts] + 14)
    keep = (ends - starts >= 2) & (ends - starts <= len(v) - 6)
    starts, ends = starts[keep], ends[keep]
    if not len(starts):
        return 0.0
    # Clipped log results keep a single extreme video from driving the scan.
    center = np.median(v)
    spread = max(0.35, np.median(abs(v - center)) * 1.4826)
    sums = np.r_[0.0, np.cumsum(np.clip(v - center, -3 * spread, 3 * spread))]
    left, right = np.maximum(0, starts - 16), np.minimum(len(v), ends + 16)
    n = ends - starts
    outside = right - left - n
    diff = sums[ends] - sums[starts]
    lift = diff / n - (sums[right] - sums[left] - diff) / outside
    signal = lift / (spread * np.sqrt(1 / n + 1 / outside))
    # Account for the number of potential windows in a long history.
    return float(max(0, signal.max() - np.sqrt(2 * np.log(len(signal)))))


def local_spike(g):
    """Paired, nearby log surprises against a rolling median of earlier posts."""
    v = np.log1p(g.views.to_numpy())
    if len(v) < 12:
        return 0.0
    windows = np.lib.stride_tricks.sliding_window_view(v, 12)
    ref = windows[:, :10]
    center = np.median(ref, axis=1)
    spread = np.median(np.abs(ref - center[:, None]), axis=1) * 1.4826
    z = (windows[:, 10:].min(axis=1) - center) / np.maximum(
        0.55, 0.5 * spread + 0.5 * np.std(np.diff(v)) / np.sqrt(2)
    )
    close = np.diff(g.date.to_numpy()).astype("timedelta64[D]").astype(int)[10:] < 14
    return float(max(0, np.max(z[close], initial=0) - 0.35 * np.log(len(v))))


def audit(g):
    v = np.log1p(g.views.to_numpy())
    burst = burst_strength(g, v)
    mid = np.median(v)
    mad = max(0.23, 1.4826 * np.median(abs(v - mid)))
    pair = np.minimum(v[1:], v[:-1])
    spike = float((pair.max() - mid) / mad) if len(pair) else 0
    gaps = np.diff(g.date.to_numpy()) / np.timedelta64(1, "D")
    gap = int(max(gaps, default=0))
    ratio = gap / max(1, np.median(gaps)) if len(gaps) else 0
    drift = (
        float((~g.topic.tail(5).isin(g.topic.iloc[:-5])).mean()) if len(g) > 5 else 0
    )
    flags = [
        name
        for name, b in [
            ("paired spike", spike > 2),
            ("sustained surge", burst > 1.5),
            ("long gap", ratio > 8),
            ("topic shift", drift >= 0.6),
        ]
        if b
    ]
    gap_signal = gap / max(1, (g.date.iloc[-1] - g.date.iloc[0]).days)
    # A hiatus is more suspicious when both neighboring periods were busy.
    cadence_signal = 0.0
    if gap:
        peak = int(np.argmax(gaps))
        left = gaps[max(0, peak - 8) : peak]
        right = gaps[peak + 1 : peak + 9]
        if len(left) and len(right):
            local = max(1, left.mean(), right.mean())
            cadence_signal = np.log1p(gap / local) / 2
    gap_risk = 1 - np.exp(-(4 * gap_signal + cadence_signal) / 2)
    risk = max(1 - np.exp(-burst), gap_risk, drift)
    return Audit(
        surge=window_lift(g),
        burst=burst,
        risk=risk,
        spike=spike,
        gap=gap,
        drift=drift,
        flags=flags,
    )


def eligible(x, date, b):
    h = history(x, date, False)
    active = set(
        h[h.date >= date - pd.Timedelta(days=28)]
        .creator.value_counts()
        .loc[lambda s: s >= 3]
        .index
    )
    permitted = history(x, date)
    permitted = permitted[permitted.creator.isin(active)]
    recent = permitted.groupby("creator").tail(20)
    counts = matches(recent, b.topics).groupby(recent.creator).agg(["size", "mean"])
    good = counts[(counts["size"] >= 10) & (counts["mean"] >= 0.2)].index
    out = {}
    phrases = [word.strip().casefold() for word in b.avoid if word.strip()]
    for c, g in permitted[permitted.creator.isin(good)].groupby("creator"):
        captions = (caption.casefold() for caption in g.caption.tail(20))
        if not phrases or not any(
            phrase in caption for caption in captions for phrase in phrases
        ):
            out[c] = g
    return out


def utility(y, lo, risk, growth, fit):
    return (
        (0.7 * y + 0.3 * lo)
        * (1 - 0.45 * risk)
        * (1 + 0.35 * (np.clip(growth, 0.5, 1.5) - 1))
        * (0.9 + 0.1 * fit)
    )


def candidates(groups, x, date, b, m, remove="", llm=None):
    if not groups:
        raise ValueError(
            "No eligible histories. Broaden topics or move the planning date."
        )
    scout = remove not in ("trend", "baseline")
    auditor = remove not in ("audit", "baseline")
    t = trends(x, date).projected.to_dict() if scout else {}
    # A simulated deletion can shorten an already eligible history.
    info = [
        matrix(g, date, min(10, len(g)), context=m.get("context", False))
        for g in groups.values()
    ]
    pred = (
        infer(m, np.vstack([a[1] for a in info]))
        if remove not in ("intel", "baseline")
        else np.tile([0, *m["base"]], (len(info), 1))
    )
    reviews_left = getattr(llm, "max_resolutions", None)
    pool = []
    for (c, g), (u, _), ys in zip(groups.items(), info, pred):
        central, lo, hi = np.maximum(0, (1 + u[0]) * np.exp(ys) - 1)
        topic, share = affinity(g, b.topics)
        fit = share if auditor else 1.0
        a = audit(g) if auditor else Audit(risk=0, spike=0, gap=0, drift=0, flags=[])
        growth = mixed_growth(g, t)
        conflict = a.risk > 0.35 and (growth > 1 or central > u[0])
        evidence = (
            [c + "/intel"]
            + ([c + "/audit"] if auditor else [])
            + ([c + "/trend"] if scout else [])
        )
        decision = Decision(
            action="discount" if conflict else "balance",
            evidence=evidence,
            reason="Reliability concerns temper upside"
            if conflict
            else "Weight downside and available evidence",
        )
        if conflict and llm and not remove and reviews_left == 0:
            decision.reason = "Rule-based discount after the local review limit"
        elif conflict and llm and not remove:
            if reviews_left is not None:
                reviews_left -= 1
            try:
                decision = llm.resolve(
                    c, a, growth, central / u[0] if u[0] else 1, evidence
                )
            except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
                # Preserve the deterministic discount, with a visible audit record.
                decision.reason = (
                    "Local decision unavailable. Applied reliability discount."
                )
                llm.log.append(
                    {
                        "provider": "local",
                        "model": llm.model,
                        "creator": c,
                        "fallback": "discount",
                        "error": type(error).__name__,
                    }
                )
        score = (
            utility(central, lo, a.risk, growth, fit)
            * ({"discount": 0.8, "balance": 1, "limit": 0.65}[decision.action])
        )
        n = int(g.followers.iloc[-1])
        # Four complete 28-day windows ending at the permitted results cutoff.
        age = (date - g.date).dt.days.to_numpy() - 7
        counts = np.bincount(age[(age >= 0) & (age < 112)] // 28, minlength=4)
        delivery = tuple((np.sum(counts >= i) + 2) / 6 for i in (1, 2, 3))
        pool.append(
            Candidate(
                creator=c,
                followers=n,
                price=rate(n),
                topic=topic,
                fit=fit,
                trend=growth,
                forecast=Prediction(
                    usual=u[0],
                    central=central,
                    low=min(lo, central),
                    high=max(hi, central),
                ),
                audit=a,
                decision=decision,
                score=score,
                delivery=delivery,
            )
        )
    return sorted(pool, key=lambda p: -p.score / p.price)


def window_lift(g):
    """Peak standardised two-week rise relative to the surrounding posts."""
    v = np.log1p(g.views.to_numpy())
    d = g.date.to_numpy().astype("datetime64[D]").astype(int)
    a = np.flatnonzero(np.r_[True, np.diff(d) > 0])
    b = np.searchsorted(d, d[a] + 14)
    ok = (b - a >= 2) & (b - a <= len(v) - 6)
    if not ok.any():
        return 0.0
    a, b = a[ok], b[ok]
    l, r = np.maximum(0, a - 20), np.minimum(len(v), b + 20)
    n = b - a
    k = r - l - n
    y = v - np.median(v)
    dev = max(0.45, np.median(abs(np.diff(y))) * 1.048)
    z = np.r_[0, np.cumsum(np.clip(y / dev, -4, 4))]
    inside = z[b] - z[a]
    effect = inside / n - (z[r] - z[l] - inside) / k
    stat = effect / np.sqrt(1 / n + 1 / k)
    return max(0, float(stat.max() - np.sqrt(2 * np.log(len(n)))))


def review_order(records, *, spikes=False):
    """Order for human inspection. Neither ordering changes allocation scores."""
    return sorted(
        records, key=lambda c: -(records[c].surge if spikes else records[c].risk)
    )


def mixed_growth(g, projected):
    """One vote per mature post split across distinct subjects, neutral for gaps."""
    if not projected or g.empty:
        return 1.0
    rows = subjects(g.tail(20))
    return sum(
        sum(projected.get(t, 1.0) for t in tags) / len(tags) if tags else 1.0
        for tags in rows
    ) / len(rows)
