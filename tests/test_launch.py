import hashlib
import io
import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

import launch
from planproof import bootstrap, discovery, downloads, llm, runtime


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PLANPROOF_CSV", raising=False)
    monkeypatch.delenv("PLANPROOF_GGUF", raising=False)
    monkeypatch.setattr(downloads.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        downloads.urllib.request, "urlopen", Mock(side_effect=AssertionError)
    )


def test_first_launch_then_cached_launch(monkeypatch):
    calls = []
    pilot = bootstrap.PILOT_CSV
    monkeypatch.setattr(discovery, "PILOT", hashlib.sha256(b"pilot").hexdigest())
    monkeypatch.setattr(bootstrap, "pilot_sources", Mock())

    def step(message, *args):
        calls.append(args)
        if args == ("import_youniverse.py",):
            pilot.parent.mkdir()
            pilot.write_bytes(b"pilot")
            Path("data/source.json").touch()
        elif args[:3] == ("-m", "planproof", "train"):
            bootstrap.BASE.mkdir(parents=True)
            (bootstrap.BASE / "split.json").write_text(
                json.dumps({"fingerprint": discovery.PILOT})
            )
            for name in ("split.json", "training-v2.json", "intel-v2.pkl"):
                (bootstrap.BASE / name).touch()
        elif args == ("-m", "planproof.discovery", "--full"):
            discovery.EXTRA.parent.mkdir()
            discovery.EXTRA.touch()
            (bootstrap.EXPERIMENTS / "source.json").write_text(
                json.dumps({"sha256": downloads.FULL_SHA})
            )
        elif args == ("-m", "planproof.forecast_trial"):
            bootstrap.V3.mkdir()
            (bootstrap.V3 / "result.json").write_text('{"keep": true}')
            (bootstrap.V3 / "candidate.pkl").touch()
            (bootstrap.V3 / "selection.json").touch()
        else:
            pytest.fail(str(args))

    monkeypatch.setattr(bootstrap, "step", step)
    args = []
    assert bootstrap.configure(args)
    assert args == ["--server.port=8502"]
    assert Path(os.environ["PLANPROOF_CSV"]) == pilot
    assert len(calls) == 4
    args = ["--public", "--server.port", "9000"]
    assert bootstrap.configure(args)
    assert args == ["--server.port", "9000"]
    assert len(calls) == 4


def test_explicit_modes_preserve_user_choices(monkeypatch):
    monkeypatch.setattr(bootstrap, "prepare_public", Mock(side_effect=AssertionError))
    monkeypatch.setenv("PLANPROOF_CSV", "custom.csv")
    Path("custom.csv").touch()
    assert bootstrap.configure([])
    assert os.environ["PLANPROOF_CSV"] == "custom.csv"
    args = ["--demo"]
    assert not bootstrap.configure(args)
    assert not args and "PLANPROOF_CSV" not in os.environ
    with pytest.raises(ValueError):
        bootstrap.configure(["--demo", "--public"])


def test_no_writes_to_sealed_or_unrelated_workspace(monkeypatch):
    monkeypatch.setattr(bootstrap, "step", Mock(side_effect=AssertionError))
    (bootstrap.BASE / "final").mkdir(parents=True)
    with pytest.raises(ValueError, match="sealed"):
        bootstrap.configure([])
    (bootstrap.BASE / "final").rmdir()
    pilot = bootstrap.PILOT_CSV
    pilot.parent.mkdir()
    pilot.write_bytes(b"custom data")
    with pytest.raises(ValueError, match="Unexpected"):
        bootstrap.configure([])
    assert pilot.read_bytes() == b"custom data"


def test_verify_range_and_use_cache(monkeypatch):
    response = io.BytesIO(b"cd")
    response.headers = {"Content-Range": "bytes 2-3/100"}
    urlopen = Mock(return_value=response)
    monkeypatch.setattr(downloads.urllib.request, "urlopen", urlopen)
    target = Path("archive")
    digest = hashlib.sha256(b"abcd").hexdigest()
    for _ in range(2):
        downloads.fetch(downloads.VIDEOS, target, 2, digest, prefix=b"ab", ranged=True)
        assert target.read_bytes() == b"cd"
    assert urlopen.call_count == 1
    assert urlopen.call_args.args[0].get_header("Range") == "bytes=2-3"


@pytest.mark.parametrize("content", [b"x", b"xx", b"ok!"])
def test_failed_download_never_replaces_previous_file(monkeypatch, content):
    target = Path("weights")
    target.write_bytes(b"old")
    urlopen = Mock(side_effect=lambda *args, **kwargs: io.BytesIO(content))
    monkeypatch.setattr(downloads.urllib.request, "urlopen", urlopen)
    with pytest.raises(OSError):
        downloads.fetch(downloads.QWEN, target, 2, hashlib.sha256(b"ok").hexdigest())
    assert urlopen.call_count == 3
    assert target.read_bytes() == b"old"
    assert list(Path.cwd().iterdir()) == [target.resolve()]


@pytest.mark.parametrize("mode", ["public", "demo", "external", "custom"])
def test_qwen_auto_setup_and_limited_fallback(monkeypatch, tmp_path, mode):
    monkeypatch.setattr(launch, "ROOT", tmp_path)
    monkeypatch.setattr(launch, "dependencies", Mock())
    monkeypatch.setattr(bootstrap, "prepare_public", Mock())
    monkeypatch.setattr(
        launch.sys, "argv", ["launch.py", "--demo"] if mode == "demo" else ["launch.py"]
    )
    monkeypatch.setattr(
        llm, "models", lambda: ["existing"] if mode == "external" else []
    )
    if mode == "custom":
        monkeypatch.setenv("PLANPROOF_GGUF", str(tmp_path / "custom.gguf"))
    monkeypatch.setattr(runtime, "weights", lambda: tmp_path / "qwen.gguf")
    monkeypatch.setattr(downloads, "qwen", Mock(side_effect=OSError("offline")))
    start = Mock(return_value=0)
    monkeypatch.setattr(launch.subprocess, "call", start)
    assert launch.main() == 0
    assert downloads.qwen.call_count == (mode == "public")
    assert "app.py" in start.call_args.args[0]


def test_incomplete_existing_model_is_preserved(monkeypatch):
    monkeypatch.setattr(bootstrap, "step", Mock(side_effect=AssertionError))
    bootstrap.BASE.mkdir(parents=True)
    model = bootstrap.BASE / "intel-v2.pkl"
    model.write_bytes(b"saved model")
    with pytest.raises(ValueError, match="Incomplete saved pilot"):
        bootstrap.prepare_public()
    assert model.read_bytes() == b"saved model"


def test_existing_split_is_checked_before_downloading(monkeypatch):
    monkeypatch.setattr(bootstrap, "step", Mock(side_effect=AssertionError))
    bootstrap.BASE.mkdir(parents=True)
    (bootstrap.BASE / "split.json").write_text('{"fingerprint":"custom"}')
    with pytest.raises(ValueError, match="different dataset"):
        bootstrap.prepare_public()
