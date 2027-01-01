"""Fixed title vocabulary for brief matching and four-week topic forecasts.

The original 60 product labels remain the brief and Intel vocabulary. These
additional subjects were chosen from training titles before rescoring tuning.
No data-dependent vocabulary selection takes place at prediction time.
"""

import json
import re
from collections import Counter, defaultdict

import pandas as pd

from .data import TOPICS, digest
from .discovery import ALIASES

# Each entry denotes one subject, with a space-separated list of exact tokens.
# A post may describe both a title/franchise and a broader product category.
EXTRA_SUBJECTS = {
    "film trailers": "trailer trailers teaser teasers",
    "reviews": "review reviews",
    "horror": "horror scary creepy",
    "animation": "animated animation cartoon cartoons anime",
    "superheroes": "marvel avengers batman spiderman superhero superheroes",
    "nollywood": "nollywood",
    "bollywood": "bollywood",
    "television": "tv television sitcom sitcoms",
    "parody": "parody parodies spoof",
    "interviews": "interview interviews",
    "reactions": "reaction reactions reacts",
    "vlogs": "vlog vlogs vlogging",
    "tutorials": "tutorial tutorials howto",
    "product unboxing": "unboxing unbox",
    "livestreams": "livestream livestreams livestreaming stream streams",
    "giveaways": "giveaway giveaways",
    "piano": "piano pianist",
    "guitar": "guitar guitars guitarist ukulele",
    "percussion": "drum drums drummer drumming percussion",
    "vocals": "singer singers vocals vocal singing karaoke",
    "lullabies": "lullaby lullabies",
    "rap": "rap rapper hiphop rappers",
    "remixes": "remix remixes mashup mashups",
    "lyrics": "lyric lyrics",
    "concerts": "concert concerts",
    "covers": "cover covers",
    "mobile devices": "iphone ipad smartphone smartphones android ios samsung",
    "android": "android",
    "apple devices": "iphone ipad ios macbook imac",
    "computers": "pc laptop laptops desktop computer computers gpu cpu",
    "technology": "tech technology gadgets gadget",
    "cars": "car cars auto automotive sedan suv coupe truck trucks",
    "walkarounds": "walkaround",
    "motorcycles": "motorbike motorcycle motorcycles motorbikes superbike",
    "public transit": "train trains railway railways metro subway bus buses",
    "aviation": "airport flight flights airplane aircraft planes airlines",
    "football": "soccer football fifa nfl",
    "basketball": "basketball nba",
    "cricket": "cricket ipl",
    "racing": "race racing racer nascar motogp",
    "combat sports": "boxing ufc mma wrestling wwe",
    "fishing": "fishing angling",
    "hunting": "hunting hunter",
    "cats": "cat cats kitten kittens kitty",
    "dogs": "dog dogs puppy puppies",
    "toys": "toy toys doll dolls",
    "lego": "lego legos",
    "parenting": "parenting mom parents motherhood dad",
    "baby care": "baby babies infant toddler toddlers",
    "weddings": "wedding weddings bridal bride",
    "birthdays": "birthday birthdays",
    "home projects": "diy renovation makeover handmade",
    "visual art": "art drawing draw painting sketch paint",
    "pronunciation": "pronounce pronunciation",
    "school": "school schools classroom homework",
    "exams": "exam exams examination",
    "business": "business entrepreneurship entrepreneur startup",
    "government": "government president governor parliament ministry",
    "elections": "vote voting election elections campaign",
    "public safety": "police officer officers arrested arrest",
    "courts": "court trial testimony testifies judge",
    "crime": "crime murder homicide robbery",
    "news": "news breaking headlines",
    "weather": "weather storm storms hurricane tornado",
    "game guides": "walkthrough walkthroughs playthrough playthroughs",
    "patches and mods": "dlc patch mods mod",
    "fortnite": "fortnite",
    "minecraft": "minecraft",
    "roblox": "roblox",
    "pokemon": "pokemon",
    "pubg": "pubg",
    "mario": "mario",
    "grand theft auto": "gta",
    "bloons": "bloons btd btd6",
    "battlefront": "battlefront",
    "nintendo": "nintendo wii",
    "playstation": "playstation ps3 ps4 ps5",
    "xbox": "xbox",
}
# Only explicit gaming indicators, not generic words like "play" or "battle".
GAMING = [
    "game",
    "videogames",
    "walkthroughs",
    "playthrough",
    "playthroughs",
    "bloons",
    "btd6",
    "battlefront",
    "rimworld",
    "dokkan",
    "skyrim",
    "overwatch",
    "dota",
    "esports",
    "dlc",
]
INDEX = defaultdict(set)
for name in TOPICS:
    for word in [name, *ALIASES.get(name, "").split()]:
        INDEX[word].add(name)
for word in GAMING:
    INDEX[word].add("gaming")
for name, words in EXTRA_SUBJECTS.items():
    for word in words.split():
        INDEX[word].add(name)

CATALOG = tuple(sorted(set(TOPICS) | set(EXTRA_SUBJECTS)))
RULE_ID = digest(
    json.dumps({k: sorted(v) for k, v in INDEX.items()}, sort_keys=True).encode()
)
TOKEN = re.compile(r"(?<![a-z0-9])[a-z]+[0-9]*(?![a-z0-9])")


def labels(caption, primary):
    found = {primary} if primary in TOPICS else set()
    text = re.sub(r"\bskin[ -]care\b", "skincare", caption.casefold())
    text = re.sub(r"\bsun[ -]protection\b|\bspf\s*\d+", "sunscreen", text)
    for word in TOKEN.findall(text):
        found.update(INDEX.get(word, ()))
    return tuple(sorted(found))


def subjects(frame):
    if "caption" not in frame:
        return frame.topic.map(lambda t: labels("", t))
    return pd.Series(
        [labels(s, t) for s, t in zip(frame.caption, frame.topic, strict=True)],
        index=frame.index,
        dtype=object,
    )


def matches(frame, topics):
    wanted = set(topics)
    return subjects(frame).map(lambda tags: not wanted.isdisjoint(tags)).astype(bool)


def affinity(g, topics):
    requested = set(topics)
    rows = subjects(g.tail(20))
    relevant = [requested.intersection(row) for row in rows]
    counts = Counter(t for row in relevant for t in row)
    # Forced perturbations can leave no surviving matches.
    best = min(counts, key=lambda t: (-counts[t], t)) if counts else "other"
    return best, sum(bool(row) for row in relevant) / len(rows)
