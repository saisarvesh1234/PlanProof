import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
import pandas as pd

TOPICS = [
    "sunscreen",
    "skincare",
    "beauty",
    "makeup",
    "hydration",
    "haircare",
    "wellness",
    "yoga",
    "fitness",
    "running",
    "gaming",
    "headset",
    "esports",
    "consoles",
    "gadgets",
    "laptops",
    "audio",
    "keyboards",
    "streaming",
    "coding",
    "protein",
    "snacks",
    "nutrition",
    "recipes",
    "cooking",
    "baking",
    "vegan",
    "coffee",
    "tea",
    "dining",
    "travel",
    "photography",
    "hiking",
    "cycling",
    "camping",
    "hotels",
    "beaches",
    "trains",
    "tourism",
    "adventure",
    "fashion",
    "shoes",
    "jewelry",
    "styling",
    "shopping",
    "decor",
    "furniture",
    "gardening",
    "cleaning",
    "crafts",
    "finance",
    "savings",
    "careers",
    "books",
    "education",
    "science",
    "movies",
    "music",
    "dance",
    "comedy",
]
RATES = [5000, 12000, 40000, 120000, 300000]


def rate(n):
    return RATES[sum(n >= b for b in (10000, 50000, 250000, 1000000))]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def freeze(path, obj):
    raw = json.dumps(obj, sort_keys=True, indent=2)
    if path.exists():
        if path.read_text() != raw:
            raise ValueError(
                "Manifest changed. Preserve this lock and choose a new run directory with mentor approval."
            )
    else:
        path.write_text(raw)


