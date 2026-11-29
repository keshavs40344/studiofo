"""Tests for the optional C++20 native media worker adapter."""

import json
import subprocess
from pathlib import Path

from aevora_studio.integrations.native_media import NativeMediaWorker


def test_native_worker_is_optional_when_binary_is_absent(tmp_path: Path) -> None:
    worker = NativeMediaWorker(executable=tmp_path / "missing-worker")
    assert worker.available is False
    assert worker.capabilities()["status"] == "OPTIONAL_NATIVE_BINARY_NOT_BUILT"
    assert worker.create_proxy(tmp_path / "missing.mp4", tmp_path / "proxy.mp4")["status"] == "INPUT_NOT_FOUND"


def test_native_worker_runs_without_shell_and_parses_result(tmp_path: Path, monkeypatch) -> None:
    executable = tmp_path / "vactior-media-worker"
    executable.write_text("test binary placeholder", encoding="utf-8")
    worker = NativeMediaWorker(executable=executable)
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps({"status": "PROXY_CREATED"}), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = worker._run(["proxy", "--input", "a media clip.mp4"])
    assert result["status"] == "PROXY_CREATED"
    assert captured["args"] == [str(executable), "proxy", "--input", "a media clip.mp4"]
    assert "shell" not in captured["kwargs"] or captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["timeout"] == worker.timeout_sec


def test_native_worker_rejects_invalid_dimensions(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    worker = NativeMediaWorker(executable=tmp_path / "worker")
    assert worker.create_proxy(source, tmp_path / "out.mp4", width=100, height=100)["status"] == "INVALID_PROXY_DIMENSIONS"
