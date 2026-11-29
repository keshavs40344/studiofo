"""Tests for premium Studio UI, /api/system/preflight, and desktop launcher."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from aevora_studio.desktop_launcher import find_available_port
from aevora_studio.web.app import create_app


def test_system_preflight_endpoint_and_premium_ui_elements(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "studio.db", projects_root=tmp_path / "projects")
    client = TestClient(app)

    res = client.get("/api/system/preflight")
    assert res.status_code == 200
    data = res.json()
    assert data["database_integrity"]["database_ok"] is True
    assert data["knowledge_packs_count"] >= 3
    assert "hardware" in data
    assert "piper_models" in data

    html_res = client.get("/")
    assert html_res.status_code == 200
    html = html_res.text
    for required_id in ("project-search", "w-progress-bar", "w-video-player", "knowledge-pack-card", "operations-card"):
        assert required_id in html


def test_desktop_launcher_finds_free_port() -> None:
    port = find_available_port("127.0.0.1", 8765)
    assert isinstance(port, int)
    assert 1024 <= port <= 65535
