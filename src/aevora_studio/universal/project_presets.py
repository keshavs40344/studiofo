"""Universal creative project presets, format definitions, and stage policy engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


UNIVERSAL_PROJECT_TYPES: tuple[str, ...] = (
    "documentary",
    "historical_reconstruction",
    "science_explainer",
    "news_current_affairs",
    "business_ad",
    "marketing",
    "youtube_long",
    "short_vertical",
    "travel_film",
    "interview_podcast",
    "music_video",
    "animated_explainer",
    "training_tutorial",
    "upsc_exam_prep",
    "custom",
)

ASPECT_RATIO_PRESETS: dict[str, dict[str, Any]] = {
    "16:9": {"label": "Landscape 16:9 (YouTube / Documentary)", "default_resolution": "1920x1080"},
    "9:16": {"label": "Vertical 9:16 (Shorts / Reels)", "default_resolution": "1080x1920"},
    "1:1": {"label": "Square 1:1 (LinkedIn / Social Feed)", "default_resolution": "1080x1080"},
    "custom": {"label": "Custom Aspect Ratio", "default_resolution": "1920x1080"},
}


@dataclass(frozen=True)
class ProjectPreset:
    """Ready-made creative project template."""
    preset_id: str
    label: str
    project_type: str
    aspect_ratio: str
    resolution: str
    video_format: str
    target_platform: str
    visual_style: str
    narration_type: str
    requires_source_verification: bool
    requires_syllabus_mapping: bool
    default_duration_min: int


READY_MADE_PRESETS: dict[str, ProjectPreset] = {
    "cinematic_documentary": ProjectPreset(
        preset_id="cinematic_documentary",
        label="Cinematic Documentary (16:9)",
        project_type="documentary",
        aspect_ratio="16:9",
        resolution="1920x1080",
        video_format="mp4",
        target_platform="youtube",
        visual_style="cinematic_documentary",
        narration_type="own_voice",
        requires_source_verification=True,
        requires_syllabus_mapping=False,
        default_duration_min=15,
    ),
    "business_ad": ProjectPreset(
        preset_id="business_ad",
        label="Business & Product Advertisement (16:9)",
        project_type="business_ad",
        aspect_ratio="16:9",
        resolution="1920x1080",
        video_format="mp4",
        target_platform="youtube",
        visual_style="corporate_clean",
        narration_type="voiceover_plus_music",
        requires_source_verification=False,
        requires_syllabus_mapping=False,
        default_duration_min=2,
    ),
    "short_vertical_reel": ProjectPreset(
        preset_id="short_vertical_reel",
        label="YouTube Shorts / Reels Vertical (9:16)",
        project_type="short_vertical",
        aspect_ratio="9:16",
        resolution="1080x1920",
        video_format="mp4",
        target_platform="youtube_shorts",
        visual_style="dynamic_social",
        narration_type="own_voice",
        requires_source_verification=False,
        requires_syllabus_mapping=False,
        default_duration_min=1,
    ),
    "square_marketing": ProjectPreset(
        preset_id="square_marketing",
        label="Square Social Marketing (1:1)",
        project_type="marketing",
        aspect_ratio="1:1",
        resolution="1080x1080",
        video_format="mp4",
        target_platform="linkedin",
        visual_style="corporate_clean",
        narration_type="voiceover_plus_music",
        requires_source_verification=False,
        requires_syllabus_mapping=False,
        default_duration_min=2,
    ),
    "science_explainer": ProjectPreset(
        preset_id="science_explainer",
        label="Science & Tech Animated Explainer (16:9)",
        project_type="science_explainer",
        aspect_ratio="16:9",
        resolution="1920x1080",
        video_format="mp4",
        target_platform="youtube",
        visual_style="minimal_explainer",
        narration_type="own_voice",
        requires_source_verification=True,
        requires_syllabus_mapping=False,
        default_duration_min=10,
    ),
    "podcast_interview": ProjectPreset(
        preset_id="podcast_interview",
        label="Interview & Podcast Video (16:9)",
        project_type="interview_podcast",
        aspect_ratio="16:9",
        resolution="1920x1080",
        video_format="mp4",
        target_platform="podcast",
        visual_style="minimal_explainer",
        narration_type="own_voice",
        requires_source_verification=False,
        requires_syllabus_mapping=False,
        default_duration_min=30,
    ),
    "music_video": ProjectPreset(
        preset_id="music_video",
        label="Music Video & Visuals (16:9)",
        project_type="music_video",
        aspect_ratio="16:9",
        resolution="1920x1080",
        video_format="mp4",
        target_platform="youtube",
        visual_style="cinematic_documentary",
        narration_type="silent_captions",
        requires_source_verification=False,
        requires_syllabus_mapping=False,
        default_duration_min=4,
    ),
    "upsc_exam_prep": ProjectPreset(
        preset_id="upsc_exam_prep",
        label="UPSC Exam Prep Profile (16:9)",
        project_type="upsc_exam_prep",
        aspect_ratio="16:9",
        resolution="1920x1080",
        video_format="mp4",
        target_platform="youtube",
        visual_style="cinematic_documentary",
        narration_type="own_voice",
        requires_source_verification=True,
        requires_syllabus_mapping=True,
        default_duration_min=20,
    ),
}


class StagePolicyEngine:
    """Selects applicable pipeline stages based on project_type and narration_type."""

    RESEARCH_REQUIRED_TYPES = {
        "documentary",
        "historical_reconstruction",
        "science_explainer",
        "news_current_affairs",
        "upsc_exam_prep",
    }
    SYLLABUS_REQUIRED_TYPES = {"upsc_exam_prep"}

    @classmethod
    def select_stages(
        cls,
        project_type: str = "documentary",
        narration_type: str = "own_voice",
        content_category: str | None = None,
    ) -> dict[str, Any]:
        """Return stage activation policy so irrelevant stages are never forced."""
        eff_type = project_type
        if content_category == "upsc" and project_type == "documentary":
            eff_type = "upsc_exam_prep"

        needs_research = eff_type in cls.RESEARCH_REQUIRED_TYPES
        needs_syllabus = eff_type in cls.SYLLABUS_REQUIRED_TYPES
        needs_voice = narration_type != "silent_captions"

        stages = {
            "ingestion": {"enabled": True, "reason": "Input assets/brief ingestion"},
            "academic": {
                "enabled": needs_research or needs_syllabus,
                "syllabus_mapping": needs_syllabus,
                "source_verification": needs_research,
                "reason": "Required for research/exam projects; skipped for ads, music, travel, and custom creative projects",
            },
            "teaching": {"enabled": True, "reason": "Script & narrative structure generation"},
            "visuals": {"enabled": True, "reason": "Storyboard, graphics, and animations"},
            "voice": {
                "enabled": needs_voice,
                "reason": "Narration & subtitle alignment" if needs_voice else "Skipped for silent/captions-only preset",
            },
            "render": {"enabled": True, "reason": "FFmpeg timeline assembly & export"},
            "qa": {"enabled": True, "reason": "Technical & rights clearance QA"},
        }
        return {
            "project_type": eff_type,
            "narration_type": narration_type,
            "requires_syllabus_mapping": needs_syllabus,
            "requires_source_verification": needs_research,
            "stages": stages,
        }
