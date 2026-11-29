"""Bidirectional OpenTimelineIO & FreeCut interchange handoff engine."""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import datetime, timezone
import subprocess
from pathlib import Path
from typing import Any

from aevora_studio.core.paths import sha256_file
from aevora_studio.db.schemas import SceneSpec, ProjectStatus
from aevora_studio.integrations.otio_exporter import export_otio_timeline
from aevora_studio.qa.auditor import QAAuditor


class EditorHandoffEngine:
    """Exports Aevora production timelines to FreeCut/OTIO and imports edited exports."""

    SUPPORTED_IMPORT_EXTENSIONS = {".mp4"}

    def __init__(self, conn: sqlite3.Connection, project_dir: Path) -> None:
        self.conn = conn
        self.project_dir = Path(project_dir).resolve()
        self.handoff_dir = self.project_dir / "editor_handoff"
        self.handoff_dir.mkdir(parents=True, exist_ok=True)

    def export_to_editor(
        self,
        project_id: str,
        fps: int = 30,
        resolution: str = "1920x1080",
    ) -> dict[str, Any]:
        """Package scene assets, narration, subtitles, and OTIO timeline for manual editing."""
        sb_path = self.project_dir / "storyboard" / "storyboard.json"
        if not sb_path.is_file():
            raise FileNotFoundError(f"Storyboard not found for editor export: {sb_path}")

        raw_scenes = json.loads(sb_path.read_text(encoding="utf-8"))
        scenes = [SceneSpec.model_validate(item) for item in raw_scenes]

        width, height = (int(x) for x in resolution.lower().split("x"))
        timeline_entries: list[dict[str, Any]] = []
        v1_clips: list[dict[str, Any]] = []
        t1_items: list[dict[str, Any]] = []
        unsupported_notices: list[dict[str, Any]] = []

        cursor_sec = 0.0
        for scene in scenes:
            dur = float(scene.estimated_duration_sec)
            asset_path = scene.primary_asset
            if not asset_path or not Path(asset_path).is_file():
                unsupported_notices.append({
                    "scene_id": scene.scene_id,
                    "property": "primary_asset",
                    "reason": "Scene primary asset missing on disk; placeholder slot created in editor timeline.",
                })

            if scene.transition_in not in {"fade_in", "cross_dissolve", "hard_cut"}:
                unsupported_notices.append({
                    "scene_id": scene.scene_id,
                    "property": f"transition_in:{scene.transition_in}",
                    "reason": "Custom transition mapped to standard cross-dissolve in editor interchange.",
                })

            if scene.source_citations:
                unsupported_notices.append({
                    "scene_id": scene.scene_id,
                    "property": "source_citations",
                    "reason": "Academic citation metadata preserved in Aevora sidecar, not rendered inside FreeCut NLE timeline.",
                })

            timeline_entries.append({
                "scene_id": scene.scene_id,
                "section_title": scene.section_title,
                "segment_path": asset_path or "",
                "duration_sec": dur,
            })
            v1_clips.append({
                "id": f"clip_{scene.scene_id}",
                "scene_id": scene.scene_id,
                "name": scene.on_screen_title,
                "media_path": asset_path,
                "start_sec": round(cursor_sec, 3),
                "duration_sec": round(dur, 3),
                "transition_in": scene.transition_in,
            })
            t1_items.append({
                "id": f"title_{scene.scene_id}",
                "text": scene.on_screen_title,
                "start_sec": round(cursor_sec, 3),
                "duration_sec": min(4.0, round(dur, 3)),
            })
            cursor_sec += dur

        narration_wav = self.project_dir / "audio" / "processed" / "narration_full.wav"
        subtitles_srt = self.project_dir / "subtitles" / "subtitles.srt"

        otio_path = self.handoff_dir / "timeline.otio"
        export_otio_timeline(
            project_id,
            scenes,
            narration_wav if narration_wav.is_file() else None,
            otio_path,
            fps=fps,
        )

        freecut_project = {
            "schema": "aevora-freecut-interchange-v1",
            "project_id": project_id,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "canvas": {"width": width, "height": height, "fps": fps},
            "tracks": {
                "V1": v1_clips,
                "A1": [
                    {
                        "id": "narration_master",
                        "media_path": str(narration_wav) if narration_wav.is_file() else None,
                        "start_sec": 0.0,
                        "duration_sec": round(cursor_sec, 3),
                    }
                ],
                "T1": t1_items,
            },
            "subtitles_srt": str(subtitles_srt) if subtitles_srt.is_file() else None,
            "otio_path": str(otio_path),
        }
        fc_path = self.handoff_dir / "freecut_project.json"
        fc_path.write_text(json.dumps(freecut_project, indent=2, ensure_ascii=False), encoding="utf-8")

        compat_report = {
            "project_id": project_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "preserved_properties": [
                "scene_timings",
                "video_track_clips",
                "narration_audio_track" if narration_wav.is_file() else "narration_audio_absent",
                "srt_subtitles" if subtitles_srt.is_file() else "srt_subtitles_absent",
                "resolution_and_fps",
            ],
            "compatibility_warnings": unsupported_notices,
            "lossless_roundtrip": len(unsupported_notices) == 0,
        }
        compat_path = self.handoff_dir / "compatibility_report.json"
        compat_path.write_text(json.dumps(compat_report, indent=2, ensure_ascii=False), encoding="utf-8")

        from aevora_studio.editor.freecut_bundle import export_freecut_bundle
        project_row = self.conn.execute(
            "SELECT name, frame_rate FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        project_name = str(project_row["name"]) if project_row else project_id
        effective_fps = int(project_row["frame_rate"]) if project_row else fps
        bundle_path, bundle_report = export_freecut_bundle(
            project_id=project_id,
            project_name=project_name,
            scenes=scenes,
            output_path=self.handoff_dir / f"{project_id}.freecut.zip",
            width=width,
            height=height,
            fps=effective_fps,
            narration_path=narration_wav if narration_wav.is_file() else None,
            subtitles_path=subtitles_srt if subtitles_srt.is_file() else None,
            source_media_dir=self.project_dir / "assets" / "source_media",
        )

        return {
            "status": "EXPORTED_TO_EDITOR",
            "freecut_project_json": str(fc_path),
            "freecut_bundle_path": str(bundle_path),
            "freecut_bundle_size_bytes": bundle_path.stat().st_size,
            "freecut_bundle_media_count": bundle_report["media_count"],
            "freecut_bundle_source_media_count": bundle_report["source_media_count"],
            "otio_path": str(otio_path),
            "compatibility_report_json": str(compat_path),
            "warnings_count": len(unsupported_notices),
            "total_duration_sec": round(cursor_sec, 3),
        }

    def import_from_editor(
        self,
        project_id: str,
        exported_video_path: Path,
    ) -> dict[str, Any]:
        """Ingest a manually edited video export and run technical QA against it."""
        src = Path(exported_video_path).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Edited video export not found: {src}")
        if src.suffix.lower() not in self.SUPPORTED_IMPORT_EXTENSIONS:
            raise ValueError(f"Edited export must be an MP4 file; received: {src.suffix or 'no extension'}.")
        if src.stat().st_size == 0:
            raise ValueError("Edited video export file is empty (0 bytes).")

        from aevora_studio.core.hardware import find_ffmpeg
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("FFmpeg is required to validate an editor export before import.")
        validation = subprocess.run(
            [ffmpeg, "-hide_banner", "-v", "error", "-i", str(src),
             "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-"],
            capture_output=True, text=True, check=False,
        )
        if validation.returncode != 0:
            detail = validation.stderr.strip()[-1500:]
            raise ValueError("Edited export failed FFmpeg decode validation: " + detail)

        final_dir = self.project_dir / "render" / "final"
        final_dir.mkdir(parents=True, exist_ok=True)
        dest = final_dir / "final_video.mp4"
        if src.resolve() != dest.resolve():
            if dest.is_file():
                backup_dir = self.handoff_dir / "backups"
                backup_dir.mkdir(parents=True, exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                shutil.copy2(dest, backup_dir / f"final_video_before_editor_{stamp}.mp4")
            staged = dest.with_suffix(".mp4.importing")
            shutil.copy2(src, staged)
            staged.replace(dest)

        digest = sha256_file(dest)
        qa_report = QAAuditor(self.conn, self.project_dir).run_all_checks(project_id)
        self.conn.execute(
            "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
            (ProjectStatus.NEEDS_REVIEW.value, datetime.now(timezone.utc).isoformat(), project_id),
        )
        self.conn.commit()

        receipt = {
            "status": "IMPORTED_FROM_EDITOR",
            "project_id": project_id,
            "source_file": str(src),
            "imported_file": str(dest),
            "sha256": digest,
            "size_bytes": dest.stat().st_size,
            "imported_at": datetime.now(timezone.utc).isoformat(),
            "qa_media_status": qa_report.get("media", {}).get("status"),
        }
        receipt_path = self.handoff_dir / "import_receipt.json"
        receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return receipt
