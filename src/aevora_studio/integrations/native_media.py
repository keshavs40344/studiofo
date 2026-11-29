"""Optional Python adapter for the native C++20 media worker."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


class NativeMediaWorker:
    """Invokes the native worker without a shell and keeps the Python fallback available."""

    def __init__(self, executable: Path | None = None, timeout_sec: int = 1800) -> None:
        self.timeout_sec = timeout_sec
        self.executable = executable or self._discover_executable()

    @staticmethod
    def _discover_executable() -> Path | None:
        configured = os.getenv("VACTIOR_MEDIA_WORKER", "").strip()
        root = Path(__file__).resolve().parents[3]
        candidates = [Path(configured)] if configured else []
        candidates.extend((
            root / "build" / "native" / "Release" / "vactior-media-worker.exe",
            root / "build" / "native" / "vactior-media-worker.exe",
            root / "native" / "build" / "Release" / "vactior-media-worker.exe",
            root / "native" / "build" / "vactior-media-worker",
        ))
        path = shutil.which("vactior-media-worker")
        if path:
            candidates.append(Path(path))
        for candidate in candidates:
            if candidate.is_file():
                return candidate.resolve()
        return None

    @property
    def available(self) -> bool:
        return self.executable is not None and self.executable.is_file()

    def capabilities(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "status": "AVAILABLE" if self.available else "OPTIONAL_NATIVE_BINARY_NOT_BUILT",
            "language_standard": "C++20",
            "operations": ["validate", "proxy"],
            "path": str(self.executable) if self.available else None,
            "fallback": "Python FFmpeg renderer and proxy path remain available.",
        }

    def _run(self, arguments: list[str]) -> dict[str, Any]:
        if not self.available or self.executable is None:
            return {"status": "NATIVE_WORKER_UNAVAILABLE"}
        try:
            completed = subprocess.run(
                [str(self.executable), *arguments],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_sec,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"status": "NATIVE_WORKER_TIMEOUT"}
        except OSError as exc:
            return {"status": "NATIVE_WORKER_LAUNCH_FAILED", "error": str(exc)}
        try:
            result = json.loads(completed.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            result = {"status": "NATIVE_WORKER_INVALID_RESPONSE"}
        result["return_code"] = completed.returncode
        if completed.stderr.strip():
            result["diagnostic"] = completed.stderr.strip()[-3000:]
        return result

    def version(self) -> dict[str, Any]:
        return self._run(["--version"])

    def validate(self, source: Path, ffmpeg_path: str | None = None) -> dict[str, Any]:
        src = Path(source).expanduser().resolve()
        if not src.is_file():
            return {"status": "INPUT_NOT_FOUND", "path": str(src)}
        ffmpeg = ffmpeg_path or self._find_ffmpeg()
        if not ffmpeg:
            return {"status": "FFMPEG_NOT_FOUND"}
        return self._run(["validate", "--ffmpeg", ffmpeg, "--input", str(src)])

    def create_proxy(
        self,
        source: Path,
        output: Path,
        width: int = 960,
        height: int = 540,
        ffmpeg_path: str | None = None,
    ) -> dict[str, Any]:
        src = Path(source).expanduser().resolve()
        dest = Path(output).expanduser().resolve()
        if not src.is_file():
            return {"status": "INPUT_NOT_FOUND", "path": str(src)}
        if src == dest:
            return {"status": "INVALID_OUTPUT", "error": "Proxy must not overwrite source media."}
        if width < 320 or height < 240 or width > 1920 or height > 1080 or width % 2 or height % 2:
            return {"status": "INVALID_PROXY_DIMENSIONS"}
        ffmpeg = ffmpeg_path or self._find_ffmpeg()
        if not ffmpeg:
            return {"status": "FFMPEG_NOT_FOUND"}
        return self._run([
            "proxy", "--ffmpeg", str(ffmpeg), "--input", str(src), "--output", str(dest),
            "--width", str(width), "--height", str(height),
        ])

    @staticmethod
    def _find_ffmpeg() -> str | None:
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            return shutil.which("ffmpeg")
