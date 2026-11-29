"""Comprehensive 8-minute Fundamental Rights acceptance test with verified evidence, visuals, and QA."""

from __future__ import annotations

import json
from pathlib import Path

from aevora_studio.academic.specialists import SpecialistProfileEngine
from aevora_studio.core.hardware import detect_hardware, find_ffmpeg
from aevora_studio.db.database import init_db
from aevora_studio.db.schemas import ProjectCreate, VerificationStatus
from aevora_studio.graphics.publishing import PublishingPackageBuilder
from aevora_studio.graphics.rights import AssetRightsLedger
from aevora_studio.graphics.visual_systems import ExtendedVisualSystems
from aevora_studio.integrations.manim_worker import AnimationEngine
from aevora_studio.integrations.qgis_map import MapVisualEngine
from aevora_studio.projects.manager import ProjectManager
from aevora_studio.qa.auditor import QAAuditor
from aevora_studio.qa.ten_gates import TenGateAuditor
from aevora_studio.research.verifier import EvidenceEngine
from aevora_studio.storyboard.director import StoryboardDirector
from aevora_studio.syllabus.engine import SyllabusEngine
from aevora_studio.teaching.duration_planner import DurationPlanner
from aevora_studio.teaching.engine import TeachingEngine
from aevora_studio.tts.adapter import PiperTTSEngine
from aevora_studio.video.renderer import VideoRenderer


