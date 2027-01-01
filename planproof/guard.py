import json
import subprocess

from .data import digest


def artifacts(root):
    return {
        f: digest((root / f).read_bytes())
        for f in ("split.json", "training-v2.json", "intel-v2.pkl")
    }


def guard(root, commit, submitted):
    if not submitted or not commit or len(commit) != 40:
        raise ValueError("Requires submitted full commit ID and explicit confirmation")

    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    if git("rev-parse", "HEAD") != commit or git("status", "--porcelain"):
        raise ValueError("Commit mismatch or dirty repository")
    if json.loads(git("show", "HEAD:frozen.json")) != artifacts(root):
        raise ValueError("Frozen artifacts mismatch")
    if (root / "final").exists():
        raise ValueError("Final already started")
