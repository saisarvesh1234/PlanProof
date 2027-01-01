"""Rebuild the public development results in a fresh checkout only."""

import subprocess
import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    for folder in ("data", "runs/competition", "runs/experiments"):
        path = root / folder
        if path.exists() and any(path.iterdir()):
            raise SystemExit(f"{folder} already contains files. Use a fresh checkout.")
    for args in (
        ["import_youniverse.py"],
        [
            "-m",
            "planproof",
            "reproduce",
            "--mode",
            "competition",
            "--csv",
            "data/pilot.csv",
        ],
        ["-m", "planproof.discovery", "--full"],
        ["-m", "planproof.forecast_trial"],
    ):
        subprocess.run([sys.executable, "-B", *args], cwd=root, check=True)


if __name__ == "__main__":
    main()
