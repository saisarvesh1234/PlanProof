"""Prepare the fixed public development workspace on first launch."""

import json
import os
import subprocess
import sys
from pathlib import Path

from .downloads import FULL_SHA, pilot_sources

PILOT_CSV = Path("data/pilot.csv")
BASE = Path("runs/competition")
EXPERIMENTS = Path("runs/experiments")
V3 = EXPERIMENTS / "forecast-v3"


def step(message, *args):
    print(message, flush=True)
    subprocess.run([sys.executable, "-B", "-u", *args], check=True)


def prepare_public():
    from .data import digest
    from .discovery import EXTRA, PILOT

    if (BASE / "final").exists():
        raise ValueError("This workspace is sealed. Use a fresh copy for the demo.")
    split = BASE / "split.json"
    if split.is_file() and json.loads(split.read_text()).get("fingerprint") != PILOT:
        raise ValueError(
            "This workspace belongs to a different dataset. Use a clean checkout."
        )
    pilot_files = [
        (BASE / name).is_file() for name in ("training-v2.json", "intel-v2.pkl")
    ]
    if (any(pilot_files) or (V3 / "selection.json").exists()) and not (
        split.is_file() and all(pilot_files)
    ):
        raise ValueError(
            "Incomplete saved pilot. Use a clean checkout to preserve the existing run."
        )
    if not PILOT_CSV.is_file():
        step("Preparing the YouNiverse public pilot...", "import_youniverse.py")
    if digest(PILOT_CSV.read_bytes()) != PILOT:
        raise ValueError(
            "Unexpected data/pilot.csv. Use a clean checkout for the public demo."
        )
    if not all(pilot_files):
        step(
            "Training the pilot models...",
            "-m",
            "planproof",
            "train",
            "--mode",
            "competition",
            "--csv",
            str(PILOT_CSV),
        )
    meta = EXPERIMENTS / "source.json"
    if not (
        EXTRA.is_file()
        and meta.is_file()
        and json.loads(meta.read_text()).get("sha256") == FULL_SHA
    ):
        if (V3 / "selection.json").exists():
            raise ValueError(
                "Missing or changed v3 training data. Use a clean checkout."
            )
        if not Path("data/source.json").is_file():
            step("Restoring pilot metadata...", "import_youniverse.py")
        else:
            pilot_sources()
        step(
            "Preparing the expanded development data...",
            "-m",
            "planproof.discovery",
            "--full",
        )
    if not (V3 / "result.json").is_file():
        step(
            "Training and checking the v3 forecast on development data...",
            "-m",
            "planproof.forecast_trial",
        )
    result = json.loads((V3 / "result.json").read_text())
    if result.get("keep") is not True and result.get("keep") is not False:
        raise ValueError("Invalid v3 selection result. Use a clean checkout.")
    if not result["keep"]:
        print("v3 did not qualify. Using the original pilot model.", flush=True)
    elif not all((V3 / name).is_file() for name in ("selection.json", "candidate.pkl")):
        raise ValueError("Incomplete v3 model. Use a clean checkout.")
    else:
        print(
            "Public development data prepared. The dashboard will verify v3 on Latest.",
            flush=True,
        )


def configure(args):
    """Consume launcher flags and leave all Streamlit arguments intact."""
    demo = "--demo" in args
    if demo and "--public" in args:
        raise ValueError("Choose either --demo or --public.")
    args[:] = [a for a in args if a not in ("--demo", "--public")]
    if demo:
        os.environ.pop("PLANPROOF_CSV", None)
        return False
    source = Path(os.getenv("PLANPROOF_CSV") or PILOT_CSV)
    if source.resolve() == PILOT_CSV.resolve():
        prepare_public()
    elif not source.is_file():
        raise ValueError(f"PLANPROOF_CSV not found: {source}")
    os.environ["PLANPROOF_CSV"] = str(source)
    if not any(a == "--server.port" or a.startswith("--server.port=") for a in args):
        args.append("--server.port=8502")
    return True
