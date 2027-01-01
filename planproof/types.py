from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .data import TOPICS

POPULAR_THRESHOLD = 50_000
POPULAR_RULE = f"At most one creator with {POPULAR_THRESHOLD:,} or more followers"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Brief(Strict):
    goal: str = Field(min_length=3, max_length=500)
    topics: list[str] = Field(min_length=1)
    avoid: list[str] = []
    strategy: Literal["Balanced", "Growth", "Conservative"] = "Balanced"
    include: list[str] = []
    exclude: list[str] = []
    prefer_small: bool = False
    limit_popular: bool = False
    exclusive_video: bool = False
    budget: int = Field(default=1000000, gt=0, le=100000000, strict=True)
    target: int = Field(default=1000000, gt=0, strict=True)

    @field_validator("goal", mode="before")
    @classmethod
    def clean_goal(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("topics")
    @classmethod
    def known(cls, v):
        if set(v) - set(TOPICS):
            raise ValueError("Choose supported topics")
        return v


class Prediction(Strict):
    usual: float
    central: float
    low: float
    high: float


class Audit(Strict):
    risk: float
    spike: float
    gap: int
    drift: float
    flags: list[str]
    burst: float = 0.0
    surge: float = 0.0


class Decision(Strict):
    action: str
    evidence: list[str]
    reason: str


class Candidate(Strict):
    creator: str
    followers: int
    price: int
    topic: str
    fit: float
    trend: float
    forecast: Prediction
    audit: Audit
    decision: Decision
    score: float
    delivery: tuple[float, float, float] = (1.0, 1.0, 1.0)


class Allocation(Strict):
    posts: dict[str, int]
    spend: int


class Assumptions(Strict):
    miss: float = Field(default=0.07, ge=0, le=1)
    shock: float = Field(default=0.32, ge=0, le=1)
    dependence: float = Field(default=0.5, ge=0, le=1)
    n: int = Field(default=1500, ge=1000)
    seed: int = 27


class Simulation(Strict):
    mean: float
    median: float
    p10: float
    p90: float
    success: float
    worst: float
    shortfall: float
    exposure: dict[str, int]
    downside: dict[str, float]
    expected: dict[str, float]
    totals: list[float]


class Plan(Strict):
    brief: Brief
    mode: str
    date: str
    model: str
    pool: list[Candidate]
    original: Allocation
    alternative: Allocation
    before: Simulation
    after: Simulation
    accepted: bool
    assumptions: Assumptions
    usage: list[dict]

    @property
    def chosen(self):
        return self.alternative if self.accepted else self.original

    @property
    def popular_summary(self):
        booked = sum(
            c.creator in self.chosen.posts and c.followers >= POPULAR_THRESHOLD
            for c in self.pool
        )
        return f"{POPULAR_RULE} / {booked} booked"

    @property
    def stats(self):
        return self.after if self.accepted else self.before


class Version(Strict):
    id: int
    campaign: str
    plan: Plan
    approved: str | None
    created: str
