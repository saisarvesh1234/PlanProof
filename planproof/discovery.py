"""Opt-in development cohort. No changes to competition/split.json or final windows."""

import csv
import gzip
import json
import re
from pathlib import Path

import pandas as pd

from .data import TOPICS, digest

ROOT = Path("runs/experiments")
EXTRA = ROOT / "creators.csv.gz"
PILOT = "0ea2411b160b049b896fb35f5ecbde67278da9d99fcf1b48aad3bccbd1faf43a"
ALIASES = {
    "sunscreen": "spf sunblock sunscreens suncream",
    "skincare": "moisturizer facial serum cleanser retinol dermatology exfoliation moisturizer skincare",
    "beauty": "cosmetics sephora lipstick concealer mascara foundation eyeshadow blush highlighter eyeliner glam",
    "makeup": "mua contouring contour palettes lipstick palette grwm",
    "haircare": "shampoo hairstyling hairstyles haircut haircuts",
    "gaming": "gameplay games gamer gamers walkthrough fortnite minecraft pubg roblox gta leagueoflegends valorant overwatch streaminggame pokemon fifa videogame",
    "headset": "headphones earphones headsets earbuds airpods",
    "audio": "speakers bluetooth mic microphone soundbar microphones",
    "consoles": "xbox playstation ps4 ps5 nintendo",
    "protein": "whey proteins",
    "nutrition": "diet diets healthy macros calories",
    "fitness": "gym workouts workout cardio bodybuilding pilates abs gymnastics training",
    "snacks": "snack granola",
    "recipes": "recipe meals",
    "cooking": "cook kitchen chef dinner pasta lunch breakfast meal homemade food foodie",
    "baking": "cake cakes cupcakes cookies bread bakery dessert",
    "travel": "vacation vacations flights flight trip trips traveller traveling travelling backpacking vlogtravel",
    "photography": "camera cameras gopro dslr lens lenses photo photos lightroom videography drone drones",
    "fashion": "outfits outfit ootd lookbook wardrobe clothing streetwear dresses dress jeans",
    "shoes": "sneakers sneaker footwear heels boots",
    "styling": "style looks",
    "shopping": "haul hauls unboxing",
    "finance": "stocks investing investment investments trading investor forex bitcoin crypto banking",
    "education": "lessons students studying exams maths exam math",
    "science": "physics biology chemistry",
    "gadgets": "smartphones smartphone iphone samsung android phones ipad gadget",
    "music": "songs song lyric lyrics remix cover singing",
    "movies": "cinema movie trailer films film",
    "comedy": "funny prank pranks jokes",
    "coding": "javascript python programming",
    "wellness": "mindfulness meditation sleep",
    "vegan": "vegetarian",
}
WORDS = {word: topic for topic, words in ALIASES.items() for word in words.split()}
WORDS.update({word: word for word in TOPICS})
FAMILIES = [
    ["sunscreen", "skincare", "beauty", "makeup"],
    ["gaming", "headset", "audio", "consoles", "esports"],
    ["protein", "snacks", "nutrition", "fitness", "wellness"],
    ["cooking", "recipes", "baking", "vegan"],
    ["travel", "photography", "hiking", "adventure", "tourism"],
    ["fashion", "styling", "shopping", "shoes"],
    ["finance", "savings", "education", "careers"],
    ["gadgets", "laptops", "keyboards", "coding", "streaming", "audio"],
    ["coffee", "tea", "dining", "cooking", "recipes"],
    ["running", "cycling", "fitness", "yoga", "wellness"],
    ["decor", "furniture", "gardening", "cleaning", "crafts", "shopping"],
    ["jewelry", "fashion", "styling", "shopping"],
    ["music", "dance", "movies", "comedy"],
    ["education", "books", "science", "coding"],
]
TOKEN = re.compile(r"[a-z]+[0-9]*")


def tags(text):
    text = re.sub(r"\bskin[ -]care\b", "skincare", text.lower())
    text = re.sub(r"\bsun[ -]protection\b", "sunscreen", text)
    text = re.sub(r"\bspf\s*\d+", "spf", text)
    return list(dict.fromkeys(WORDS[t] for t in TOKEN.findall(text) if t in WORDS))


def related(topics):
    return list(
        dict.fromkeys(
            t
            for group in FAMILIES
            if set(topics).intersection(group)
            for t in group
            if t not in topics
        )
    )


def enrich(x, lock):
    if lock["fingerprint"] == PILOT and EXTRA.exists():
        add = pd.read_csv(
            EXTRA,
            dtype={"post": str, "creator": str},
            keep_default_na=False,
            parse_dates=["date"],
        )
        add = add[
            (add.date < lock["test"])
            & ~add.creator.isin(set(x.creator) | set(lock["unseen"]))
        ]
        x = pd.concat([x, add], ignore_index=True)
    x = x.copy()
    unknown = x.topic.eq("other")
    x.loc[unknown, "topic"] = x.loc[unknown, "caption"].map(
        lambda t: next(iter(tags(t)), "other")
    )
    return x.sort_values(["creator", "date", "post"]).reset_index(drop=True)


