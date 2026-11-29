"""Tests for PracticeMCQGenerator, new UPSC knowledge packs, and Study Pack file serving."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from aevora_studio.db.database import init_db
from aevora_studio.db.schemas import ProjectCreate, VerificationStatus
from aevora_studio.projects.manager import ProjectManager
from aevora_studio.research.verifier import EvidenceEngine
from aevora_studio.teaching.engine import TeachingEngine
from aevora_studio.teaching.mcq_generator import PracticeMCQGenerator
from aevora_studio.web.app import create_app


def test_practice_mcq_generator_uses_only_verified_claims() -> None:
    gen = PracticeMCQGenerator()
    assert gen.generate("Empty", []) == []

    claims = [
        {
            "id": "clm_1",
            "statement": "Article 32 empowers the Supreme Court to issue five writs",
            "chapter_section": "Writs",
            "page_or_section": "Article 32",
        },
        {
            "id": "clm_2",
            "statement": "Article 226 grants High Courts wider writ jurisdiction",
            "chapter_section": "Writs",
            "page_or_section": "Article 226",
        },
    ]
    mcqs = gen.generate("Fundamental Rights", claims)
    assert len(mcqs) == 1
    assert mcqs[0]["label"] == "PRACTICE_QUESTION_NOT_UPSC_PYQ"
    assert mcqs[0]["correct_option"] == "C"
    assert mcqs[0]["source_claim_ids"] == ["clm_1", "clm_2"]
    assert "Article 32" in mcqs[0]["question"]


def test_teaching_engine_populates_question_bank_mcqs_when_verified(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "mcq.db")
    proj = ProjectManager(conn, tmp_path / "projects").create_project(
        ProjectCreate(name="Monsoon", chapter_title="Indian Monsoon System")
    )
    proj_dir = Path(proj.root_dir)
    ev = EvidenceEngine(conn, proj_dir)
    src = ev.add_source(proj.id, "NCERT XI", "NCERT", "PRIMARY_OFFICIAL", "https://ncert.nic.in")
    ev.add_claim(
        proj.id,
        "ITCZ shifts northward to 20-25 degrees North during summer.",
        "Thermal Mechanism",
        status=VerificationStatus.VERIFIED,
        source_id=src,
        page_or_section="Ch 4, p. 30",
    )

    TeachingEngine(conn, proj_dir).generate_teaching_package(
        project_id=proj.id,
        chapter_title=proj.chapter_title,
        chapter_map={"primary_papers": ["Mains GS Paper I"]},
    )
    qbank = json.loads((proj_dir / "teaching" / "question_bank.json").read_text(encoding="utf-8"))
    assert qbank["mcq_generation_status"].startswith("GENERATED_FROM_VERIFIED_CLAIMS")
    assert len(qbank["prelims_practice_mcqs"]) >= 1


def test_dashboard_knowledge_packs_and_study_pack_download(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "dash.db", projects_root=tmp_path / "projects")
    client = TestClient(app)

    packs = client.get("/api/knowledge-packs").json()
    pack_ids = {p["pack_id"] for p in packs}
    assert {
        "indus_valley_civilization",
        "fundamental_rights_article_12_35",
        "indian_monsoon_system",
    }.issubset(pack_ids)

    proj = client.post("/api/projects", json={"name": "FR", "chapter_title": "Fundamental Rights"}).json()
    pid = proj["id"]
    load_res = client.post(f"/api/projects/{pid}/load-knowledge-pack?pack_id=fundamental_rights_article_12_35")
    assert load_res.status_code == 200
    assert load_res.json()["claims_added"] == 8

    # Create a study pack file and fetch via endpoint
    t_dir = Path(proj["root_dir"]) / "teaching"
    t_dir.mkdir(parents=True, exist_ok=True)
    (t_dir / "interactive_revision.html").write_text("<html><body>Deck</body></html>", encoding="utf-8")

    dl = client.get(f"/api/projects/{pid}/study-pack/interactive_revision.html")
    assert dl.status_code == 200
    assert "Deck" in dl.text

    bad = client.get(f"/api/projects/{pid}/study-pack/..%2Fsecrets.txt")
    assert bad.status_code in {400, 404}
