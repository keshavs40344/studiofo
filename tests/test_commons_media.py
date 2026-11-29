"""Tests for licence filtering and retrieval of Wikimedia Commons B-roll."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from aevora_studio.db.database import init_db
from aevora_studio.db.schemas import ProjectCreate, RightsStatus, SceneSpec
from aevora_studio.graphics.commons_media import WikimediaCommonsVisualResearcher
from aevora_studio.graphics.rights import AssetRightsLedger
from aevora_studio.projects.manager import ProjectManager


def test_commons_licence_filter_accepts_cc_by_and_public_domain_only() -> None:
    cc_by = WikimediaCommonsVisualResearcher._licence_decision(
        {"LicenseShortName": {"value": "CC BY 4.0"}, "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"}}
    )
    public_domain = WikimediaCommonsVisualResearcher._licence_decision(
        {"LicenseShortName": {"value": "Public domain"}, "LicenseUrl": {"value": ""}}
    )
    share_alike = WikimediaCommonsVisualResearcher._licence_decision(
        {"LicenseShortName": {"value": "CC BY-SA 4.0"}}
    )
    non_commercial = WikimediaCommonsVisualResearcher._licence_decision(
        {"LicenseShortName": {"value": "CC BY-NC 4.0"}}
    )
    no_derivatives = WikimediaCommonsVisualResearcher._licence_decision(
        {"LicenseShortName": {"value": "CC BY-ND 4.0"}}
    )
    unknown = WikimediaCommonsVisualResearcher._licence_decision({})

    assert cc_by[0] is True and cc_by[3] == RightsStatus.LICENSED
    assert public_domain[0] is True and public_domain[3] == RightsStatus.PUBLIC_DOMAIN
    assert share_alike[0] is False
    assert non_commercial[0] is False
    assert no_derivatives[0] is False
    assert unknown[0] is False


class _FakeResponse:
    def __init__(self, payload: dict[str, Any] | None = None, binary: bytes | None = None) -> None:
        self.payload = payload
        self.binary = binary
        self.headers = {"Content-Length": str(len(binary or b""))}

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self.payload or {}

    def iter_content(self, chunk_size: int = 0):
        if self.binary:
            for start in range(0, len(self.binary), max(1, chunk_size)):
                yield self.binary[start : start + chunk_size]


class _FakeSession:
    def __init__(self, image_bytes: bytes) -> None:
        self.headers: dict[str, str] = {}
        self.image_bytes = image_bytes

    def get(self, url: str, **kwargs):
        if "commons.wikimedia.org/w/api.php" in url:
            return _FakeResponse(
                {
                    "query": {
                        "pages": [
                            {
                                "pageid": 123,
                                "title": "File:Harappa excavation site.jpg",
                                "canonicalurl": "https://commons.wikimedia.org/wiki/File:Harappa_excavation_site.jpg",
                                "imageinfo": [
                                    {
                                        "mime": "image/jpeg",
                                        "width": 1280,
                                        "height": 720,
                                        "size": len(self.image_bytes),
                                        "thumburl": "https://upload.wikimedia.org/example-thumb.jpg",
                                        "url": "https://upload.wikimedia.org/example.jpg",
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "CC BY 4.0"},
                                            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                                            "Artist": {"value": "Example Photographer"},
                                            "Credit": {"value": "Example Archive"},
                                            "ImageDescription": {"value": "Excavation at Harappa"},
                                        },
                                    }
                                ],
                            }
                        ]
                    }
                }
            )
        if url.startswith("https://upload.wikimedia.org/"):
            return _FakeResponse(binary=self.image_bytes)
        raise AssertionError(f"Unexpected URL: {url}")


def test_commons_research_downloads_composes_and_registers_rights(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "commons.db")
    project = ProjectManager(conn, tmp_path / "projects").create_project(
        ProjectCreate(name="Commons test", chapter_title="Indus Valley Civilization", content_category="deep_dive")
    )
    project_dir = Path(project.root_dir)
    rights = AssetRightsLedger(conn, project_dir)

    buffer = BytesIO()
    Image.new("RGB", (1280, 720), (80, 92, 104)).save(buffer, format="JPEG")
    session = _FakeSession(buffer.getvalue())
    researcher = WikimediaCommonsVisualResearcher(project_dir, rights, session=session)
    scene = SceneSpec(
        scene_id="SCN_01",
        section_id="SEC_01",
        section_title="Harappa Excavation Site",
        learning_objective="Examine archaeological field evidence",
        narration_text="Archaeologists excavated the ancient settlement.",
        estimated_duration_sec=10,
        visual_category="Archaeological B-roll",
        on_screen_title="Harappa Excavation Site",
        metadata={"visual_type": "ARCHAEOLOGICAL_BROLL"},
    )

    result = researcher.research_scene(
        project.id, scene, "Indus Valley Harappa archaeological excavation photograph"
    )

    assert result["status"] == "ARCHIVAL_VISUAL_READY"
    assert Path(result["asset_path"]).is_file()
    assert result["provenance"]["licence"] == "CC BY 4.0"
    assert result["provenance"]["source_url"].startswith("https://commons.wikimedia.org/")
    registered = conn.execute(
        "SELECT COUNT(*) FROM assets WHERE project_id = ? AND rights_status = ?",
        (project.id, RightsStatus.LICENSED.value),
    ).fetchone()[0]
    assert registered == 2


class _FakeVideoSession:
    def __init__(self, video_bytes: bytes) -> None:
        self.headers: dict[str, str] = {}
        self.video_bytes = video_bytes

    def get(self, url: str, **kwargs):
        if "commons.wikimedia.org/w/api.php" in url:
            assert "filetype:video" in kwargs["params"]["gsrsearch"]
            return _FakeResponse(
                {
                    "query": {
                        "pages": [
                            {
                                "pageid": 456,
                                "title": "File:Harappa excavation moving footage.webm",
                                "canonicalurl": "https://commons.wikimedia.org/wiki/File:Harappa_excavation_moving_footage.webm",
                                "imageinfo": [
                                    {
                                        "mime": "video/webm",
                                        "width": 1280,
                                        "height": 720,
                                        "size": len(self.video_bytes),
                                        "url": "https://upload.wikimedia.org/example.webm",
                                        "extmetadata": {
                                            "LicenseShortName": {"value": "CC BY 4.0"},
                                            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                                            "Artist": {"value": "Example Moving Image Archivist"},
                                            "Credit": {"value": "Example Archive"},
                                            "ImageDescription": {"value": "Moving footage of Harappa excavation"},
                                        },
                                    }
                                ],
                            }
                        ]
                    }
                }
            )
        if url.startswith("https://upload.wikimedia.org/"):
            return _FakeResponse(binary=self.video_bytes)
        raise AssertionError(f"Unexpected URL: {url}")


def test_commons_prefers_licensed_moving_archival_footage_and_burns_credits(tmp_path: Path, monkeypatch) -> None:
    import aevora_studio.graphics.commons_media as media_module

    conn = init_db(tmp_path / "commons_video.db")
    project = ProjectManager(conn, tmp_path / "projects").create_project(
        ProjectCreate(name="Commons video", chapter_title="Indus Valley Civilization", content_category="deep_dive")
    )
    project_dir = Path(project.root_dir)
    rights = AssetRightsLedger(conn, project_dir)
    session = _FakeVideoSession(b"fake-webm-stream")
    researcher = WikimediaCommonsVisualResearcher(project_dir, rights, session=session)

    monkeypatch.setattr(media_module, "find_ffmpeg", lambda: "ffmpeg-test.exe")
    commands: list[list[str]] = []

    def fake_run(command, **kwargs):
        commands.append(list(command))
        if command[-1].endswith(".mp4"):
            Path(command[-1]).write_bytes(b"fake-but-nonempty-mp4-output" * 1000)
        return None

    monkeypatch.setattr(media_module.subprocess, "run", fake_run)
    scene = SceneSpec(
        scene_id="SCN_VIDEO_01",
        section_id="SEC_ARCH",
        section_title="Harappa Excavation Site",
        learning_objective="Examine archaeological field evidence",
        narration_text="Moving imagery shows the excavation context.",
        estimated_duration_sec=12,
        visual_category="Archaeological B-roll",
        on_screen_title="Harappa Excavation Site",
        metadata={"visual_type": "ARCHAEOLOGICAL_BROLL"},
    )

    result = researcher.research_scene(
        project.id, scene, "Indus Valley Harappa archaeological excavation moving footage"
    )

    assert result["status"] == "ARCHIVAL_VISUAL_READY"
    assert result["media_kind"] == "VIDEO"
    assert result["visual_kind"] == "ARCHAEOLOGICAL_BROLL"
    assert Path(result["asset_path"]).suffix == ".mp4"
    assert Path(result["asset_path"]).is_file()
    assert result["provenance"]["licence"] == "CC BY 4.0"
    assert any("overlay=0:0" in argument for command in commands for argument in command)
    registered = conn.execute(
        "SELECT COUNT(*) FROM assets WHERE project_id = ? AND rights_status = ?",
        (project.id, RightsStatus.LICENSED.value),
    ).fetchone()[0]
    assert registered == 2
