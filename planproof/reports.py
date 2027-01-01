from io import BytesIO
from pathlib import Path

import pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


def inr(n):
    s = str(int(n))
    parts = []
    while len(s) > 3:
        parts.insert(0, s[-3:])
        s = s[:-3]
        break
    while len(s) > 2 and parts:
        parts.insert(0, s[-2:])
        s = s[:-2]
    return "₹" + ",".join([s, *parts])


def label(mode):
    return "SYNTHETIC DEMO" if mode == "demo" else "PUBLIC DATA"


def table(p, *, people=None):
    rows = []
    for c in p.pool:
        n = p.chosen.posts.get(c.creator, 0)
        if n:
            rows.append(
                {
                    "source": label(p.mode),
                    "creator": c.creator,
                    "topic": c.topic,
                    "posts": n,
                    "unit_INR": c.price,
                    "spend_INR": c.price * n,
                    "expected_views": round(p.stats.expected[c.creator]),
                    "low_per_post": round(c.forecast.low),
                    "high_per_post": round(c.forecast.high),
                }
            )
    frame = pd.DataFrame(rows)
    if people and people.names:
        frame.insert(2, "fictional_name", frame.creator.map(people.name))
    return frame


def scenarios(p):
    return pd.DataFrame(
        {
            "source": label(p.mode),
            "scenario": range(len(p.before.totals)),
            "original": p.before.totals,
            "candidate": p.after.totals,
        }
    )


def document(mode, title):
    paths = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in paths:
        if Path(path).exists():
            font = TTFont("Report", path)
            if 8377 in font.face.charWidths:
                break
    else:
        raise ValueError("Install DejaVu Sans with rupee glyph")
    pdfmetrics.registerFont(font)
    buf = BytesIO()
    c = Canvas(buf, pagesize=A4)

    def header():
        c.setFillColorRGB(0.05, 0.16, 0.24)
        c.rect(0, 740, 596, 102, fill=1, stroke=0)
        c.setFillColorRGB(0.45, 0.94, 0.81)
        c.setFont("Report", 11)
        c.drawString(38, 804, "PLANPROOF     /     " + label(mode))
        c.setFillColorRGB(1, 1, 1)
        c.setFont("Report", 21)
        c.drawString(38, 765, title)
        c.setFillColorRGB(0.05, 0.16, 0.24)

    header()
    y = 708

    def line(text, size=11):
        nonlocal y
        s = str(text)
        while True:
            if y < 45:
                c.showPage()
                header()
                y = 708
            n = len(s)
            while pdfmetrics.stringWidth(s[:n], "Report", size) > 516:
                n -= 1
            if n < len(s):
                n = max(s.rfind(" ", 0, n), 1) if " " in s[:n] else n
            c.setFont("Report", size)
            c.drawString(38, y, s[:n])
            y -= size + 9
            s = s[n:].strip()
            if not s:
                break

    def end():
        c.save()
        return buf.getvalue()

    return line, end


def pdf(p, *, people=None):
    show = people.display if people else str
    line, end = document(p.mode, "Campaign decision   /   " + p.date)
    if people and people.names:
        line("All creator names are fictional aliases.")
    line(show(p.brief.goal), 15)
    if p.brief.limit_popular:
        line(p.popular_summary)
    if p.brief.exclusive_video:
        from .briefing import EXCLUSIVE_NOTE

        line(EXCLUSIVE_NOTE)
    if p.brief.avoid:
        line("Recent caption exclusions: " + ", ".join(p.brief.avoid))
    line(
        f"Strategy: {p.brief.strategy} / Prefer smaller creators: {p.brief.prefer_small}"
    )
    if p.brief.include or p.brief.exclude:
        line(
            "Required: "
            + (", ".join(map(show, p.brief.include)) or "none")
            + " / Excluded: "
            + (", ".join(map(show, p.brief.exclude)) or "none")
        )
    line(
        f"Budget {inr(p.brief.budget)}     Spend {inr(p.chosen.spend)}     Remaining {inr(p.brief.budget - p.chosen.spend)}"
    )
    line(
        f"Simulated mean {p.stats.mean:,.0f} views      P10 {p.stats.p10:,.0f}      P90 {p.stats.p90:,.0f}"
    )
    line(
        f"Chance of reaching {p.brief.target:,} views   {p.stats.success:.1%}     Worst tenth {p.stats.worst:,.0f}"
    )
    line("Repair adopted" if p.accepted else "Original retained")
    line(
        f"Assumptions   {p.assumptions.n} trials    Miss {p.assumptions.miss:.0%}    Topic shock {p.assumptions.shock:.2f}    Dependence {p.assumptions.dependence:.2f}"
    )
    line(
        "Creator / topic             Posts × rate            Cost             Expected views",
        12,
    )
    for r in table(p).itertuples():
        line(
            f"{show(r.creator)}   {r.topic}       {r.posts} × {inr(r.unit_INR)}       {inr(r.spend_INR)}       {r.expected_views:,}"
        )
    line(
        "Fictional prices. Simulations are hypothetical. Approval records intent only."
    )
    return end()


