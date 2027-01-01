"""Pinned public inputs for the local demo. Never download trained Python objects."""

import hashlib
import http.client
import os
import tempfile
import time
import urllib.request
from pathlib import Path

ZENODO = "https://zenodo.org/records/4650046/files/"
VIDEOS = ZENODO + "yt_metadata_en.jsonl.gz"
BLOCK = 100 * 1024**2
FULL_SHA = "d5ea33eff48748068d043a3f94a6250696efd34295c565ea9c62c4e3365b04fe"
QWEN = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf"


def fetch(url, path, size, sha, *, prefix=b"", ranged=False):
    """Stream a bounded response, keeping the previous file until validation passes."""
    if path.is_file() and path.stat().st_size == size:
        with path.open("rb") as source:
            if (
                hashlib.file_digest(source, lambda: hashlib.sha256(prefix)).hexdigest()
                == sha
            ):
                return path
    path.parent.mkdir(parents=True, exist_ok=True)
    span = f"{len(prefix)}-{len(prefix) + size - 1}"
    req = urllib.request.Request(
        url, headers={"Range": "bytes=" + span} if ranged else {}
    )
    for attempt in range(3):
        print(
            f"Downloading {path.name} ({size / 1024**2:.1f} MiB), attempt {attempt + 1}/3",
            flush=True,
        )
        tmp = None
        try:
            with urllib.request.urlopen(req, timeout=180) as response:
                if ranged and not response.headers.get("Content-Range", "").startswith(
                    f"bytes {span}/"
                ):
                    raise OSError(f"Expected byte range {span}")
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
                    tmp = Path(out.name)
                    digest = hashlib.sha256(prefix)
                    total = 0
                    while total < size:
                        chunk = response.read(min(1024**2, size - total))
                        if not chunk:
                            raise OSError(f"Incomplete download ({total}/{size} bytes)")
                        out.write(chunk)
                        digest.update(chunk)
                        total += len(chunk)
                        if total % (32 * 1024**2) == 0:
                            print(f"  {path.name} {total / size:.0%}", flush=True)
                    if response.read(1) or digest.hexdigest() != sha:
                        raise OSError("Size or SHA-256 mismatch")
            os.replace(tmp, path)
            return path
        except (OSError, http.client.HTTPException) as exc:
            if attempt == 2:
                raise OSError(f"Cannot download {path.name} from {url}: {exc}") from exc
            print(f"Retrying {path.name} after {exc}", flush=True)
            time.sleep(2**attempt)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)


def pilot_sources():
    channels = fetch(
        ZENODO + "df_channels_en.tsv.gz",
        Path("data/channels.gz"),
        5960728,
        "bdc74b72880f000a8b452f69e586c14be89061feb9d0219628e7bc40b9662634",
    )
    videos = fetch(
        VIDEOS,
        Path("data/videos.gz"),
        BLOCK,
        "d63fe985b1bc490b6935d722233d4e2856d53221fff0cb98ad4e41855bd91e30",
        ranged=True,
    )
    return channels, videos


def qwen(path):
    return fetch(
        QWEN,
        path,
        491400032,
        "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
    )
