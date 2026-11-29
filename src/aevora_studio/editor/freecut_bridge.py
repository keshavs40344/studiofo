"""Isolated bridge and capability detector for the MIT-licensed FreeCut NLE."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from aevora_studio.core.paths import PROJECT_ROOT


class FreeCutBridge:
    """Detects FreeCut installation status, license integrity, and supported capabilities."""

    UPSTREAM_REPO = "https://github.com/walterlow/freecut"
    LICENSE_NAME = "MIT"

    def __init__(self, editor_dir: Path | None = None) -> None:
        self.editor_dir = Path(editor_dir) if editor_dir else (PROJECT_ROOT / "editor" / "freecut")

    def inspect_status(self) -> dict[str, Any]:
        """Return honest installation, build, and runtime status of FreeCut."""
        pkg_json = self.editor_dir / "package.json"
        license_file = self.editor_dir / "LICENSE"
        node_modules = self.editor_dir / "node_modules"
        dist_dir = self.editor_dir / "dist"

        node_path = shutil.which("node")
        npm_path = shutil.which("npm")

        pkg_name = None
        if pkg_json.is_file():
            try:
                pkg_name = json.loads(pkg_json.read_text(encoding="utf-8")).get("name")
            except (OSError, json.JSONDecodeError):
                pass

        mit_preserved = False
        if license_file.is_file():
            mit_preserved = "MIT License" in license_file.read_text(encoding="utf-8", errors="ignore")

        return {
            "editor_name": "FreeCut",
            "upstream_repo": self.UPSTREAM_REPO,
            "license": self.LICENSE_NAME,
            "mit_license_preserved": mit_preserved,
            "editor_dir": str(self.editor_dir),
            "source_present": (
                pkg_json.is_file()
                and pkg_name == "freecut"
                and (self.editor_dir / "src").is_dir()
                and (self.editor_dir / "vite.config.ts").is_file()
            ),
            "dependencies_installed": node_modules.is_dir(),
            "build_present": dist_dir.is_dir(),
            "node_available": bool(node_path),
            "npm_available": bool(npm_path),
            "launch_command": (
                "npm run dev"
                if pkg_json.is_file()
                and (self.editor_dir / "src").is_dir()
                and (self.editor_dir / "vite.config.ts").is_file()
                else None
            ),
            "server_fallback_available": True,
        }

    def get_capabilities(self) -> dict[str, Any]:
        """Declare verified upstream FreeCut capabilities without overstating support."""
        return {
            "timeline": [
                "multiple_video_tracks",
                "multiple_audio_tracks",
                "text_and_image_tracks",
                "split_trim_ripple_delete",
                "undo_redo_markers_snapping",
            ],
            "video_editing": [
                "crop_resize_position_scale_rotation",
                "speed_adjustment_transitions_overlays_pip",
                "masks_chroma_key_color_correction_lut",
                "blur_sharpen_grain_vignette_transforms",
            ],
            "animation": [
                "keyframe_editor",
                "bezier_motion_curves",
                "easing_presets",
                "animated_titles_and_text",
            ],
            "audio": [
                "waveform_display",
                "volume_fade_mixing_eq",
                "music_and_narration_tracks",
            ],
            "subtitles_and_export": {
                "formats": ["mp4", "webm", "mov"],
                "subtitles": ["srt_import", "srt_export", "captions"],
                "runtime_note": "Client-side WebCodecs/WebGPU rendering requires a modern Chromium-based browser; server FFmpeg CPU pipeline remains always available.",
            },
        }
