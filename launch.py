"""Run the local demo and manage only the inference child started here."""

import hashlib
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def dependencies():
    if sys.prefix == sys.base_prefix:
        raise SystemExit(
            "Use run_demo.bat or run launch.py with a virtual environment."
        )
    if not (3, 11) <= sys.version_info[:2] <= (3, 13):
        raise SystemExit("Install Python 3.11 to 3.13 and recreate .venv.")
    stamp = Path(sys.prefix) / "planproof-requirements.sha256"
    digest = hashlib.sha256(Path("requirements.txt").read_bytes()).hexdigest()
    required = (
        "streamlit",
        "pandas",
        "numpy",
        "scipy",
        "sklearn",
        "pydantic",
        "plotly",
        "reportlab",
        "pypdf",
    )
    if (
        not stamp.exists()
        or stamp.read_text() != digest
        or any(importlib.util.find_spec(name) is None for name in required)
    ):
        subprocess.run(
            [PY, "-m", "pip", "install", "-r", "requirements.txt"], check=True
        )
        stamp.write_text(digest)


def main():
    os.chdir(ROOT)
    args = sys.argv[1:]
    if "--public" in args:
        args.remove("--public")
        source = os.getenv("PLANPROOF_CSV") or "data/pilot.csv"
        if not Path(source).is_file():
            raise SystemExit(
                "Public data missing. Follow the public pilot steps in README.md."
            )
        os.environ["PLANPROOF_CSV"] = source
        if not any(a.startswith("--server.port") for a in args):
            args.append("--server.port=8502")
    elif not os.getenv("PLANPROOF_CSV"):
        os.environ.pop("PLANPROOF_CSV", None)
    dependencies()
    from planproof.llm import models
    from planproof.runtime import weights

    child = None
    try:
        active = models()
        path = weights()
        if not active and path.is_file() and not importlib.util.find_spec("llama_cpp"):
            print(
                "Restoring the local CPU inference binding for the existing weights.",
                flush=True,
            )
            install = subprocess.run(
                [
                    PY,
                    "-m",
                    "pip",
                    "install",
                    "--only-binary=:all:",
                    "--extra-index-url",
                    "https://abetlen.github.io/llama-cpp-python/whl/cpu",
                    "llama-cpp-python==0.3.18",
                ],
                check=False,
            )
            if install.returncode:
                print(
                    "Qwen binding unavailable. See README.md for CPU setup.", flush=True
                )
            importlib.invalidate_caches()
        if not active and path.is_file() and importlib.util.find_spec("llama_cpp"):
            print("Loading", path.name, flush=True)
            child = subprocess.Popen([PY, "-u", "local_model.py"])
            deadline = time.monotonic() + 60
            while child.poll() is None and time.monotonic() < deadline:
                if active := models():
                    break
                time.sleep(0.4)
        print(
            "Local models", active or "unavailable. Limited mode is ready.", flush=True
        )
        return subprocess.call([PY, "-m", "streamlit", "run", "app.py", *args])
    except KeyboardInterrupt:
        return 0
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            child.wait()


if __name__ == "__main__":
    sys.exit(main())
