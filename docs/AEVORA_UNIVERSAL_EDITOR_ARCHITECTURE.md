# Aevora Studio — Universal Video Creation & Editor Architecture

## 1. System Overview
**Aevora Studio** (`aevora_studio`) is a local-first, universal video creation, research, narration, and non-linear editing platform designed for Windows 11 CPU-constrained laptops (Intel Core i5-1135G7, 16 GB RAM, Intel Iris Xe integrated graphics).

## 2. Core Architectural Layers
1. **Universal Project & Preset Engine (`aevora_studio.universal.project_presets`)**:
   - Supports 15 project types (`documentary`, `historical_reconstruction`, `science_explainer`, `news_current_affairs`, `business_ad`, `marketing`, `youtube_long`, `short_vertical`, `travel_film`, `interview_podcast`, `music_video`, `animated_explainer`, `training_tutorial`, `upsc_exam_prep`, `custom`).
   - Supports 16:9, 9:16, 1:1, and custom aspect ratios/resolutions.
   - `StagePolicyEngine` dynamically selects applicable pipeline stages so commercial ads, music videos, and travel films never get forced through irrelevant syllabus/academic gates.
2. **Evidence & Narration Pipeline (`research`, `teaching`, `tts`, `audio`)**:
   - Optional claim-level evidence verification and contradiction detection for research documentaries and exam prep.
   - Dual-language Piper ONNX TTS (`en_US-ryan-medium` + `hi_IN-pratham-medium`) and conservative own-voice audio processing.
3. **Visuals, Animations & CPU-Safe FFmpeg Renderer (`graphics`, `storyboard`, `video`)**:
   - 10 CPU-safe documentary animations (`DocumentaryAnimationSuite`), transparent RGBA lower-thirds, 9:16 Shorts reframing, and `ProxyMediaGenerator` (960x540 editing proxies).
4. **Isolated NLE Integration (`editor/freecut` + `aevora_studio.editor`)**:
   - **FreeCut** (MIT License) is integrated as an isolated frontend editor under `editor/freecut/`.
   - `EditorHandoffEngine` bridges Aevora's automated pipeline to FreeCut via OpenTimelineIO (`.otio`), `freecut_project.json`, and explicit `compatibility_report.json`.
5. **Backwards Compatibility (`src/upsc_studio/` & SQLite v3 migration)**:
   - `upsc_studio` is retained as a module-level import shim aliasing `aevora_studio`.
   - SQLite schema v3 migrates existing v1/v2 databases non-destructively and restores legacy `upsc-studio-project` ZIP backups.
