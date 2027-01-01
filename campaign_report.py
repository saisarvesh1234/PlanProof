import zipfile
from io import BytesIO

import pandas as pd
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from campaign_replay import BUDGETS, NAMES, OUT, PROFILES


def replay_input(name):
    path = OUT / name
    if path.is_file():
        return path
    if (OUT / "model.txt").exists():
        raise SystemExit("Incomplete local replay. Finish campaign_replay.py first.")
    source = PdfReader("reports/PlanProof.pdf").attachments["PlanProof-sources.zip"][0]
    with zipfile.ZipFile(BytesIO(source)) as archive:
        return BytesIO(archive.read("reports/campaigns-120/" + name))


OUT.mkdir(exist_ok=True, parents=True)
df = pd.read_csv(replay_input("campaigns.csv"))
d = df[df.status == "PASS"].copy()
a = pd.read_csv(replay_input("allocations.csv"))
assert len(df) == df.id.nunique() == 120 and len(d) >= 100
assert not df.duplicated(["category", "budget", "date"]).any()
with zipfile.ZipFile(replay_input("campaign-pdfs.zip")) as z:
    assert len(z.namelist()) == len(d)
    for r in d.itertuples():
        pages = PdfReader(BytesIO(z.read(r.id + ".pdf"))).pages
        assert r.goal in " ".join(pages[0].extract_text().split())
        assert a.loc[a.campaign == r.id, "spend_INR"].sum() == r.spend
print("Verified", len(d), "campaign PDF and CSV pairs")


def stats(g):
    return {
        "n": len(g),
        "hits": int(g.target_met.sum()),
        "repairs": int(g.repair.sum()),
        "win": int((g.delta > 0).sum()),
        "tie": int((g.delta == 0).sum()),
        "loss": int((g.delta < 0).sum()),
        "avg": int(g.replay.mean()),
        "median": int(g.replay.median()),
        "followers": int(g.followers.mean()),
        "utilization": g.spend.sum() / g.budget.sum(),
        "prob": g.target_probability.mean(),
        "max_share": g.max_share.max(),
    }


print(stats(d))
print(
    d[d.replay < d.target][["id", "category", "replay", "target"]].to_string(
        index=False
    )
)
print(
    "repairs",
    len(d[d.repair]),
    "gained",
    int((d.replay > d.original_replay).sum()),
    "lost",
    int((d.replay < d.original_replay).sum()),
)
print(d.groupby("category")[["replay", "followers", "target_met", "repair"]].mean())
print(d.groupby("budget")[["replay", "followers", "target_met", "repair"]].mean())
print(d.nlargest(1, "delta")[["id", "delta"]], d.nsmallest(1, "delta")[["id", "delta"]])
c = Canvas(str(OUT / "PlanProof-120.pdf"), pagesize=(612, 792))
c.setTitle("PlanProof | 120 campaign replays")
navy = "#112D43"
teal = "#006D64"
muted = "#486078"


def rect(x, y, w, h, col):
    c.setFillColor(HexColor(col))
    c.rect(x, y, w, h, fill=1, stroke=0)


def txt(x, y, t, size=10, col=navy, bold=False, right=False):
    c.setFillColor(HexColor(col))
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    (c.drawRightString if right else c.drawString)(x, y, str(t))


def head(title, sub):
    rect(0, 672, 612, 120, navy)
    rect(0, 672, 9, 120, "#20B497")
    txt(
        36, 761, "PLANPROOF     /     SYNTHETIC DEVELOPMENT REPLAY", 10, "#82E7D6", True
    )
    txt(36, 719, title, 24, "#FFFFFF", True)
    txt(36, 692, sub, 10, "#D9E6EE")
    rect(36, 43, 540, 1, "#CFDCE4")
    txt(
        36,
        24,
        "PLANPROOF    /    Fictional creators and rates    /    No real campaign spend",
        9,
        muted,
    )
    txt(576, 24, f"{c.getPageNumber():02d}", 10, teal, True, True)


def row(y, cols, values, idx):
    rect(
        36,
        y - 8,
        540,
        24,
        navy if idx < 0 else ("#EDF4F6" if idx % 2 == 0 else "#FFFFFF"),
    )
    for j, (x, val) in enumerate(zip(cols, values)):
        txt(x, y, val, 9, "#FFFFFF" if idx < 0 else navy, j == 0 or idx < 0, j != 0)


def table(y, title, series):
    txt(36, y, title, 14, teal, True)
    cols = [44, 180, 236, 310, 384, 473, 565]
    row(
        y - 27,
        cols,
        ["Group", "Plans", "Hits", "Repairs", "Spend %", "Avg views", "Avg follower"],
        -1,
    )
    for i, (key, g) in enumerate(series):
        if g.empty:
            row(y - 52 - i * 25, cols, [key, 0, 0, 0, "n/a", "n/a", "n/a"], i)
            continue
        s = stats(g)
        row(
            y - 52 - i * 25,
            cols,
            [
                key,
                s["n"],
                s["hits"],
                s["repairs"],
                f"{s['utilization']:.1%}",
                f"{s['avg']:,}",
                f"{s['followers']:,}",
            ],
            i,
        )