def summary(root, r):
    line, end = document(r["mode"], "Tuning results   /   development only")
    m = r["seen10"]
    line("Influencer Intel   /   log ratio", 15)
    line("   ".join(f"{k} {v:.4g}" for k, v in m.items() if k != "paired"))
    line("Trend Scout   /   mean hits out of ten", 15)
    line("   ".join(f"{k} {v:.2f}" for k, v in r["trend_mean"].items()))
    line("Audit   /   catches over twenty draws", 15)
    for k, v in r["audit"].items():
        line(k + "   " + str(v))
    line("Realized replay views   /   five planning dates", 15)
    for k, v in r["totals"].items():
        line(f"{k}    {v:,}")
    for k, v in r["comparisons"].items():
        line(
            f"{k}    95% interval [{v['lo']:,.0f}, {v['hi']:,.0f}]    {v['verdict']}",
            10,
        )
    line(
        "Development only. No official results. Replay measures historical posts, not incremental lift.",
        10,
    )
    (root / "tuning-v2.pdf").write_bytes(end())
    import json

    from pypdf import PdfReader, PdfWriter

    quality = json.loads((root / "quality.json").read_text())
    lock = json.loads((root / "split.json").read_text())
    train = json.loads((root / "training-v2.json").read_text())["metrics"]["10"]
    line, end = document(r["mode"], "Spend It Right   /   development report")
    line("01    Data and time boundaries", 15)
    if r["mode"] == "demo":
        line(
            "Synthetic generator with 320 fictional creators and 144 dated posts each. These numbers cannot establish real-world lift."
        )
    elif (
        lock["fingerprint"]
        == "0ea2411b160b049b896fb35f5ecbde67278da9d99fcf1b48aad3bccbd1faf43a"
    ):
        line(
            "Ribeiro & West, YouNiverse v1.1, doi.org/10.5281/zenodo.4650046 (CC BY 4.0). First 100 MiB, titles from October 2017, joined to channel subscribers. The prefix is a convenience sample."
        )
    line(
        f"{quality['creators40']} creators with 40+ posts, {quality['days']} days, {quality['bands']} bands, {quality['topics']} observed topic labels. Seed {lock['seed']}. Reserved {len(lock['unseen'])} creators."
    )
    line(
        f"Tuning begins {lock['tune']}. Outcomes from {lock['test']} onward withheld. Snapshot cutoff uses the earliest collection day minus 30 days. Results enter features after seven days."
    )
    line("02    Predict reach from prior results", 15)
    line(
        f"Trained gradient boosted trees on {train['training']:,} posts using rolling log performance, cadence, volatility and topic consistency. Calibrated residual scale on {train['calibration']:,} later posts."
    )
    if m:
        line(
            f"On {m['n']:,} tuning posts, absolute log-ratio error was {m['mae']:.4f} vs {m['zero']:.4f} for the prior ten-post median. The 80% range covered {m['coverage']:.1%}. Widths on page two use log units."
        )
    line("03    Replay and decision", 15)
    line(r["brief"]["goal"])
    line(
        "The optimizer balances central and low forecasts, audit evidence, trend growth and concentration under whole-post limits. A repair must improve worst-decile views by 3% while retaining 95% of mean views on two paired simulation banks."
    )
    for day, d in r["dates"].items():
        line(
            f"{day}    Pool {d['eligible']}    Plan {d.get('full', 'n/a')}    Followers {d.get('followers', 'n/a')}    Trend hits {d['trend']['hits']}",
            10,
        )
    line("04    Limits", 15)
    line(
        "Overlapping windows may score the same post more than once. Sparse title matches and outliers limit inference. Topic substitutions use previously unseen labels and can be easier than natural shifts. Simulated misses and shared shocks are assumptions."
    )
    line(
        "Tuning only. No official unseen-creator or language-model comparison yet. No funds transferred."
    )
    writer = PdfWriter()
    for data in (end(), (root / "tuning-v2.pdf").read_bytes()):
        writer.append(PdfReader(BytesIO(data)))
    if len(writer.pages) > 5:
        raise ValueError("Report exceeds five pages")
    writer.write(str(root / "report-v2.pdf"))
