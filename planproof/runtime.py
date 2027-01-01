import os
from pathlib import Path


def weights():
    if name := os.getenv("PLANPROOF_GGUF"):
        return Path(name).expanduser().resolve()
    return Path(__file__).resolve().parents[1] / "runs" / "qwen.gguf"


def model_id(path):
    return "Qwen2.5-0.5B-Instruct-Q4_K_M" if path.name == "qwen.gguf" else path.stem