s = stats(d)
head(
    "120 campaign replays",
    "Six briefs   /   Four budgets   /   Five weekly starts   /   28 days of follow-up",
)
for i, (key, val) in enumerate(
    [
        ("Checks passed", f"{len(d)}/120"),
        ("Reached target", f"{s['hits']}/{len(d)}"),
        ("Beat followers", f"{s['win']}/{len(d)}"),
        ("Repairs used", s["repairs"]),
    ]
):
    x = 36 + 137 * i
    rect(x, 586, 129, 64, "#E1F3EF")
    txt(x + 10, 627, key, 10, teal, True)
    txt(x + 10, 598, val, 20, navy, True)
txt(
    36,
    556,
    f"Mean replay views per plan were {s['avg']:,} versus {s['followers']:,} for the follower strategy.",
    11,
    navy,
    True,
)
txt(
    36,
    535,
    f"PlanProof won {s['win']} comparisons, tied {s['tie']} and lost {s['loss']}. Median plan reach was {s['median']:,} views.",
)
table(499, "Results by campaign", [(n, d[d.category == n]) for n in NAMES])
table(293, "Results by budget (INR)", [(f"{b:,}", d[d.budget == b]) for b in BUDGETS])
txt(
    36,
    120,
    "Hits count plans that reached the view target in the replay. Spend % is spend divided by budget.",
    9,
    muted,
)
txt(
    36,
    102,
    "Avg follower uses the same eligible creators, dates and budget, buying in descending follower order.",
    9,
    muted,
)
txt(
    36,
    84,
    "Weekly windows overlap. These scenarios reuse posts and cannot establish incremental real-world reach.",
    9,
    muted,
)
c.showPage()
head(
    "How to read the results",
    "Structured planning with model v2   /   No language-model calls or live approvals",
)
table(
    639, "Stress assumptions", [(name, d[d.profile == name]) for name, *_ in PROFILES]
)
txt(36, 444, "Miss probability / topic shock / repeat dependence", 10, navy, True)
for i, (name, miss, shock, dep) in enumerate(PROFILES):
    txt(
        36,
        425 - i * 15,
        f"{name}     {miss:.0%}  /  {shock:.2f}  /  {dep:.2f}",
        10,
        muted,
    )
txt(36, 332, "Method and checks", 14, teal, True)
for i, line in enumerate(
    [
        "Each brief and budget covers all five stress profiles, rotated across dates. Seeds run from 28 to 147.",
        "Target views equal the numeric INR budget. These are illustrative targets for a common comparison.",
        "Each plan uses 1,500 development and 1,500 confirmation scenarios. A repair needs a 3% gain in",
        "worst-decile views and at least 95% of the original mean on both sets of scenarios.",
        "Replay sums the first purchased posts per creator in the next 28 days. Missing posts earn zero.",
        "Checks cover allocation cost, budget, four or more creators, up to three posts each, the 35% cap,",
        "two mega creators at most, scenario totals, repair confirmation, CSV sums and readable PDFs.",
        f"The largest single creator share was {s['max_share']:.2%}. Mean predicted chance of target was {s['prob']:.1%}.",
        f"The actual target hit rate in this synthetic replay was {s['hits'] / len(d):.1%}.",
        "These runs exercise the planner and exports. They do not measure UI, login or Qwen performance.",
        "Use campaigns.csv for exact inputs and outcomes. Match each ID to allocations.csv and its PDF.",
    ]
):
    txt(36, 309 - i * 17, line, 10)
txt(36, 98, "Forecast model SHA-256", 9, teal, True)
txt(
    36,
    81,
    replay_input("model.txt").read_text()
    if (OUT / "model.txt").is_file()
    else replay_input("model.txt").read().decode(),
    9,
    muted,
)
c.showPage()
for name in NAMES:
    g = df[df.category == name]
    head(name, g.iloc[0].goal)
    cols = [42, 125, 191, 252, 312, 395, 480, 564]
    row(
        635,
        cols,
        [
            "ID",
            "Start",
            "Budget",
            "Spend",
            "Repair",
            "Replay",
            "Followers",
            "Difference",
        ],
        -1,
    )
    for i, r in enumerate(g.itertuples()):
        vals = [r.id, r.date[5:], f"{r.budget / 1000:g}k"]
        if r.status == "PASS":
            vals += [
                f"{r.spend / 1000:g}k",
                "Yes" if r.repair else "No",
                f"{r.replay:,.0f}",
                f"{r.followers:,.0f}",
                f"{r.delta:+,.0f}",
            ]
        else:
            vals += ["FAIL"]
        row(610 - i * 25, cols, vals, i)
    txt(
        36,
        98,
        "Starts are month-day in 2024. Budget and spend are in thousands of INR. Reach is in views.",
        9,
        muted,
    )
    txt(
        36,
        80,
        "Difference compares replay views with the follower strategy. See campaigns.csv for any failure details.",
        9,
        muted,
    )
    c.showPage()
c.save()
assert len(PdfReader(OUT / "PlanProof-120.pdf").pages) == 8
print("Summary PDF verified")
