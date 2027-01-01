"""Convert explicit English quantities before assigning campaign fields."""

import re
from decimal import Decimal

SMALL = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_VALUES = {word: i for i, word in enumerate(SMALL)}
_VALUES.update({word: i * 10 for i, word in enumerate(TENS, 2)})
_SCALES = {
    "thousand": 1000,
    "lac": 100000,
    "lakh": 100000,
    "million": 1000000,
    "crore": 10000000,
}
_DIGIT = "(?:" + "|".join(SMALL[:10]) + ")"
_LOW = "(?:" + "|".join(SMALL) + ")"
_TWO = rf"(?:(?:{'|'.join(TENS)})(?:[ -]{_DIGIT})?|{_LOW})"
_HUNDREDS = rf"{_DIGIT}\s+hundred(?:\s+(?:and\s+)?{_TWO})?"
_COUNT = rf"(?:{_HUNDREDS}|{_TWO})"
_SCALE = r"(?:thousands?|lakhs?|lacs?|millions?|crores?)"
_QUANTITY = re.compile(
    rf"\b(?P<num>{_COUNT})(?P<fraction>\s+and\s+a\s+half|\s+point(?:\s+{_DIGIT})+)?"
    rf"(?:\s+(?P<scale>{_SCALE}))?\b",
    re.IGNORECASE,
)
_UNITS = re.compile(
    r"\s*(?:rupees?|inr|views?|percent|per cent|followers?|impressions?)\b|\s*%",
    re.IGNORECASE,
)
_LABEL = re.compile(
    r"(?:\b(?:topic[ -]shock|miss rate|miss probability|repeat dependence|budget|target views|views|inr|rs\.?|spend)|₹)\s*(?:(?:of|is|to|at)\s+|[:=]\s*)?$",
    re.IGNORECASE,
)


def _value(m):
    count = 0
    for word in re.split(r"[\s-]+", m["num"].lower()):
        if word == "hundred":
            count *= 100
        elif word != "and":
            count += _VALUES[word]
    fraction = (m["fraction"] or "").split()
    if fraction:
        digits = (
            "5"
            if fraction[0].lower() == "and"
            else "".join(str(_VALUES[x.lower()]) for x in fraction[1:])
        )
        return Decimal(f"{count}.{digits}")
    return Decimal(count)


def quantities(text):
    """Read number words only in quantity contexts. Keep e.g. 'one sponsor' intact."""
    text = re.sub(
        rf"\bpoint\s+(?={_DIGIT}\b)",
        lambda m: (
            m[0]
            if re.search(rf"\b{_TWO}\s+$", m.string[: m.start()], re.IGNORECASE)
            else "zero point "
        ),
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        rf"\bhalf\s+a\s+(?={_SCALE}\b)", "zero point five ", text, flags=re.IGNORECASE
    )
    text = re.sub(rf"\b(?:a|an)\s+(?={_SCALE}\b)", "one ", text, flags=re.IGNORECASE)
    # Normalize numeric compounds only when both units refer to the same
    # quantity. Keep a separate budget and view target distinct.
    text = re.sub(r"\b([1-9])\s+hundred\b", r"\g<1>00", text, flags=re.IGNORECASE)

    def combine(m):
        first, second = (_SCALES[m[k].lower().rstrip("s")] for k in (2, 4))
        if first <= second or int(m[3]) * second >= first:
            raise ValueError("Check the amount. Try 7 lakh 50 thousand.")
        return str(int(m[1]) * first + int(m[3]) * second)

    text = re.sub(
        rf"(?<![\d,.])\b(\d{{1,6}})\s*({_SCALE})\s+(\d{{1,6}})\s*({_SCALE})\b",
        combine,
        text,
        flags=re.IGNORECASE,
    )
    matches = list(_QUANTITY.finditer(text))
    out = []
    end = 0
    for i, match in enumerate(matches):
        if match.start() < end:
            continue
        before = text[: match.start()]
        scale = (match["scale"] or "").lower().rstrip("s")
        if not (scale or _UNITS.match(text[match.end() :]) or _LABEL.search(before)):
            continue
        if (
            i
            and matches[i - 1].start() >= end
            and re.fullmatch(
                r"\s*(?:or|to|and|-)?\s*",
                text[matches[i - 1].end() : match.start()],
                re.IGNORECASE,
            )
        ):
            raise ValueError(
                "Which amount should I use? Give one budget and one view target."
            )
        out.append(text[end : match.start()])
        value = _value(match) * _SCALES.get(scale, 1)
        end = match.end()
        # Join decreasing units such as 'seven lakh fifty thousand'. An
        # explicit conjunction before a view count starts a separate field.
        if scale:
            previous = _SCALES[scale]
            for following in matches[i + 1 :]:
                unit = (following["scale"] or "").lower().rstrip("s")
                gap = text[end : following.start()]
                joined = (
                    gap.strip().casefold() == "and"
                    and not re.match(
                        r"\s*(?:views?|followers?|impressions?)\b",
                        text[following.end() :],
                        re.IGNORECASE,
                    )
                    and _SCALES.get(unit, previous) < previous
                )
                if not unit or not (gap.isspace() or joined):
                    break
                if _SCALES[unit] >= previous or match["fraction"]:
                    raise ValueError(
                        "Check the units. Try 'seven lakh fifty thousand'."
                    )
                previous = _SCALES[unit]
                value += _value(following) * previous
                end = following.end()
        out.append(format(value, "f"))
    out.append(text[end:])
    return re.sub(
        r"(?<=\d)\s*(?:percent|per cent)\b", "%", "".join(out), flags=re.IGNORECASE
    )
