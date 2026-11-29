"""Phase 8 Acceptance Tests for Vactior Studio Universal Creation, Migration, and FreeCut Handoff."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import aevora_studio.web.app as aevora_web
import upsc_studio.web.app as legacy_web
from aevora_studio.core.hardware import find_ffmpeg
from aevora_studio.db.database import init_db
from aevora_studio.db.schemas import ProjectCreate, SceneSpec
from aevora_studio.editor.freecut_bridge import FreeCutBridge
from aevora_studio.editor.handoff import EditorHandoffEngine
from aevora_studio.pipeline.staged import StagedChapterPipeline
from aevora_studio.projects.manager import ProjectManager
from aevora_studio.universal.project_presets import StagePolicyEngine
from aevora_studio.video.proxy_media import ProxyMediaGenerator


def test_branding_and_compatibility_shim(tmp_path: Path) -> None:
    """Verify aevora_studio branding and upsc_studio backwards-compatibility shim."""
    assert legacy_web.create_app is aevora_web.create_app
    app = aevora_web.create_app(db_path=tmp_path / "brand.db", projects_root=tmp_path / "projects")
    client = TestClient(app)
    res = client.get("/")
    assert res.status_code == 200
    assert "Vactior Studio" in res.text


def test_legacy_v2_database_migrates_to_v3_universal_schema(tmp_path: Path) -> None:
    """Verify existing v2 databases migrate cleanly without losing project rows."""
    db_path = tmp_path / "legacy_v2.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT NOT NULL,
            chapter_title TEXT NOT NULL,
            content_category TEXT NOT NULL DEFAULT 'upsc',
            exam_cycle TEXT NOT NULL,
            cutoff_date TEXT NOT NULL,
            target_duration_min INTEGER NOT NULL DEFAULT 30,
            tts_enabled INTEGER NOT NULL DEFAULT 0,
            root_dir TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'NOT_STARTED',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO projects
        (id, name, slug, chapter_title, content_category, exam_cycle, cutoff_date, root_dir, created_at, updated_at)
        VALUES ('prj_old', 'Old Doc', 'old-doc', 'Legacy Topic', 'upsc', 'UPSC CSE 2026', '2026-11-26', 'C:/old', '2026-01-01', '2026-01-01')
        """
    )
    conn.commit()
    conn.close()

    migrated = init_db(db_path)
    cols = {row["name"] for row in migrated.execute("PRAGMA table_info(projects)")}
    assert {"project_type", "video_format", "aspect_ratio", "resolution", "target_platform", "narration_type"}.issubset(cols)
    row = migrated.execute("SELECT * FROM projects WHERE id = 'prj_old'").fetchone()
    assert row["name"] == "Old Doc"
    assert row["aspect_ratio"] == "16:9"


def test_old_upsc_studio_backup_restores_cleanly(tmp_path: Path) -> None:
    """Verify backups created under the legacy upsc-studio-project format restore cleanly."""
    zip_path = tmp_path / "legacy_backup.zip"
    manifest = {
        "format": "upsc-studio-project",
        "version": 2,
        "created_at": "2026-11-26T00:00:00Z",
        "project": {
            "id": "prj_legacy_zip",
            "name": "Legacy Backup",
            "slug": "legacy-backup",
            "chapter_title": "Federalism",
            "content_category": "upsc",
            "exam_cycle": "UPSC CSE 2026",
            "cutoff_date": "2026-11-26",
            "target_duration_min": 15,
            "tts_enabled": False,
            "root_dir": "C:/old/legacy-backup-prj_legacy_zip",
            "status": "NOT_STARTED",
            "created_at": "2026-11-26T00:00:00Z",
            "updated_at": "2026-11-26T00:00:00Z",
        },
        "database": {},
    }
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("upsc_studio_backup.json", json.dumps(manifest))
        zf.writestr("project/notes.txt", "Legacy notes preserved.")

    conn = init_db(tmp_path / "restore.db")
    mgr = ProjectManager(conn, tmp_path / "projects")
    restored = mgr.restore_project(zip_path)
    assert restored.id == "prj_legacy_zip"
    assert (Path(restored.root_dir) / "notes.txt").read_text(encoding="utf-8") == "Legacy notes preserved."


def test_universal_project_types_and_stage_selection(tmp_path: Path) -> None:
    """Verify ads/music skip syllabus & research while documentaries retain verification."""
    ad_policy = StagePolicyEngine.select_stages("business_ad", "voiceover_plus_music")
    assert ad_policy["stages"]["academic"]["enabled"] is False
    assert ad_policy["requires_syllabus_mapping"] is False

    doc_policy = StagePolicyEngine.select_stages("documentary", "own_voice")
    assert doc_policy["stages"]["academic"]["enabled"] is True
    assert doc_policy["requires_source_verification"] is True

    silent_policy = StagePolicyEngine.select_stages("music_video", "silent_captions")
    assert silent_policy["stages"]["voice"]["enabled"] is False

    conn = init_db(tmp_path / "univ.db")
    projects_root = tmp_path / "projects"
    mgr = ProjectManager(conn, projects_root)
    ad_proj = mgr.create_project(
        ProjectCreate(
            name="Product Launch Ad",
            chapter_title="Aevora Watch Launch",
            content_category="general_knowledge",
            project_type="business_ad",
            aspect_ratio="9:16",
            resolution="1080x1920",
            target_platform="instagram_reels",
            narration_type="voiceover_plus_music",
        )
    )
    assert ad_proj.project_type == "business_ad"
    assert ad_proj.aspect_ratio == "9:16"

    pipeline = StagedChapterPipeline(conn, projects_root)
    paths = pipeline._paths(Path(ad_proj.root_dir))
    paths["notes"].write_text("15-second launch commercial.", encoding="utf-8")
    res = pipeline._stage_academic(ad_proj.id, Path(ad_proj.root_dir), paths, ad_proj)
    assert res["status"] == "COMPLETED"
    assert res["skipped_for_project_type"] == "business_ad"