def demo(seed=27):
    r = np.random.default_rng(seed)
    rows = []
    start = pd.Timestamp("2023-01-01")
    for i in range(320):
        followers = int(
            [7000, 32000, 145000, 580000, 1620000][i % 5] * r.uniform(0.82, 1.2)
        )
        center = followers**0.84 * r.lognormal(1, 0.47)
        gap = r.integers(60, 460)
        days = np.arange(547)
        days = days[(days < gap) | (days > gap + r.integers(8, 32))]
        group = (i // 5) % 6
        primary = group * 10 + (0 if i % 3 == 0 else (i // 3) % 10)
        volatility = r.uniform(0.19, 0.65)
        state = 0
        for j, d in enumerate(sorted(r.choice(days, 144, replace=False))):
            t = primary if r.random() < 0.68 else group * 10 + r.integers(10)
            state = 0.86 * state + r.normal(0, 0.22)
            views = int(
                center
                * np.exp(state + 0.36 * np.sin(d / 17 + t) + r.normal(0, volatility))
            )
            rows.append(
                (
                    f"C{i:03}",
                    str(j),
                    start + pd.Timedelta(days=int(d)),
                    TOPICS[t]
                    + " "
                    + r.choice(["review", "tips", "guide", "essentials"]),
                    views,
                    followers,
                    TOPICS[t],
                )
            )
    return pd.DataFrame(
        rows,
        columns=["creator", "post", "date", "caption", "views", "followers", "topic"],
    ), pd.Timestamp("2024-07-31")


def _count(value):
    """Reject fractions and counts that cannot be represented exactly by the model."""
    if not value or "_" in value:
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if (
        not number.is_finite()
        or not 0 <= number <= 2**53 - 1
        or number != number.to_integral_value()
    ):
        return None
    return int(number)


def read_csv(path, mapping=None):
    # Check before pandas silently renames repeated headers (e.g. views.1).
    header = pd.read_csv(
        path, dtype=str, keep_default_na=False, header=None, nrows=1
    ).iloc[0]
    if hasattr(path, "seek"):
        path.seek(0)
    if len(set(header)) != len(header):
        raise ValueError("Duplicate CSV column names")
    raw = pd.read_csv(path, dtype=str, keep_default_na=False).rename(
        columns=mapping or {}
    )
    if not isinstance(raw.index, pd.RangeIndex):
        raise ValueError("A CSV row has more fields than the header")  # noqa: TRY004 - malformed file contents
    if not raw.columns.is_unique:
        raise ValueError("Multiple input columns map to the same field")
    fields = ["creator", "date", "caption", "views", "followers", "snapshot"]
    if set(fields) - set(raw):
        raise ValueError(f"Required columns {fields}")
    x = raw[fields].copy()
    x["creator"] = x.creator.str.strip()
    x["post"] = (
        raw.post.str.strip()
        if "post" in raw
        else (x.date.fillna("") + "|" + x.caption.fillna("")).map(
            lambda s: digest(s.encode())
        )
    )
    bad = x.fillna("").apply(lambda s: s.str.strip().eq("")).any(axis=1)
    flags = {"missing": bad}
    for c in ["date", "snapshot"]:
        x[c] = (
            pd.to_datetime(x[c], format="mixed", errors="coerce", utc=True)
            .dt.tz_localize(None)
            .dt.normalize()
        )
        flags[c] = x[c].isna()
    for c in ["views", "followers"]:
        x[c] = x[c].map(_count)
        flags[c] = x[c].isna()
    flags["future"] = x.date > x.snapshot
    flags["duplicate"] = x.duplicated(["creator", "post"], keep=False)
    mask = pd.DataFrame(flags)
    x = x.loc[~mask.any(axis=1)].copy()
    if x.empty or (x.snapshot.max() - x.snapshot.min()).days > 30:
        raise ValueError("Need one collection wave within 30 days")
    x.creator = x.creator.map(lambda v: "P" + digest(v.encode())[:12])
    x.post = x.post.map(lambda v: digest(v.encode())[:16])
    x["topic"] = (
        x.caption.str.lower()
        .str.extract(r"\b(" + "|".join(TOPICS) + r")\b", expand=False)
        .fillna("other")
    )
    return (
        x,
        x.snapshot.min(),
        dict(
            mask.sum().astype(int).to_dict(),
            excluded=int(mask.any(axis=1).sum()),
            last_collection=str(x.snapshot.max().date()),
        ),
    )


def prepare(root, source=None, seed=27, mapping=None, final=False):
    root = Path(root)
    if final:
        from .guard import guard

        if not source or not isinstance(final, tuple):
            raise ValueError("Final requires signed-off run")
        guard(root, *final)
        (root / "final").mkdir()
        (root / "final" / "commit.txt").write_text(final[0])
    root.mkdir(exist_ok=True, parents=True)
    if source:
        x, snap, report = read_csv(source, mapping)
        fingerprint = digest(Path(source).read_bytes())
    else:
        x, snap = demo(seed)
        report = {}
        fingerprint = digest(
            pd.util.hash_pandas_object(x, index=False).values.tobytes()
        )
    x = x.sort_values(["creator", "date", "post"]).reset_index(drop=True)
    end = snap - pd.Timedelta(days=30)
    test = end - pd.Timedelta(days=56)
    tune = test - pd.Timedelta(days=56)
    ids = x.creator.unique()
    unseen = sorted(
        np.random.default_rng(seed)
        .choice(ids, round(len(ids) * 0.1), replace=False)
        .tolist()
    )
    lock = {
        "mode": "competition" if source else "demo",
        "fingerprint": fingerprint,
        "seed": seed,
        "unseen": unseen,
        "topics": TOPICS,
        "mapping": mapping,
        "snapshot": str(snap.date()),
        "tune": str(tune.date()),
        "test": str(test.date()),
        "end_exclusive": str(end.date()),
        "definition": "half open, single snapshot, results after 7 days",
    }
    freeze(root / "split.json", lock)
    # Metadata inventory only, before the outcome barrier
    counts = x.groupby("creator").size()
    bands = x.groupby("creator").followers.last().map(rate).value_counts().to_dict()
    coverage = {
        "creators40": int((counts >= 40).sum()),
        "days": int((x.date.max() - x.date.min()).days),
        "bands": len(bands),
        "topics": x.loc[x.topic != "other", "topic"].nunique(),
    }
    report.update(
        coverage,
        band_counts=bands,
        shortfalls={
            k: max(0, n - coverage[k])
            for k, n in {
                "creators40": 300,
                "days": 365,
                "bands": 3,
                "topics": 50,
            }.items()
        },
    )
    if not final:
        x = x[(x.date < test) & ~x.creator.isin(unseen)]
    else:
        x = x[x.date < end]
    report.update(
        visible=len(x),
        scorable_posts=sum(
            int((history(g.date.to_numpy(), g.date) >= 10).sum())
            for _, g in x.groupby("creator")
        ),
        active=int(
            (
                x[
                    x.date >= (test if not final else end) - pd.Timedelta(days=28)
                ].creator.value_counts()
                >= 3
            ).sum()
        ),
    )
    (root / ("quality.json" if not final else "final-quality.json")).write_text(
        json.dumps(report, default=int, indent=2)
    )
    return x, tune, test, lock


def history(x, date, results=True):
    # Shared cutoff for frames and sorted datetime arrays
    cutoff = pd.to_datetime(date) - pd.Timedelta(days=7 if results else 0)
    if isinstance(x, np.ndarray):
        return np.searchsorted(
            x,
            np.asarray(cutoff, dtype="datetime64[ns]"),
            side="right" if results else "left",
        )
    return x[x.date <= cutoff] if results else x[x.date < cutoff]
