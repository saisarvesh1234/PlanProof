"""Parse explicit amounts and booking terms before interpreting campaign topics."""

import re
from dataclasses import dataclass
from decimal import Decimal

from .quantities import quantities
from .types import Assumptions, Brief

_UNITS = {
    "": 1,
    "k": 1000,
    "thousand": 1000,
    "l": 100000,
    "lac": 100000,
    "lacs": 100000,
    "lakh": 100000,
    "lakhs": 100000,
    "m": 1000000,
    "mn": 1000000,
    "million": 1000000,
    "cr": 10000000,
    "crore": 10000000,
    "crores": 10000000,
}
_AMOUNT = re.compile(
    r"(\d(?:[\d,]*\d)?(?:\.\d+)?)(?:\s*(" + "|".join(filter(bool, _UNITS)) + r")\b)?",
    re.IGNORECASE,
)


def _check_units(text):
    # A numeric prefix alone is unsafe when a scale or sign was not recognized.
    if re.search(r"\b(?:minus|negative)\s*(?:₹|inr|rs\.?)?\s*\d", text, re.IGNORECASE):
        raise ValueError("Enter a positive amount.")
    if re.search(r"\b(?:billions?|trillions?)\b", text, re.IGNORECASE) or any(
        re.match(
            r"\s*(?:bn?|billions?|trillions?|lak|lks?|lachs?|hundreds?|millions?|mill|thousands?|thous|crores?|lakhs?)\b",
            text[m.end() :],
            re.IGNORECASE,
        )
        for m in _AMOUNT.finditer(text)
    ):
        raise ValueError("Check the amount unit. Try 7 lakh or 2 million views.")


def money(text):
    _check_units(text)
    if re.search(r"[$\u20ac\u00a3]|\b(?:USD|EUR|GBP)\b", text, re.IGNORECASE):
        raise ValueError("Only INR amounts are supported")
    text = re.sub(r"\b(?:C\d+|P[a-f0-9]{12})\b", "", text, flags=re.IGNORECASE)
    if re.search(
        r"\d\s*(?:k|m|l|million|lakhs?|crores?)?\s*(?:views?|impressions?|followers?)\b",
        text,
        re.IGNORECASE,
    ):
        raise ValueError("Enter reach separately and give one budget in rupees.")
    values = []
    for match in _AMOUNT.finditer(text):
        number, unit = match.groups()
        before, after = text[: match.start()], text[match.end() :]
        if (
            re.search(r"[-\u2212]\s*(?:\u20b9|inr|rs\.?)?\s*$", before, re.IGNORECASE)
            or before.endswith(".")
            and not re.search(r"rs\.$", before, re.IGNORECASE)
            or re.match(r"(?:\.\d|[a-z]|\s*%)", after, re.IGNORECASE)
        ):
            raise ValueError("Use one positive amount in rupees, lakh or crore")
        whole = number.split(".")[0]
        if "," in whole and not re.fullmatch(
            r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})", whole
        ):
            raise ValueError("Check the comma grouping in the budget")
        amount = Decimal(number.replace(",", "")) * _UNITS[(unit or "").lower()]
        if amount <= 0 or amount > 100000000 or amount != int(amount):
            raise ValueError("Use a whole rupee amount between 1 and 100000000")
        values.append(int(amount))
    return values


