"""Regression tests for cinematic scene camera movement and audio-bed rights gates."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from aevora_studio.db.database import init_db
from aevora_studio.db.schemas import ProjectCreate, RightsStatus
from aevora_studio.graphics.rights import AssetRightsLedger
from aevora_studio.projects.manager import ProjectManager
from aevora_studio.video.renderer import (
    SUPPORTED_CAMERA_MOTIONS,
    VideoRenderer,
    build_cinematic_filter,
)


def test_every_documentary_camera_move_generates_a_real_motion_expression() -> None:
    filters = {
        motion: build_cinematic_filter(1920, 1080, 30, 12.0, motion)
        for motion in SUPPORTED_CAMERA_MOTIONS
    }

    assert len(set(filters.values())) == len(SUPPORTED_CAMERA_MOTIONS)
    for motion, vf in filters.items():
        assert "zoompan=" in vf, motion
        assert "vignette=" in vf, motion
        assert "fade=t=in" in vf, motion
        assert "fade=t=out" in vf, motion
        assert "format=yuv420p" in vf, motion


def test_unsupported_camera_motion_uses_safe_documentary_default() -> None:
    expected = build_cinematic_filter(1280, 720, 24, 8.0, "slow_push_in")
    actual = build_cinematic_filter(1280, 720, 24, 8.0, "invented_camera_move")
    assert actual == expected


def test_music_bed_is_used_only_with_an_export_allowed_rights_record(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "music.db")
    project = ProjectManager(conn, tmp_path / "projects").create_project(
        ProjectCreate(name="Music rights", chapter_title="A test chapter")
    )
    project_dir = Path(project.root_dir)
    music_dir = project_dir / "audio" / "music"
    music_dir.mkdir(parents=True)
    bed = music_dir / "bed_track.wav"
    bed.write_bytes(b"test audio placeholder")

    renderer = VideoRenderer(conn, project_dir)
    blocked = renderer._find_approved_music_bed(project.id)
    assert blocked["status"] == "BLOCKED_UNVERIFIED_RIGHTS"
    assert blocked["path"] is None

    AssetRightsLedger(conn, project_dir).register_asset(
        project_id=project.id,
        asset_type="music_bed",
        file_path=bed,
        creator="Project User",
        licence="USER_OWNED",
        rights_status=RightsStatus.USER_OWNED,
        attribution="Original soundtrack supplied by the project creator",
    )
    approved = renderer._find_approved_music_bed(project.id)
    assert approved["status"] == "APPROVED_TRACK_FOUND"
    assert approved["path"] == bed
    assert approved["rights_status"] == RightsStatus.USER_OWNED.value
    assert approved["licence"] == "USER_OWNED"
