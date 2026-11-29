"""Generate native FreeCut .freecut.zip project bundles from Vactior storyboards."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aevora_studio.db.schemas import SceneSpec
from aevora_studio.core.paths import sha256_file


BUNDLE_VERSION = "1.0"
EDITOR_VERSION = "1.0.0"
MAX_BUNDLE_MEDIA_BYTES = 2 * 1024 * 1024 * 1024


def _filename(value: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*]+', "_", value).strip()[:180]
    return clean or "media.bin"


def _media_metadata(path: Path, duration: float, width: int, height: int, fps: int) -> dict[str, Any]:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    codec = path.suffix.lower().lstrip(".") or "unknown"
    media_width, media_height, media_fps = 0, 0, 0.0
    if mime.startswith("image/"):
        try:
            from PIL import Image
            with Image.open(path) as image_file:
                media_width, media_height = image_file.size
        except Exception:
            media_width, media_height = width, height
    elif mime.startswith("video/"):
        media_width, media_height, media_fps = width, height, float(fps)
        try:
            from aevora_studio.core.hardware import find_ffmpeg
            ffmpeg = find_ffmpeg()
            if ffmpeg:
                probe = subprocess.run(
                    [ffmpeg, "-hide_banner", "-i", str(path)],
                    capture_output=True, text=True, timeout=20, check=False,
                )
                text = probe.stderr
                duration_match = re.search(r"Duration: (\\d+):(\\d+):(\\d+(?:\\.\\d+)?)", text)
                if duration_match:
                    h, m, sec = duration_match.groups()
                    duration = float(h) * 3600 + float(m) * 60 + float(sec)
                stream_match = re.search(r"Video: ([^,\\s]+).*?(\\d{3,5})x(\\d{3,5}).*?(\\d+(?:\\.\\d+)?) fps", text)
                if stream_match:
                    codec_name, w, h, source_fps = stream_match.groups()
                    codec = codec_name
                    media_width, media_height, media_fps = int(w), int(h), float(source_fps)
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return {
        "mimeType": mime,
        "metadata": {
            "duration": max(0.0, float(duration)),
            "width": int(media_width),
            "height": int(media_height),
            "fps": float(media_fps),
            "codec": codec,
            "bitrate": 0,
        },
    }


def export_freecut_bundle(
    project_id: str,
    project_name: str,
    scenes: list[SceneSpec],
    output_path: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    narration_path: Path | None = None,
    subtitles_path: Path | None = None,
    source_media_dir: Path | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Write FreeCut's documented manifest.json + project.json + media/{hash}/ files."""
    if width < 320 or height < 240 or fps < 1 or fps > 240:
        raise ValueError("FreeCut bundle canvas dimensions or frame rate are invalid.")
    if width > 7680 or height > 4320:
        raise ValueError("FreeCut bundle canvas exceeds the editor's declared schema limits.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    assets: dict[str, dict[str, Any]] = {}
    items: list[dict[str, Any]] = []
    unsupported: list[dict[str, str]] = []
    video_cursor = 0
    total_frames = 0
    total_media_bytes = 0

    def register_media(path_value: str | Path, duration: float, kind: str) -> str | None:
        nonlocal total_media_bytes
        path = Path(path_value).expanduser().resolve()
        if not path.is_file() or path.is_symlink():
            return None
        digest = sha256_file(path)
        if digest in assets:
            return assets[digest]["originalId"]
        size = path.stat().st_size
        total_media_bytes += size
        if total_media_bytes > MAX_BUNDLE_MEDIA_BYTES:
            raise ValueError("Editor bundle media exceeds the 2 GB per-bundle safety limit.")
        original_id = "media_" + digest[:20]
        base_name = _filename(path.name)
        relative_path = f"media/{digest}/{base_name}"
        meta = _media_metadata(path, duration, width, height, fps)
        assets[digest] = {
            "originalId": original_id,
            "relativePath": relative_path,
            "fileName": base_name,
            "fileSize": size,
            "sha256": digest,
            "mimeType": meta["mimeType"],
            "metadata": meta["metadata"],
            "sourcePath": path,
            "kind": kind,
        }
        return original_id

    video_track = {"id": "V1", "name": "Video", "height": 120, "locked": False,
                   "visible": True, "muted": False, "solo": False, "order": 0}
    audio_track = {"id": "A1", "name": "Audio", "height": 90, "locked": False,
                   "visible": True, "muted": False, "solo": False, "order": 1}
    title_track = {"id": "T1", "name": "Titles", "height": 80, "locked": False,
                   "visible": True, "muted": False, "solo": False, "order": 2}

    for scene in scenes:
        duration = max(0.1, float(scene.estimated_duration_sec))
        frames = max(1, int(round(duration * fps)))
        asset_id: str | None = None
        if scene.primary_asset:
            asset_id = register_media(scene.primary_asset, duration, "picture")
        if asset_id:
            path = Path(scene.primary_asset or "")
            mime = mimetypes.guess_type(path.name)[0] or ""
            item_type = "image" if mime.startswith("image/") else "video"
            assets_for_id = next(value for value in assets.values() if value["originalId"] == asset_id)
            meta = assets_for_id["metadata"]
            items.append({
                "id": f"clip_{scene.scene_id}",
                "trackId": "V1",
                "from": video_cursor,
                "durationInFrames": frames,
                "label": scene.section_title or scene.scene_id,
                "type": item_type,
                "mediaRef": asset_id,
                "sourceStart": 0,
                "sourceEnd": frames,
                "sourceDuration": frames,
                "sourceFps": float(fps),
                "sourceWidth": int(meta["width"] or width),
                "sourceHeight": int(meta["height"] or height),
                "speed": 1.0,
                "transform": {"x": 0, "y": 0, "width": width, "height": height,
                              "anchorX": 0.5, "anchorY": 0.5, "rotation": 0,
                              "opacity": 1.0, "aspectRatioLocked": True},
            })
        else:
            unsupported.append({
                "scene_id": scene.scene_id,
                "property": "media_asset",
                "reason": "No existing primary visual asset was available; empty scene retained only in Vactior sidecar.",
            })

        if scene.on_screen_title:
            items.append({
                "id": f"title_{scene.scene_id}",
                "trackId": "T1",
                "from": video_cursor,
                "durationInFrames": max(1, min(frames, int(round(min(4.0, duration) * fps)))),
                "label": scene.on_screen_title[:100],
                "type": "text",
                "text": scene.on_screen_title,
                "fontSize": 54,
                "fontFamily": "Arial",
                "fontWeight": "bold",
                "color": "#FFFFFF",
                "textAlign": "center",
                "verticalAlign": "middle",
            })
        video_cursor += frames
        total_frames = max(total_frames, video_cursor)

    source_media_count = 0
    if source_media_dir and Path(source_media_dir).is_dir():
        allowed_media = {
            ".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi",
            ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg",
            ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg",
        }
        for source_asset in sorted(Path(source_media_dir).iterdir()):
            if source_asset.is_file() and source_asset.suffix.lower() in allowed_media:
                if register_media(source_asset, 0.0, "source_library"):
                    source_media_count += 1

    narration_id = None
    if narration_path and Path(narration_path).is_file():
        narration_id = register_media(narration_path, total_frames / fps, "audio")
        if narration_id:
            audio_asset = next(value for value in assets.values() if value["originalId"] == narration_id)
            items.append({
                "id": "narration_master",
                "trackId": "A1",
                "from": 0,
                "durationInFrames": max(1, total_frames),
                "label": "Narration",
                "type": "audio",
                "mediaRef": narration_id,
                "sourceStart": 0,
                "sourceEnd": max(1, total_frames),
                "sourceDuration": max(1, total_frames),
                "sourceFps": float(fps),
                "volume": 0,
                "audioFadeIn": 0,
                "audioFadeOut": 0,
            })

    timeline = {
        "tracks": [video_track, audio_track, title_track],
        "items": items,
        "currentFrame": 0,
        "zoomLevel": 0.05,
        "scrollPosition": 0,
        "markers": [],
        "transitions": [],
        "keyframes": [],
    }
    created_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    project = {
        "id": project_id,
        "name": project_name[:100] or "Vactior Project",
        "description": "Editable timeline generated from Vactior Studio. Source claims and rights metadata remain in the Vactior project sidecar.",
        "createdAt": created_ms,
        "updatedAt": created_ms,
        "duration": total_frames / fps,
        "metadata": {"width": width, "height": height, "fps": fps, "backgroundColor": "#000000"},
        "timeline": timeline,
    }

    manifest = {
        "version": BUNDLE_VERSION,
        "createdAt": created_ms,
        "editorVersion": EDITOR_VERSION,
        "projectId": project_id,
        "projectName": project_name[:100] or "Vactior Project",
        "media": [
            {key: value[key] for key in (
                "originalId", "relativePath", "fileName", "fileSize",
                "sha256", "mimeType", "metadata"
            )}
            for value in assets.values()
        ],
        "checksum": "",
    }
    def js_number_shape(value: Any) -> Any:
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, dict):
            return {key: js_number_shape(item) for key, item in value.items()}
        if isinstance(value, list):
            return [js_number_shape(item) for item in value]
        return value

    manifest = js_number_shape(manifest)
    hash_payload = json.dumps(
        manifest, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    manifest["checksum"] = hashlib.sha256(hash_payload).hexdigest()

    tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    try:
        with zipfile.ZipFile(tmp_path, "w") as archive:
            for value in assets.values():
                archive.write(value["sourcePath"], value["relativePath"], compress_type=zipfile.ZIP_STORED)
            archive.writestr("project.json", json.dumps(project, ensure_ascii=False, indent=2),
                             compress_type=zipfile.ZIP_DEFLATED)
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2),
                             compress_type=zipfile.ZIP_DEFLATED)
            if subtitles_path and Path(subtitles_path).is_file():
                archive.write(Path(subtitles_path), "subtitles.srt", compress_type=zipfile.ZIP_DEFLATED)
        tmp_path.replace(output_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return output_path, {
        "media_count": len(assets),
        "source_media_count": source_media_count,
        "track_count": len(timeline["tracks"]),
        "item_count": len(items),
        "total_duration_sec": round(total_frames / fps, 3),
        "warnings": unsupported,
        "checksum": manifest["checksum"],
    }
