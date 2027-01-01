"""Stable, fictional labels for the public workspace. Never used by training or ranking."""

import re
from hashlib import sha256

_PUBLIC_ID = re.compile(r"\bP[0-9a-f]{12}\b", re.IGNORECASE)
_FIRST = [
    "Aadi",
    "Aiko",
    "Alex",
    "Amara",
    "Amir",
    "Ana",
    "Aria",
    "Ari",
    "Arjun",
    "Ash",
    "Astra",
    "Ava",
    "Avery",
    "Aya",
    "Bella",
    "Ben",
    "Blair",
    "Blake",
    "Bodhi",
    "Bri",
    "Bruno",
    "Cam",
    "Casey",
    "Cassia",
    "Charlie",
    "Chloe",
    "Cleo",
    "Cora",
    "Cyrus",
    "Dahlia",
    "Dani",
    "Dara",
    "Dev",
    "Dia",
    "Dina",
    "Eli",
    "Ella",
    "Elio",
    "Ember",
    "Eva",
    "Ezra",
    "Elin",
    "Finn",
    "Flora",
    "Fran",
    "Gabe",
    "Gia",
    "Grey",
    "Hana",
    "Haru",
    "Hazel",
    "Hugo",
    "Imani",
    "Ira",
    "Isla",
    "Ivy",
    "Jae",
    "Jamie",
    "Jaya",
    "Jess",
    "Juno",
    "Jules",
    "Kai",
    "Kavi",
    "Kiara",
    "Kiran",
    "Kit",
    "Laila",
    "Lana",
    "Leo",
    "Lia",
    "Liam",
    "Lina",
    "Liv",
    "Luca",
    "Luna",
    "Mae",
    "Mateo",
    "Maya",
    "Mia",
    "Mika",
    "Milo",
    "Mina",
    "Mira",
    "Morgan",
    "Nadia",
    "Nara",
    "Navi",
    "Neel",
    "Nico",
    "Nila",
    "Nina",
    "Noor",
    "Nora",
    "Nova",
    "Nyla",
    "Omar",
    "Ollie",
    "Oren",
    "Ori",
    "Pax",
    "Pia",
    "Priya",
    "Quinn",
    "Rae",
    "Raj",
    "Remi",
    "Ren",
    "Rhea",
    "Rio",
    "Riya",
    "Robin",
    "Rohan",
    "Rory",
    "Rowan",
    "Ruby",
    "Sam",
    "Sana",
    "Sasha",
    "Sia",
    "Sid",
    "Sky",
    "Sofia",
    "Sol",
    "Tara",
    "Theo",
    "Tia",
    "Toby",
    "Uma",
    "Veda",
    "Vera",
    "Vik",
    "Wren",
    "Yara",
    "Yuki",
    "Zara",
    "Zed",
    "Zoe",
    "Zoya",
]
_LAST = [
    "Alder",
    "Amari",
    "Ames",
    "Arden",
    "Arlo",
    "Atlas",
    "Avery",
    "Aster",
    "Bailey",
    "Banks",
    "Bell",
    "Birch",
    "Blair",
    "Bloom",
    "Blythe",
    "Bose",
    "Bright",
    "Brook",
    "Brooks",
    "Carter",
    "Chen",
    "Clay",
    "Cloud",
    "Cole",
    "Cove",
    "Cruz",
    "Dale",
    "Dawn",
    "Day",
    "Dean",
    "Desai",
    "Dove",
    "Dunne",
    "East",
    "Ellis",
    "Elm",
    "Emery",
    "Fair",
    "Finch",
    "Finn",
    "Flint",
    "Flores",
    "Ford",
    "Fox",
    "Frost",
    "Gale",
    "Garcia",
    "Glen",
    "Green",
    "Grey",
    "Grove",
    "Hale",
    "Hart",
    "Hayes",
    "Hill",
    "Holt",
    "Hope",
    "Hughes",
    "Iyer",
    "Jade",
    "James",
    "Jay",
    "Joshi",
    "June",
    "Kapoor",
    "Kaur",
    "Kim",
    "King",
    "Lake",
    "Lane",
    "Lee",
    "Light",
    "Lin",
    "Linden",
    "Lopez",
    "Lowe",
    "Luna",
    "Malik",
    "Marlow",
    "Marsh",
    "Mehta",
    "Miles",
    "Mills",
    "Moon",
    "Moss",
    "Nash",
    "Noor",
    "North",
    "Oak",
    "Park",
    "Patel",
    "Pearl",
    "Perry",
    "Pine",
    "Poe",
    "Quill",
    "Rai",
    "Ray",
    "Reed",
    "Reese",
    "Reyes",
    "River",
    "Rivers",
    "Rose",
    "Roy",
    "Sage",
    "Sands",
    "Sen",
    "Shah",
    "Sharma",
    "Shore",
    "Singh",
    "Snow",
    "Sol",
    "Stone",
    "Sun",
    "Tate",
    "Taylor",
    "Vale",
    "Vega",
    "Verma",
    "West",
    "Wilde",
    "Willow",
    "Wolf",
    "Woods",
    "Young",
]


def seed(creator):
    return sha256(("PlanProof portraits v1/" + creator).encode("ascii")).digest()


class Directory:
    """Assign once over the whole development workspace, independent of the brief."""

    def __init__(self, creators=()):
        self.names = {}
        self.by_name = {}
        for cid in sorted(set(creators)):
            if not _PUBLIC_ID.fullmatch(cid):
                continue
            bits = seed(cid)
            first = _FIRST[bits[0] % len(_FIRST)]
            last = _LAST[bits[1] % len(_LAST)]
            base = f"{first} {last}"
            label = base
            # Keep both names. Add a middle initial only if another channel needs it.
            n = 0
            while label.casefold() in self.by_name:
                n += 1
                initial = chr(65 + (bits[2] + n) % 26)
                suffix = "" if n <= 26 else str((n - 1) // 26)
                label = f"{first} {initial}{suffix} {last}"
            self.names[cid] = label
            self.by_name[label.casefold()] = cid

    def name(self, cid):
        return self.names.get(cid, cid)

    def display(self, text):
        if not self.names:
            return text
        return _PUBLIC_ID.sub(lambda m: self.name("P" + m[0][1:].lower()), text)

    def resolve(self, text, pool):
        """Match whole names, longest first. Only current candidates can become commands."""
        if not self.names:
            return text
        # Resolve against the entire workspace to catch out-of-pool requests explicitly.
        allowed = {c.creator for c in pool}
        words = list(re.finditer(r"\b[a-zA-Z0-9]+\b", text))
        pieces = []
        start = 0
        for i, word in enumerate(words):
            if word.start() < start:
                continue
            for width in (3, 2):
                if i + width > len(words):
                    continue
                end = words[i + width - 1].end()
                phrase = " ".join(text[word.start() : end].casefold().split())
                cid = self.by_name.get(phrase)
                if not cid:
                    continue
                if cid not in allowed:
                    raise ValueError(
                        f"{self.name(cid)} is outside this brief. Choose a creator in Decision evidence."
                    )
                pieces.extend([text[start : word.start()], cid])
                start = end
                break
        pieces.append(text[start:])
        result = "".join(pieces)
        if (
            re.match(
                r"(?i)^(?:please )?(?:replace|swap)\b.+\b(?:with|for)\b", result.strip()
            )
            and len(_PUBLIC_ID.findall(result)) != 2
            and "someone" not in result.lower()
        ):
            raise ValueError(
                "Use the full names of both creators shown in Decision evidence."
            )
        return result
