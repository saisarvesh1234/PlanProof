from io import BytesIO

import numpy as np
import pandas as pd
import pytest
from pypdf import PdfReader

from planproof.data import prepare
from planproof.optimizer import validate
from planproof.reports import pdf
from planproof.simulation import build
from planproof.types import Assumptions, Audit, Brief, Candidate, Decision, Prediction


def test_diversification_repair(monkeypatch):
    # Equal rates, two nearly equal audience pools with independent topic shocks.
    pool = [
        Candidate(
            creator=str(i),
            price=5000,
            followers=8000,
            topic="tea" if i < 6 else "coffee",
            fit=1,
            trend=1,
            forecast=Prediction(central=1000, low=950, high=1050, usual=1000),
            audit=Audit(risk=0, spike=0, gap=0, drift=0, flags=[]),
            decision=Decision(action="balance", evidence=[], reason="test"),
            score=1000 if i < 6 else 800,
        )
        for i in range(12)
    ]
    monkeypatch.setattr("planproof.simulation.candidates", lambda *args: pool)
    p = build(
        None,
        pd.Timestamp("2020-01-01"),
        Brief(goal="test coffee", topics=["coffee", "tea"], budget=30000),
        {"lock": {"mode": "demo"}, "errors": np.arange(-2, 3)},
        Assumptions(miss=0, shock=0.8),
        groups={},
    )
    assert p.accepted and len(p.stats.exposure) == 2
    assert validate(p.chosen.posts, pool, p.brief.budget) == p.chosen
    assert (
        p.after.worst >= p.before.worst * 1.03 and p.after.mean >= p.before.mean * 0.95
    )
    # Stress export pagination with 90 explicitly synthetic rows.
    p.pool = [pool[0].model_copy(update={"creator": str(i)}) for i in range(90)]
    p.chosen.posts = {str(i): 1 for i in range(90)}
    p.stats.expected = {str(i): 1000 for i in range(90)}
    pages = PdfReader(BytesIO(pdf(p))).pages
    assert len(pages) > 1 and all(
        "SYNTHETIC DEMO" in page.extract_text() for page in pages
    )
    assert "89   tea" in pages[-1].extract_text()


def test_refuse_raw_final(tmp_path):
    with pytest.raises(ValueError):
        prepare(tmp_path, final=True)


def test_paused_final(monkeypatch, tmp_path):
    from planproof.guard import guard

    monkeypatch.setattr(
        "subprocess.check_output",
        lambda args, **kw: "f" * 40 if "rev-parse" in args else "changed",
    )
    with pytest.raises(ValueError, match="dirty"):
        guard(tmp_path, "f" * 40, True)