def test_freecut_bridge_and_editor_handoff_roundtrip(tmp_path: Path) -> None:
    """Verify FreeCut detection, OTIO/FreeCut export, compatibility report, and edited import."""
    bridge = FreeCutBridge()
    status = bridge.inspect_status()
    assert status["editor_name"] == "FreeCut"
    assert status["mit_license_preserved"] is True
    assert status["source_present"] is False
    assert status["server_fallback_available"] is True

    app = aevora_web.create_app(db_path=tmp_path / "ed.db", projects_root=tmp_path / "projects")
    client = TestClient(app)

    presets = client.get("/api/project-presets")
    assert presets.status_code == 200
    assert "business_ad" in presets.json()["project_types"]

    ed_status = client.get("/api/editor/status")
    assert ed_status.status_code == 200
    assert "mp4" in ed_status.json()["capabilities"]["subtitles_and_export"]["formats"]

    proj = client.post("/api/projects", json={"name": "Edit Me", "chapter_title": "Travel Film Ladakh"}).json()
    pid = proj["id"]
    pdir = Path(proj["root_dir"])

    # Create a real image asset so the exported editor bundle can decode it.
    from PIL import Image
    import io
    (pdir / "storyboard").mkdir(parents=True, exist_ok=True)
    asset = pdir / "graphics" / "scn1.png"
    asset.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (640, 360), (32, 64, 96)).save(asset, format="PNG")
    source_buffer = io.BytesIO()
    Image.new("RGB", (320, 240), (80, 40, 20)).save(source_buffer, format="PNG")
    media_upload = client.post(
        f"/api/projects/{pid}/media",
        files=[("media_files", ("broll.png", source_buffer.getvalue(), "image/png"))],
    )
    assert media_upload.status_code == 200
    assert media_upload.json()["saved_count"] == 1
    assert media_upload.json()["rights_status"] == "UNVERIFIED"
    scenes = [
        SceneSpec(
            scene_id="SCN_01",
            section_id="SEC_01",
            section_title="Intro",
            learning_objective="Show Ladakh pass",
            narration_text="Welcome to Ladakh.",
            estimated_duration_sec=10.0,
            visual_category="Map",
            primary_asset=str(asset),
            on_screen_title="Ladakh",
            source_citations=["Travel Log 1"],
        ).model_dump(mode="json")
    ]
    (pdir / "storyboard" / "storyboard.json").write_text(json.dumps(scenes), encoding="utf-8")

    exp = client.post(f"/api/projects/{pid}/editor/export")
    assert exp.status_code == 200
    exp_data = exp.json()
    assert Path(exp_data["freecut_project_json"]).is_file()
    assert Path(exp_data["otio_path"]).is_file()
    assert Path(exp_data["compatibility_report_json"]).is_file()
    assert Path(exp_data["freecut_bundle_path"]).is_file()
    assert Path(exp_data["freecut_bundle_path"]).suffix == ".zip"
    with zipfile.ZipFile(exp_data["freecut_bundle_path"]) as bundle_zip:
        manifest = json.loads(bundle_zip.read("manifest.json"))
        bundle_project = json.loads(bundle_zip.read("project.json"))
        assert manifest["version"] == "1.0"
        assert len(manifest["media"]) >= 2
        checksum_manifest = dict(manifest)
        actual_checksum = checksum_manifest.pop("checksum")
        checksum_manifest["checksum"] = ""
        import hashlib
        assert hashlib.sha256(json.dumps(
            checksum_manifest, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")).hexdigest() == actual_checksum
        assert bundle_project["timeline"]["tracks"]
        assert bundle_project["timeline"]["items"]
    assert exp_data["warnings_count"] >= 1  # Source citations remain in the Vactior sidecar.
    assert exp_data["freecut_bundle_source_media_count"] == 1

    # Test importing an edited MP4 back into the project
    ffmpeg = find_ffmpeg()
    assert ffmpeg is not None
    edited_mp4 = tmp_path / "final_edit.mp4"
    subprocess.run(
        [ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart",
         str(edited_mp4)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    imp = client.post(
        f"/api/projects/{pid}/editor/import",
        files={"edited_video": ("final_edit.mp4", edited_mp4.read_bytes(), "video/mp4")},
    )
    assert imp.status_code == 200
    assert imp.json()["status"] == "IMPORTED_FROM_EDITOR"
    assert (pdir / "render" / "final" / "final_video.mp4").is_file()
    project_detail = client.get(f"/api/projects/{pid}").json()
    assert project_detail["project"]["status"] == "NEEDS_REVIEW"


def test_proxy_media_generator_creates_cpu_safe_proxy(tmp_path: Path) -> None:
    """Verify ProxyMediaGenerator creates a lightweight 960x540 proxy clip via FFmpeg."""
    ffmpeg = find_ffmpeg()
    assert ffmpeg is not None
    src_mp4 = tmp_path / "source.mp4"
    subprocess.run(
        [ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=blue:s=1920x1080:d=1", "-c:v", "libx264", "-preset", "ultrafast", str(src_mp4)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    proxy = ProxyMediaGenerator(tmp_path).create_proxy(src_mp4, width=960, height=540)
    assert proxy.is_file()
    assert proxy.stat().st_size > 500
