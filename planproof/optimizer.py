import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix

from .types import POPULAR_RULE, POPULAR_THRESHOLD, Allocation


def validate(posts, pool, budget, *, brief=None):
    prices = {p.creator: p.price for p in pool}
    if brief:
        if set(brief.include) - posts.keys():
            raise ValueError("Missing a required creator")
        if set(brief.exclude) & posts.keys():
            raise ValueError("An excluded creator was booked")
    if len(posts) < 4:
        raise ValueError("Need four distinct creators")
    if any(
        c not in prices
        or type(n) != int
        or not 1 <= n <= 3
        or prices[c] * n * 100 > 35 * budget
        for c, n in posts.items()
    ):
        raise ValueError("Ineligible creator, post count or creator exceeds 35%")
    if sum(prices[c] == 300000 for c in posts) > 2:
        raise ValueError("Two mega creators maximum")
    if (
        brief
        and brief.limit_popular
        and sum(p.creator in posts and p.followers >= POPULAR_THRESHOLD for p in pool)
        > 1
    ):
        raise ValueError(POPULAR_RULE)
    spend = sum(prices[c] * n for c, n in posts.items())
    if spend > budget:
        raise ValueError("Overspend")
    return Allocation(posts=posts, spend=spend)


def optimize(pool, budget, risk=0, follow=False, *, brief=None, swap_from=None):
    mandatory = set(brief.include) if brief else set()
    if brief:
        pool = [p for p in pool if p.creator not in brief.exclude]
        if mandatory - {p.creator for p in pool}:
            raise ValueError(
                "A required creator is unavailable. Check the exclusions or topics."
            )
        if brief.strategy == "Conservative":
            risk = max(risk, 0.85)
    if swap_from is not None:
        # The revised brief excludes exactly one of the current bookings.
        available = {p.creator for p in pool}
        if follow or len(swap_from.posts.keys() - available) != 1:
            raise ValueError("A swap must remove exactly one booked creator.")
        if not available - swap_from.posts.keys():
            raise ValueError(
                "No eligible replacement is available. Try broadening the topics."
            )
    pool = sorted(pool, key=lambda p: (-p.followers, p.creator))
    limited = bool(brief and brief.limit_popular)
    if limited:
        # This stricter cap also covers every mega creator.
        popular = [p for p in pool if p.followers >= POPULAR_THRESHOLD]
        if sum(p.creator in mandatory for p in popular) > 1:
            raise ValueError(POPULAR_RULE + ". Remove a required creator.")
        cheap = sorted(
            [p.price for p in pool if p.followers < POPULAR_THRESHOLD]
            + sorted(p.price for p in popular)[:1]
        )
    else:
        cheap = sorted(
            [p.price for p in pool if p.price < 300000]
            + [300000] * min(2, sum(p.price == 300000 for p in pool))
        )
    if len(cheap) < 4:
        if limited:
            raise ValueError(
                f"{POPULAR_RULE}. Include at least three smaller creators by broadening topics."
            )
        raise ValueError(
            f"Only {len(cheap)} usable creators after mega limit. Broaden topics to reach four."
        )
    minimum = max(sum(cheap[:4]), (cheap[3] * 100 + 34) // 35)
    if budget < minimum:
        raise ValueError(
            f"Need at least INR {minimum} for four under 35% cap. Increase budget or broaden topics."
        )
    if follow:
        # Reserve required creators before filling the remaining slots in
        # follower order. A repeat never consumes another distinct-creator slot.
        posts = {p.creator: 1 for p in pool if p.creator in mandatory}
        left = budget - sum(p.price for p in pool if p.creator in mandatory)

        def restricted(p):
            return p.followers >= POPULAR_THRESHOLD if limited else p.price == 300000

        remaining = (1 if limited else 2) - sum(
            restricted(p) for p in pool if p.creator in mandatory
        )
        if (
            remaining < 0
            or left < 0
            or any(p.price * 100 > budget * 35 for p in pool if p.creator in mandatory)
        ):
            raise ValueError("Required creators exceed the budget or creator limits.")
        candidates = [p for p in pool if p.creator not in mandatory]
        for j in range(3):
            for i, p in enumerate(candidates if j == 0 else pool):
                if (
                    posts.get(p.creator, 0) != j
                    or p.price > left
                    or (j + 1) * p.price * 100 > budget * 35
                ):
                    continue
                if j == 0:
                    if restricted(p) and not remaining:
                        continue
                    # Official rates are monotone with follower count. The
                    # cheapest still-available creators are at the end.
                    needed = max(0, 3 - len(posts))
                    if needed:
                        reserve = candidates[-needed:]
                        if (
                            len(candidates) - i - 1 < needed
                            or sum(q.price for q in reserve) > left - p.price
                            or sum(restricted(q) for q in reserve) + restricted(p)
                            > remaining
                        ):
                            continue
                    remaining -= restricted(p)
                posts[p.creator] = j + 1
                left -= p.price
        return validate(posts, pool, budget, brief=brief)
    topics = sorted({p.topic for p in pool})
    n = 3 * len(pool)
    size = n + len(topics)
    costs = np.repeat([p.price for p in pool], 3)
    obj = np.zeros(size)
    upper = np.ones(size)
    upper[n:] = budget
    rows = []
    lo = []
    hi = []

    def constraint(indices, values, l=-np.inf, h=np.inf):
        a = np.zeros(size)
        a[indices] = values
        rows.append(a)
        lo.append(l)
        hi.append(h)

    cap = budget if swap_from is None else min(budget, swap_from.spend)
    constraint(slice(0, n), costs, h=cap)
    constraint(slice(0, n, 3), 1, l=4)
    if swap_from is not None:
        # Slot zero indicates a distinct booking. All existing counts stay fixed.
        new = [3 * i for i, p in enumerate(pool) if p.creator not in swap_from.posts]
        constraint(new, 1, l=1, h=1)
    constraint([3 * i for i, p in enumerate(pool) if p.price == 300000], 1, h=2)
    if limited:
        # Only the first slot counts. Additional posts are from the same creator.
        constraint(
            [3 * i for i, p in enumerate(pool) if p.followers >= POPULAR_THRESHOLD],
            1,
            h=1,
        )
    for i, p in enumerate(pool):
        if swap_from is not None and p.creator in swap_from.posts:
            count = swap_from.posts[p.creator]
            constraint(slice(3 * i, 3 * i + 3), 1, l=count, h=count)
        if p.creator in mandatory:
            constraint([3 * i], 1, l=1)
        score = p.score
        if brief and brief.strategy == "Growth":
            score = (
                p.forecast.central
                * (1 - 0.2 * p.audit.risk)
                * (1 + 0.15 * (np.clip(p.trend, 0.5, 1.5) - 1))
                * {"balance": 1, "discount": 0.8, "limit": 0.65}[p.decision.action]
            )
        if brief and brief.prefer_small and p.followers < POPULAR_THRESHOLD:
            score *= 1.6
        for j in range(3):
            k = 3 * i + j
            if j:
                constraint([k, k - 1], [1, -1], h=0)
            upper[k] = int(
                (j + 1) * p.price * 100 <= budget * 35
                and (j == 0 or p.decision.action != "limit")
            )
            obj[k] = (
                -score
                * p.delivery[j]
                * (1 - (0.04 + 0.18 * risk) * j)
                * (1 - risk * 0.6 * (1 - p.forecast.low / max(1, p.forecast.central)))
            )
    scale = np.median([p.score / p.price for p in pool])
    for i, t in enumerate(topics):
        ids = [j for j in range(n) if pool[j // 3].topic == t]
        constraint(ids + [n + i], list(costs[ids]) + [-1], h=0.32 * budget)
        # Bound the marginal topic penalty by the cheapest marginal utility
        # in that topic, so an affordable slot still adds value in the base plan.
        floor = min(p.score * p.delivery[2] / p.price for p in pool if p.topic == t)
        obj[n + i] = min(scale * 0.12, 0.5 * floor) + scale * 1.4 * risk
    result = milp(
        obj,
        integrality=np.arange(size) < n,
        bounds=Bounds(0, upper),
        constraints=LinearConstraint(csr_matrix(rows), lo, hi),
        options={"mip_rel_gap": 0.00001},
    )
    if not result.success:
        if swap_from is not None and result.status == 2:
            raise ValueError(
                "No eligible replacement fits the current spend and booking limits. "
                "Try broadening the topics or reviewing exclusions."
            )
        if mandatory:
            raise ValueError(
                "Required creators cannot fit the budget, 35% cap or two-mega limit."
            )
        raise ValueError(result.message)
    counts = np.rint(result.x[:n]).astype(int).reshape(-1, 3).sum(1)
    return validate(
        {p.creator: int(k) for p, k in zip(pool, counts) if k},
        pool,
        budget,
        brief=brief,
    )