# Correct common label typos only. Preserve the original brief on the saved plan.
_SPELLINGS = {
    "taget": "target",
    "targert": "target",
    "targt": "target",
    "traget": "target",
    "veiw": "view",
    "veiws": "views",
    "viesw": "views",
    "viwes": "views",
    "vews": "views",
    "bugdet": "budget",
    "budjet": "budget",
    "buget": "budget",
    "budegt": "budget",
}
_WORDS = re.compile(r"\b(?:" + "|".join(_SPELLINGS) + r")\b", re.IGNORECASE)
_VIEW_LABEL = re.compile(
    r"\b(?:(?:target|expected|desired|minimum|goal|expecting|aiming for)\s+(?:video\s+)?views?"
    r"|views?(?:\s+(?:target|goal))?|target|goal)\s*(?:(?:of|is|to|at|around|about|at least)\s+|[:=]\s*)?$",
    re.IGNORECASE,
)
_VIEW_SUFFIX = re.compile(
    r"\s*(?:(?:guaranteed|target|expected)\s+)?(?:video\s+)?views?\b", re.IGNORECASE
)
_STRESS_LABEL = (
    r"topic[\s-]+shock(?:\s+strength)?|miss probability|miss rate|repeat dependence"
)
_STRESS_AFTER = re.compile(
    rf"(?<![\w.])(?P<value>[+-]?(?:\d+(?:\.\d+)?|\.\d+))(?P<percent>\s*%)?\s+(?P<label>{_STRESS_LABEL})\b",
    re.IGNORECASE,
)
_STRESS = re.compile(
    rf"\b(?P<label>{_STRESS_LABEL})\b"
    r"\s*(?:(?:of|is|to|at|should be|will be|set to)\s+|[:=]\s*)?"
    r"(?P<value>[+-]?(?:\d+(?:\.\d+)?|\.\d+))(?P<percent>\s*%)?(?!\w|\.\d)",
    re.IGNORECASE,
)
_EXCLUSIVE = re.compile(
    r"\b(?:(?:no|without|avoid|exclude|no room for)\s+|(?:should|must|can|do|does|will)(?:n't| not)\s+"
    r"(?:(?:be|have|include|allow|feature|contain|show|run)\s+)?)"
    r"(?:any\s+)?(?:(?:other|additional|competing|multiple|third[- ]party|paid|brand)\s+)*"
    r"(?:promotions?|promos?|sponsor(?:ship)?s?|advertisements?|ads?|brand deals?|brand integrations?)\b"
    r"(?:\s+(?:in|on|within)\s+(?:the\s+)?(?:same\s+)?(?:video|post|reel))?"
    r"|\b(?:exclusively promote (?:our|my|this) (?:product|brand)|exclusive (?:video|sponsorship)|only (?:our|one) (?:brand|sponsor|promotion)"
    r"|(?:the )?(?:only|sole) (?:paid )?(?:promo(?:tion)?|sponsor|advertisement|brand deal) (?:in|on|for) (?:the |this |each )?(?:same )?(?:video|post|reel))\b",
    re.IGNORECASE,
)
EXCLUSIVE_NOTE = "Confirm with each creator before booking. No other promotions may appear in the same video. This requirement is unverified."