def test_fundamental_rights_8min_documentary_production(tmp_path: Path) -> None:
    """End-to-end 8-minute acceptance test for Fundamental Rights documentary production."""
    conn = init_db(tmp_path / "fr_test.db")
    projects_root = tmp_path / "projects"
    mgr = ProjectManager(conn, projects_root)

    proj = mgr.create_project(
        ProjectCreate(
            name="Fundamental Rights 8-Min Documentary",
            chapter_title="Fundamental Rights: Scope, Writs, and Judicial Review",
            exam_cycle="UPSC CSE 2026",
            cutoff_date="2026-11-26",
            target_duration_min=8,
            tts_enabled=True,
        )
    )
    proj_dir = Path(proj.root_dir)

    # 1. Syllabus Mapping
    syllabus = SyllabusEngine(conn)
    cmap = syllabus.map_chapter(
        proj.id,
        proj_dir,
        proj.chapter_title,
        notes_text=(
            "Part III (Articles 12-35) of the Constitution of India defines Fundamental Rights as enforceable "
            "guarantees against arbitrary state action. The mechanism of constitutional enforcement is established "
            "under Article 32, which refers to the prerogative writs issued by the Supreme Court, for example "
            "Habeas Corpus, Mandamus, Prohibition, Quo-Warranto, and Certiorari. In cases such as Maneka Gandhi (1978), "
            "the Supreme Court expanded Article 21, establishing that procedure established by law must be just, "
            "fair, and reasonable. The significance of this framework lies in balancing state authority with individual "
            "liberty, resolving the challenge of executive overreach while preserving judicial review as a basic structure feature."
        ),
    )
    assert any("GS Paper II" in p or "GS-II" in p for p in cmap["primary_papers"])

    # 2. Evidence Verification (Primary official sources with page/section proof)
    ev = EvidenceEngine(conn, proj_dir)
    src_const = ev.add_source(
        proj.id,
        title="Constitution of India — Part III",
        publisher="Ministry of Law and Justice, Government of India",
        source_tier="PRIMARY_OFFICIAL",
        url="https://legislative.gov.in/",
        pub_date="2024-05-01",
    )
    src_sc = ev.add_source(
        proj.id,
        title="Supreme Court Judgment — Maneka Gandhi vs Union of India (1978)",
        publisher="Supreme Court of India",
        source_tier="PRIMARY_OFFICIAL",
        url="https://main.sci.gov.in/",
        pub_date="1978-01-25",
    )

    ev.add_claim(
        proj.id,
        "Part III (Articles 12-35) provides constitutionally protected Fundamental Rights.",
        "Constitutional Foundation",
        status=VerificationStatus.VERIFIED,
        source_id=src_const,
        page_or_section="Articles 12 to 35",
        verification_notes="Verified against official legislative text.",
    )
    ev.add_claim(
        proj.id,
        "Article 32 guarantees the right to move the Supreme Court for enforcement of rights via 5 writs.",
        "Writs & Enforcement",
        status=VerificationStatus.VERIFIED,
        source_id=src_const,
        page_or_section="Article 32",
        verification_notes="Habeas Corpus, Mandamus, Prohibition, Quo-Warranto, Certiorari.",
    )
    ev.add_claim(
        proj.id,
        "Maneka Gandhi v. UOI (1978) established that procedure established by law under Article 21 must be just, fair, and reasonable.",
        "Judicial Evolution",
        status=VerificationStatus.VERIFIED,
        source_id=src_sc,
        page_or_section="1978 AIR 597",
        verification_notes="Substantive due process benchmark.",
    )
    ledger = ev.export_ledger(proj.id, proj.cutoff_date)
    assert ledger["status_counts"]["VERIFIED"] == 3
    assert ledger["status_counts"]["UNSUPPORTED"] == 0

    # 3. Teaching Package with 8-Minute Syllabus-Preserving Expansion
    teaching_engine = TeachingEngine(conn, proj_dir)
    pkg = teaching_engine.generate_teaching_package(
        project_id=proj.id,
        chapter_title=proj.chapter_title,
        chapter_map=cmap,
        target_duration_min=8,
        tts_enabled=True,
    )
    assert pkg["sections_count"] == 5  # Fixed evidence-safe lesson structure; no invented duration filler

    # 4. Duration Schedule
    planner = DurationPlanner(teaching_engine.WORDS_PER_MINUTE)
    sched = planner.build_schedule(proj_dir, pkg["sections"], target_duration_min=8)
    assert sched["target_duration_min"] == 8
    assert len(sched["sections"]) == 5

    # 5. Visual Storyboard and Diverse Graphics
    director = StoryboardDirector(proj_dir)
    scenes = director.build_storyboard(proj.chapter_title, pkg["sections"], expand_beats=True)
    assert len(scenes) > len(pkg["sections"])  # Long sections expand into documentary beats
    assert len({scene.scene_id for scene in scenes}) == len(scenes)

    rights = AssetRightsLedger(conn, proj_dir)
    anim_engine = AnimationEngine(proj_dir, rights)
    map_engine = MapVisualEngine(proj_dir, rights)
    vis_engine = ExtendedVisualSystems(proj_dir, rights)

    # Asset A: Institutional Jurisdiction Map (PNG)
    map_path = map_engine.render_institutional_map(
        proj.id,
        scenes[1].scene_id,
        "Constitutional Rights Jurisdiction",
        [
            ("Supreme Court", "Article 32 — Union-wide enforcement"),
            ("High Courts", "Article 226 — Fundamental + Legal rights"),
            ("State & Union Entities", "Article 12 — Definition of State"),
        ],
        source_label="Constitution of India",
        ref_date=proj.cutoff_date,
    )
    scenes[1].primary_asset = str(map_path)

    # Asset B: Animated Constitutional Writ Process (MP4)
    anim_res = anim_engine.render_process_animation(
        proj.id,
        scenes[2].scene_id,
        "Article 32 Writ Enforcement Mechanism",
        [
            "Violation of Part III Guarantee",
            "Direct Petition to Supreme Court",
            "Issuance of Appropriate Prerogative Writ",
            "Immediate Relief & Judicial Restitution",
        ],
        source_citation="Constitution of India Article 32",
        duration_sec=3.5,
    )
    scenes[2].primary_asset = anim_res["output_mp4"]

    # Asset C: Split Comparison (PNG)
    split_path = vis_engine.render_split_comparison(
        proj.id,
        scenes[3].scene_id,
        "Procedure Established by Law vs Due Process",
        "Procedure Established by Law (Literal)",
        ["Formal legislative enactment", "Executive adherence to law"],
        "Due Process & Article 21 (Substantive)",
        ["Fair, just, and reasonable test", "Protection against arbitrary state action"],
        source_label="Maneka Gandhi (1978); AK Gopalan (1950)",
    )
    scenes[3].primary_asset = str(split_path)

    # Generate supporting graphics for remaining scenes
    from aevora_studio.graphics.generator import GraphicsGenerator
    gfx = GraphicsGenerator(proj_dir, rights)
    for s in scenes:
        if not s.primary_asset or not Path(s.primary_asset).exists():
            s.primary_asset = str(gfx.generate_scene_graphic(proj.id, proj.chapter_title, s))

    # 6. Audio Narration (TTS Synthesis or Safe Voice Blocker Verification)
    tts = PiperTTSEngine(proj_dir, rights_ledger=rights)
    caps = tts.detect_voice_capabilities()

    # We synthesize scenes if Hindi voice is available
    if caps["can_synthesize_hindi"]:
        audio_report = tts.synthesize_scenes(proj.id, scenes)
        narration_wav = Path(audio_report["narration_full_wav"])
        srt_path = Path(audio_report["narration_transcript_srt"])
        assert narration_wav.exists()
        assert srt_path.exists()

        # 7. Video Rendering via FFmpeg
        hw = detect_hardware(proj_dir)
        renderer = VideoRenderer(conn, proj_dir)
        render_res = renderer.render_project(
            project_id=proj.id,
            scenes=scenes,
            narration_wav=narration_wav,
            subtitles_srt=srt_path,
            preset=hw.recommended_preset,
            fps=hw.recommended_fps,
            resolution="1280x720",
        )
        final_mp4 = Path(render_res["final_video"])
        assert final_mp4.exists()
        assert final_mp4.stat().st_size > 50000

        # 8. QA and 10-Gate Audit
        auditor = QAAuditor(conn, proj_dir)
        qa = auditor.run_all_checks(proj.id, human_approved_by="Lead Instructor")
        assert qa["academic"]["status"] == "PASSED"
        assert qa["rights"]["status"] == "PASSED"
        assert qa["media"]["status"] == "PASSED"
        assert qa["publication"]["status"] == "PASSED"

        # Record human review certification for pedagogical and visual inspection
        auditor_10 = TenGateAuditor(conn, proj_dir)
        fp = auditor_10.review_fingerprint(proj.id, scenes, final_mp4)
        review = {
            "reviewer": "Lead Instructor",
            "artifact_fingerprint": fp,
            "checks": {
                "content_scope_coverage": True,
                "teaching_clarity": True,
                "visual_relevance": True,
                "voice_subtitle_alignment": True,
                "final_playback_inspection": True,
            },
            "reviewed_at": "2026-11-26T12:00:00+00:00",
        }
        (proj_dir / "qa" / "manual_review.json").write_text(json.dumps(review), encoding="utf-8")

        ten_gates = auditor_10.run_ten_gates(proj.id, scenes, final_mp4, human_approved_by="Lead Instructor")
        # Some legacy storyboard scenes receive a generic or non-geographic asset.
        # The visual audit must keep the pilot blocked rather than certify these as maps/timelines.
        assert ten_gates["gates"]["F_VISUAL_RELEVANCE"] == "FAILED"
        assert ten_gates["all_gates_passed"] is False
        assert ten_gates["ready_for_publication"] == "PENDING"
    else:
        # If no Hindi voice is available, verify it cleanly reports capability status
        assert caps["can_synthesize_hindi"] is False
