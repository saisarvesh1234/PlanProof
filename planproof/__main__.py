import argparse
import json
import sys
from pathlib import Path

from .data import freeze, prepare
from .evaluate import evaluate
from .guard import artifacts, guard
from .llm import Local, models
from .pipeline import SAMPLES, demonstrate, setup


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="PlanProof local planning")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd, help in {
        "doctor": "Inspect runtime and local model",
        "demo": "Run synthetic revision, approval and exports",
        "validate-data": "Build split and quality report",
        "train": "Fit on pre-tuning targets",
        "evaluate-tuning": "Score development weeks only",
        "reproduce": "Train, score tuning and export reports",
        "freeze": "Write hashes for team review before committing",
        "evaluate-final": "Locked official run only after submission",
    }.items():
        s = sub.add_parser(cmd, help=help, description=help)
        s.add_argument("--mode", choices=["demo", "competition"], default="demo")
        s.add_argument("--csv", type=Path, help="Single-snapshot public posts")
        s.add_argument("--mapping", type=Path)
        s.add_argument("--seed", type=int, default=27)
        if cmd == "evaluate-final":
            s.add_argument("--commit")
            s.add_argument("--submitted", action="store_true")
    a = parser.parse_args()
    cmd = a.cmd
    if cmd == "doctor":
        print(sys.version, "Local models", models())
        return
    if (a.mode == "competition") != bool(a.csv) or cmd == "demo" and a.csv:
        parser.error("Competition requires --csv. Demo accepts no real rows.")
    root = Path("runs") / a.mode
    if a.seed != 27:
        root = root / str(a.seed)
    args = (
        root,
        a.csv,
        a.seed,
        json.loads(a.mapping.read_text()) if a.mapping else None,
    )
    if cmd in ["freeze", "evaluate-final"] and not a.csv:
        parser.error("Competition only")
    if (root / "final").exists():
        parser.error("Final started. No more tuning or training.")
    if cmd == "evaluate-final":
        guard(root, a.commit, a.submitted)
    if cmd == "validate-data":
        prepare(*args)
        print((root / "quality.json").read_text())
        return
    if cmd == "freeze":
        freeze(Path("frozen.json"), artifacts(root))
        return
    x, tune, date, m = setup(*args, train=cmd in ["train", "reproduce"])
    if cmd == "train":
        print((root / "training-v2.json").read_text()[:800])
        return
    if cmd == "evaluate-final":
        if any(json.loads((root / "quality.json").read_text())["shortfalls"].values()):
            parser.error("Coverage shortfalls")
        available = models()
        if not available:
            parser.error("Local model required")
        out = root / "final"
        x, _, _, _ = prepare(*args, final=(a.commit, a.submitted))
        evaluate(x, date, m, SAMPLES[1], out, True, Local(available[0]))
        return
    if cmd in ("demo", "reproduce") and not a.csv:
        demonstrate(root, x, date, m[10])
    if cmd in ("evaluate-tuning", "reproduce"):
        report = evaluate(x, tune, m, SAMPLES[1 if a.csv else 0], root)
        print(json.dumps(report, default=int, indent=2))
        from .reports import summary

        summary(root, report)


if __name__ == "__main__":
    main()