def normalize(text):
    text = text.replace("\u2019", "'").replace("\u2212", "-")
    text = re.sub(r"(?<=[.!?;])(?=[A-Za-z])", " ", text)
    text = re.sub(r"\be[- ]sports\b", "esports", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(for|budget|target)(?=\d)", r"\1 ", text, flags=re.IGNORECASE)
    text = quantities(_WORDS.sub(lambda m: _SPELLINGS[m[0].lower()], text))
    _check_units(text)
    return text


def parts(text):
    """Separate view counts in either order, leaving all monetary values intact."""
    return _parts(normalize(text))


def _parts(text):
    hits = []
    for number in _AMOUNT.finditer(text):
        before = text[: number.start()]
        after = text[number.end() :]
        suffix = _VIEW_SUFFIX.match(after)
        prefix = _VIEW_LABEL.search(before)
        if not suffix and not prefix:
            continue
        if (
            re.search(r"[-\u20b9$]\s*$", before)
            or before.endswith(".")
            or re.match(r"\s*%|\.\d|[a-z]", after, re.IGNORECASE)
        ):
            raise ValueError(
                "Give a positive whole number of views without a currency sign."
            )
        try:
            value = money(number[0])[0]
        except ValueError as error:
            raise ValueError(
                "Check the view target. Use digits or units such as 1.5 million views."
            ) from error
        hits.append(
            (number.start(), number.end() + (suffix.end() if suffix else 0), value)
        )
    if len(hits) > 1:
        raise ValueError("Which single view target should I use?")
    if not hits:
        return text, None
    start, end, value = hits[0]
    return text[:start] + "the view goal" + text[end:], value


SAFER = r"\b(?:safer|conservative|reduce risk|lower risk|play it safe|less risky|prioriti[sz]e safety|trustworthy|reliable creators?|reliability over reach|safety over reach|trust over reach|low risk|risk[ -]averse|sacrifice (?:some )?reach for (?:safety|reliability))\b"
SMALL = r"\b(?:small(?:er)?|micro|nano)[ -]+(?:(?:esports|gaming|beauty|fitness|tech|travel|food|fashion|skincare|sports)[ -]+)?(?:creators?|influencers?|accounts?)\b"


def preferences(text):
    if re.search(
        r"\b(?:not|avoid|no|don't use|do not use)\s+(?:a\s+)?(?:balanced|growth|conservative|safer|trustworthy|reliable|low risk)\b",
        text,
        re.IGNORECASE,
    ):
        raise ValueError(
            "Which approach should I use? Choose Balanced, Growth or Conservative."
        )
    choices = [
        style
        for pattern, style in (
            (SAFER, "Conservative"),
            (r"\b(?:growth|maximi[sz]e (?:views|reach)|maximum reach)\b", "Growth"),
            (r"\bbalanced\b", "Balanced"),
        )
        if re.search(pattern, text, re.IGNORECASE)
    ]
    if len(choices) > 1:
        raise ValueError("Choose one approach. Balanced, Growth or Conservative?")
    updates = {"strategy": choices[0]} if choices else {}
    if re.search(SMALL, text, re.IGNORECASE):
        if re.search(
            r"\b(?:only|avoid|exclude|without|no|don't prefer|do not prefer|not)\s+"
            + SMALL,
            text,
            re.IGNORECASE,
        ):
            raise ValueError(
                "I can favor smaller creators. I cannot enforce an audience-size filter."
            )
        updates["prefer_small"] = True
    return updates


# Stop an exclusion at the next instruction, even in a single run-on sentence.
_EXCLUSIONS = re.compile(
    r"\b(?:avoid|without|exclude|block|no(?!\s+(?:more|less)\s+than)|do not include|don't include|stay away from|steer clear of|keep out|ban|skip)\s+"
    r"(?:(?:any\s+)?(?:creators?|influencers?|channels?)\s+(?:(?:who|that)\s+)?"
    r"(?:(?:have|has|are)\s+)?(?:promot(?:e[sd]?|ing)|featur(?:e[sd]?|ing)|endors(?:e[sd]?|ing)|posting|with|cover(?:s|ing)?)\s+)?"
    r"([^.;!?]+?)"
    r"(?=\s+(?:for|at|with|under|on|budget)\s+(?:a\s+)?(?:budget\b|inr|rs|₹|\d|the view goal)"
    r"|\s+for\s+(?:teens?|students?|children|gamers?|adults?|parents?|kids)\b"
    r"|(?:,\s*|\s+)(?:(?:and|but|also)\s+)*(?:only|include|allow|prefer|target|budget|expecting|spend|it can|avoid|exclude|without|no|aim for|the view goal)\b|[.;!?]|$)",
    re.IGNORECASE,
)
# Permission sets an upper bound. An exact booking request still needs review.
_POPULAR_CAP = re.compile(
    r"\b(?:(?:(?:allow|permit)\s+)?(?:up to|at most|no more than|a maximum of)|allow|permit)"
    r"\s+(?:one|1)\s+popular\s+(?:creator|influencer)\b"
    r"|\b(?:one|1)\s+popular\s+(?:creator|influencer)\s+(?:max|maximum)\b",
    re.IGNORECASE,
)
_COUNT_REQUEST = re.compile(
    r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+"
    r"(?:(?:popular|large|big|mega|top|major|small|smaller|micro|nano|esports|gaming)[ -]+)*"
    r"(?:creators?|influencers?|posts?|videos?|reels?|days?|weeks?|months?)\b",
    re.IGNORECASE,
)


def booking_terms(language):
    """Separate creator limits and sponsorship conditions before reading numbers."""
    language, exclusive = _EXCLUSIVE.subn(". ", language)
    if re.search(
        r"\b(?:not|never|don't|cannot|can't)\s+" + "(?:" + _POPULAR_CAP.pattern + ")",
        language,
        re.IGNORECASE,
    ):
        raise ValueError(
            "Should popular creators be allowed? I can set a maximum of one."
        )
    language, popular = _POPULAR_CAP.subn(" ", language)
    review = tuple(dict.fromkeys(m[0] for m in _COUNT_REQUEST.finditer(language)))
    language = _COUNT_REQUEST.sub(" ", language)
    return language, bool(exclusive), bool(popular), review


def _topics(language):
    from .discovery import audience_request
    from .products import product_topics

    blocked = []

    def remove(match):
        for part in re.split(r",|\s+(?:and|or)\s+", match[1], flags=re.IGNORECASE):
            phrase = re.sub(
                r"\s+(?:content|videos?|posts?|creators?|channels?)$",
                "",
                part.strip(),
                flags=re.IGNORECASE,
            )
            if phrase:
                blocked.append(phrase)
        return " "

    # Handle plain contrasts such as "gaming, not betting" without
    # interpreting negated booking or spending instructions as exclusions.
    language = re.sub(
        r"\bnot\s+(?=betting|gambling|violence|violent|adult|alcohol)",
        "avoid ",
        language,
        flags=re.IGNORECASE,
    )
    positive = _EXCLUSIONS.sub(remove, language)
    _, product = audience_request(positive.lower())
    excluded = {x.casefold() for x in blocked}
    topics = tuple(t for t in product_topics(product) if t not in excluded)
    return product, topics, tuple(dict.fromkeys(blocked))


@dataclass(frozen=True)
class Sentence:
    original: str
    language: str
    budget: int | None
    target: int | None
    stress: dict[str, float]
    exclusive_video: bool
    limit_popular: bool
    topics: tuple[str, ...]
    avoid: tuple[str, ...]
    strategy: str | None
    prefer_small: bool
    review: tuple[str, ...]

    def assumptions(self, base):
        return Assumptions(**{**base.model_dump(), **self.stress})

    def settings(self, profile=None, suggestions=()):
        """Preview the same filters used at booking, even before the user sets a budget."""
        profile = profile or {}
        avoid = list(dict.fromkeys([*profile.get("avoid", []), *self.avoid]))
        blocked = {term.casefold() for term in avoid}
        return {
            "topics": [
                t for t in dict.fromkeys(self.topics or suggestions) if t not in blocked
            ],
            "avoid": avoid,
            "strategy": self.strategy or profile.get("strategy", "Balanced"),
            "prefer_small": self.prefer_small or profile.get("prefer_small", False),
        }

    def brief(self, *, budget=None, target=1000000, profile=None, suggestions=()):
        """Resolve explicit instructions before confirmed settings or brand defaults."""
        limit = self.budget if self.budget is not None else budget
        if limit is None:
            raise ValueError("What is your maximum spend in rupees?")
        settings = self.settings(profile, suggestions)
        if not settings["topics"]:
            raise ValueError(
                "Which topic should I use? Try gaming, skincare or cooking."
            )
        return Brief(
            goal=self.original,
            budget=limit,
            target=self.target or target,
            exclusive_video=self.exclusive_video,
            limit_popular=self.limit_popular,
            **settings,
        )


def extract(text):
    """Read labels first, so a shock or view count can never become spend."""
    stress = {}

    def setting(match):
        label = match["label"].lower()
        field = (
            "shock"
            if label.startswith("topic")
            else "miss"
            if label.startswith("miss")
            else "dependence"
        )
        value = Decimal(match["value"]) / (100 if match["percent"] else 1)
        if not 0 <= value <= 1:
            raise ValueError(
                f"Use 0 to 1 for {label}, or a percentage from 0% to 100%."
            )
        if field in stress and stress[field] != float(value):
            raise ValueError(f"Give one value for {label}.")
        stress[field] = float(value)
        return ". "

    normalized = normalize(text)
    normalized = re.sub(
        r"\b(?:ages?|aged)\s+\d{1,2}(?:\s*(?:-|–|to)\s*\d{1,2})?\b|\b\d{1,2}(?:\s*(?:-|–|to)\s*\d{1,2})?[ -]year[ -]olds?\b",
        "audience",
        normalized,
        flags=re.IGNORECASE,
    )
    if re.search(
        r"\b(?:minus|negative|not|instead of|never)\s+(?:(?:inr|rs\.?|₹)\s*)?\d",
        normalized,
        re.IGNORECASE,
    ):
        raise ValueError(
            "Which amount should I use? Give a positive amount and remove alternatives."
        )
    language = _STRESS.sub(setting, normalized)
    language = _STRESS_AFTER.sub(setting, language)
    if re.search(
        r"\b(topic[ -]shock|miss probability|miss rate|repeat dependence)\b",
        language,
        re.IGNORECASE,
    ):
        raise ValueError(
            "Specify a stress setting as a number from 0 to 1, for example 'topic shock 0.5'."
        )
    if re.search(
        r"\b(?:don't spend|do not spend|never spend)\s+(?:(?:inr|rs\.?|₹)\s*)?\d",
        language,
        re.IGNORECASE,
    ):
        raise ValueError("Which amount should I use? Remove the amount you don't want.")
    if re.search(
        r"\d\s*(?:lakhs?|crores?|million|k|m|l)?\s*(?:or|to|[-–])\s*(?:₹\s*)?\d",
        language,
        re.IGNORECASE,
    ):
        raise ValueError(
            "Which single view target and budget should I use? Remove the range or alternative."
        )
    language, exclusive, popular, review = booking_terms(language)
    language, target = _parts(language)
    amounts = re.sub(
        r"\b(?:spf\s*\d+\+?|[345]g\b|(?:iphone|playstation|pixel|galaxy s)\s*\d{1,2}\b)",
        "",
        language,
        flags=re.IGNORECASE,
    )
    amounts = re.sub(
        r"\b(?:C\d+|P[a-f0-9]{12}|ps[45]|[a-z]+\d+[a-z]+\d*)\b",
        "",
        amounts,
        flags=re.IGNORECASE,
    )
    if re.search(
        r"\b(?:target|expected|desired|minimum)\s+views?\s*(?:of|is|:|=)?\s*[-+]",
        amounts,
        re.IGNORECASE,
    ):
        raise ValueError("Give a positive view target.")
    # Avoid treating product numbers and unrelated counts as a campaign budget.
    matches = list(_AMOUNT.finditer(amounts))
    if len(matches) > 1:
        raise ValueError(
            "I found more than one possible budget. Label one amount as budget and one as views."
        )
    budget = None
    if matches:
        number = matches[0]
        if re.match(
            r"\s*(?:posts?|videos?|days?|weeks?|months?|creators?|years?|followers?|impressions?)\b",
            amounts[number.end() :],
            re.IGNORECASE,
        ):
            raise ValueError(
                "Use a rupee budget and a target in views. Other counts cannot be used as a spending limit."
            )
        if (
            number[2]
            or len(number[1]) >= 4
            or re.search(
                r"[$\u20ac\u00a3\u20b9]|\b(?:inr|rs|rupees|spend|budget|usd|eur|gbp)\b",
                amounts,
                re.IGNORECASE,
            )
        ):
            budget = money(amounts)[0]
    if budget is None and re.search(
        r"\u20b9|\b(?:inr|rs|rupees|lakhs?|lacs?|crores?|million|thousand|usd|eur|gbp)\b",
        amounts,
        re.IGNORECASE,
    ):
        raise ValueError("Write the budget in digits, for example 6 lakh.")
    product, topics, blocked = _topics(language)
    # Only product context is useful to the optional topic classifier.
    product = _AMOUNT.sub(" ", product).replace("the view goal", " ")
    settings = preferences(language)
    return Sentence(
        original=text,
        language=product,
        budget=budget,
        target=target,
        stress=stress,
        exclusive_video=exclusive,
        limit_popular=popular,
        topics=topics,
        avoid=blocked,
        strategy=settings.get("strategy"),
        prefer_small=settings.get("prefer_small", False),
        review=review,
    )