def expand(blocks=1):
    """Read a contiguous gzip prefix, never publish captions or channel names."""
    import io
    import urllib.request

    from .downloads import FULL_SHA, VIDEOS, fetch

    lock = json.loads(Path("runs/competition/split.json").read_text())
    if lock["fingerprint"] != PILOT or Path("runs/competition/final").exists():
        raise ValueError("Need the unsealed public pilot")
    ROOT.mkdir(parents=True, exist_ok=True)
    prefix = Path("data/videos.gz").read_bytes()
    if digest(prefix) != json.loads(Path("data/source.json").read_text())["sha256"]:
        raise ValueError("Unexpected prefix")
    more = ROOT / "extra.gz.part"
    url = VIDEOS + "?download=1"
    n = len(prefix)
    if blocks == 3:
        fetch(url, more, blocks * n, FULL_SHA, prefix=prefix, ranged=True)
    elif not more.exists() or more.stat().st_size < blocks * n:
        req = urllib.request.Request(
            url, headers={"Range": f"bytes={n}-{(blocks + 1) * n - 1}"}
        )
        with urllib.request.urlopen(req, timeout=180) as r:
            if not r.headers.get("Content-Range", "").startswith(f"bytes {n}-"):
                raise ValueError("Expected a range response")
            more.write_bytes(r.read(blocks * n))
    if more.stat().st_size < blocks * n:
        raise ValueError("Incomplete range")
    with gzip.open("data/channels.gz", "rt", encoding="utf8") as f:
        followers = {
            row["channel"]: row["subscribers_cc"]
            for row in csv.DictReader(f, delimiter="\t")
        }
    with Path("data/pilot.csv").open(encoding="utf8") as f:
        old = {r["creator"] for r in csv.DictReader(f)}
    with more.open("rb") as source:
        raw = prefix + source.read(blocks * n)
    rows = []
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        try:
            for line in f:
                a = json.loads(line)
                c = a["channel_id"]
                date = (a["upload_date"] or "")[:10]
                snap = (a["crawl_date"] or "")[:10]
                if (
                    c in old
                    or not followers.get(c)
                    or not ("2018-10-01" <= date < lock["test"])
                    or not ("2019-10-29" <= snap <= "2019-11-28")
                ):
                    continue
                title = a["title"]
                if not title or a["view_count"] is None:
                    continue
                rows.append(
                    (
                        "P" + digest(c.encode())[:12],
                        digest(a["display_id"].encode())[:16],
                        date,
                        title,
                        a["view_count"],
                        followers[c],
                        snap,
                    )
                )
        except EOFError:
            pass
    df = pd.DataFrame(
        rows,
        columns=[
            "creator",
            "post",
            "date",
            "caption",
            "views",
            "followers",
            "snapshot",
        ],
    )
    df = df[
        ~df.creator.isin([*lock["unseen"], "P" + digest(c.encode())[:12]])
        & ~df.duplicated(["creator", "post"], keep=False)
    ].copy()
    for field in ["views", "followers"]:
        values = pd.to_numeric(df[field], errors="coerce")
        df = df[values.ge(0) & values.mod(1).eq(0)].copy()
        df[field] = values.loc[df.index].astype("int64")
    df["topic"] = df.caption.map(lambda t: next(iter(tags(t)), "other"))
    df.to_csv(EXTRA, index=False)
    meta = {
        "source": url,
        "credit": "Ribeiro & West, YouNiverse v1.1, CC BY 4.0",
        "bytes": len(raw),
        "sha256": digest(raw),
        "new_creators": df.creator.nunique(),
        "new_posts": len(df),
        "dates": ["2018-10-01", lock["test"]],
        "test_excluded": True,
        "limitations": "Archive prefix, title labels, late snapshot subscriber counts and cumulative views. Not training or official data.",
    }
    print(meta)
    (ROOT / "source.json").write_text(json.dumps(meta, indent=2))


if __name__ == "__main__":
    import sys

    expand(3 if "--full" in sys.argv else 1)

AUDIENCE = re.compile(
    r"\b(?:targeting|aimed at|for)\s+(?!inr\b|rs\b|a budget\b)([a-z][^,.;]{1,55}?)(?=\s+(?:and |with |for |at |on |under |without |avoid |budget )|[,.;]|$)",
    re.IGNORECASE,
)


def audience_request(text):
    for match in AUDIENCE.finditer(text):
        if match[0].lower().startswith("for ") and not re.search(
            r"\b(?:students?|parents?|gamers?|teens?|adults?|kids|children|shoppers|men|women|fans|beginners|users|travellers?|travelers?|people|professionals?|millennials|gen z|athletes?|audience)\b",
            match[1],
            re.IGNORECASE,
        ):
            continue
        return match[1].strip(), text[: match.start()] + " " + text[match.end() :]
    return "Unspecified", text
