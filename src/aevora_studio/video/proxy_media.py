"""CPU-safe proxy media generator for smooth timeline scrubbing on integrated graphics."""

from __future__ import annotations

import subprocess
from pathlib import Path

from aevora_studio.core.hardware import find_ffmpeg
from aevora_studio.integrations.native_media import NativeMediaWorker


class ProxyMediaGenerator:
    """Generates lightweight 960x540 proxy clips to keep CPU & RAM usage low during editing."""

    def __init__(self, project_dir: Path) -> None:
        self.project_dir = Path(project_dir)
        self.proxy_dir = self.project_dir / "render" / "proxies"
        self.proxy_dir.mkdir(parents=True, exist_ok=True)

    def create_proxy(self, source_video: Path, width: int = 960, height: int = 540) -> Path:
        """Transcode a fast, low-bitrate proxy MP4 using CPU-safe ultrafast preset."""
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("FFmpeg executable not found for proxy generation.")
        src = Path(source_video)
        if not src.is_file():
            raise FileNotFoundError(f"Source video not found: {src}")

        out_proxy = self.proxy_dir / f"{src.stem}_proxy_{width}x{height}.mp4"
        native = NativeMediaWorker()
        if native.available:
            result = native.create_proxy(src, out_proxy, width=width, height=height, ffmpeg_path=ffmpeg)
            if result.get("status") != "PROXY_CREATED":
                raise RuntimeError(f"Native proxy generation failed: {result}")
            return out_proxy

        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(src),
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-crf",
                "28",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                str(out_proxy),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        return out_proxy
