"""Tests for InteractiveRevisionExporter, DocumentaryLowerThirds, AudioMixEngine, and Knowledge Pack APIs."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from aevora_studio.graphics.lower_thirds import DocumentaryLowerThirds
from aevora_studio.teaching.quiz_exporter import InteractiveRevisionExporter
from aevora_studio.video.audio_mix import AudioMixEngine
from aevora_studio.web.app import create_app


def _write_sine_wav(path: Path, freq_hz: float = 440.0, duration_sec: float = 1.0, rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(duration_sec * rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = bytearray()
        for i in range(n_samples):
            val = int(12000 * math.sin(2.0 * math.pi * freq_hz * i / rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))


def test_interactive_revision_exporter_creates_safe_html(tmp_path: Path) -> None:
    out = InteractiveRevisionExporter(tmp_path / "teaching").export(
        chapter_title="Indus Valley <ScriptTest>",
        flashcards=[{"front": "Harappa excavator?", "back": "Daya Ram Sahni (1921)"}],
        glossary=[{"term": "Cire Perdue", "definition": "Lost-wax bronze casting technique"}],
        key_takeaways=["Standardized 1:2:4 brick ratio"],
    )
    assert out.is_file()
    text = out.read_text(encoding="utf-8")
    assert "&lt;ScriptTest&gt;" in text
    assert "Daya Ram Sahni (1921)" in text
    assert "Cire Perdue" in text


def test_documentary_lower_thirds_and_youtube_chapters(tmp_path: Path) -> None:
    lt = DocumentaryLowerThirds(tmp_path)
    png = lt.render_lower_third("SCN_02", "Great Bath & Urban Sanitation", "NCERT XII Theme 1")
    assert png.is_file()
    with Image.open(png) as img:
        assert img.size == (1920, 1080)
        assert img.mode == "RGBA"

    chapters = lt.export_youtube_chapters([
        {"section_title": "Introduction", "duration_sec": 20.0},
        {"section_title": "Town Planning", "duration_sec": 65.0},
        {"section_title": "Decline", "duration_sec": 40.0},
    ])
    assert chapters.is_file()
    lines = chapters.read_text(encoding="utf-8").splitlines()
    assert lines == ["00:00 Introduction", "00:20 Town Planning", "01:25 Decline"]


def test_audio_mix_engine_ducks_background_music(tmp_path: Path) -> None:
    narr = tmp_path / "narration.wav"
    music = tmp_path / "music.wav"
    out = tmp_path / "mixed.wav"
    _write_sine_wav(narr, freq_hz=440.0, duration_sec=1.5)
    _write_sine_wav(music, freq_hz=220.0, duration_sec=1.0)

    mixed = AudioMixEngine().mix_with_ducked_music(narr, music, out, music_volume=0.08)
    assert mixed.is_file()
    assert mixed.stat().st_size > 1000


def test_knowledge_pack_and_study_pack_web_endpoints(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "kp.db", projects_root=tmp_path / "projects")
    client = TestClient(app)

    packs_res = client.get("/api/knowledge-packs")
    assert packs_res.status_code == 200
    packs = packs_res.json()
    assert any(p["pack_id"] == "indus_valley_civilization" for p in packs)

    created = client.post("/api/projects", json={"name": "IVC API Test", "chapter_title": "Indus Valley Civilization"})
    assert created.status_code == 200
    pid = created.json()["id"]

    loaded = client.post(f"/api/projects/{pid}/load-knowledge-pack?pack_id=indus_valley_civilization")
    assert loaded.status_code == 200
    assert loaded.json()["claims_added"] == 20
    assert loaded.json()["sources_added"] == 4

    bad = client.post(f"/api/projects/{pid}/load-knowledge-pack?pack_id=../secret")
    assert bad.status_code == 400

    sp = client.get(f"/api/projects/{pid}/study-pack")
    assert sp.status_code == 200
    assert sp.json()["project_id"] == pid
