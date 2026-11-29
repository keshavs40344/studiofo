# Vactior Studio — Universal Video Creation & Editor Architecture

## 1. System overview

Vactior Studio is a local-first universal video creation platform with an automated media-production pipeline, optional research/evidence tools, creator narration processing, and an external non-linear editor handoff. The supported product distribution and console command are `vactior-studio` and `vactior`.

## 2. Creative project system

The project profile supports documentary, historical reconstruction, science explainer, news/current affairs, business advertisement, marketing, long-form YouTube, vertical short-form, travel film, interview/podcast, music video, animated explainer, training/tutorial, optional exam-preparation, and custom creative workflows. Aspect ratios include 16:9, 9:16, 1:1 and custom resolutions. Resolution, frame rate, platform, visual treatment, audience, language, narration mode, editing preset and export profile are stored with each project.

`StagePolicyEngine` selects relevant research and narration stages by project type. Research/source verification remains applicable to research-sensitive projects; syllabus mapping is reserved for the optional exam-preparation profile. Silent-caption projects can create a silent audio bed and timed captions without requiring a narration recording.

## 3. Media production

- Research/source ledger, claim verification and cutoff-aware current-affairs discovery.
- Scene-level storyboards, source-linked visuals, maps, charts, animations and rights-aware media retrieval.
- Creator voice processing, subtitles, optional multilingual scripts/dubbing.
- FFmpeg rendering with per-scene camera motion, project visual grade, transitions and audio mixing.
- CPU-safe proxy generation and optional C++20 media worker.
- Separate rights, academic, technical, manual review and publication approval gates.

## 4. External editor integration

FreeCut is a separate MIT-licensed browser editor. The full upstream editor source, dependencies and built UI are not bundled in this repository; the adapter detects this accurately. Upstream: https://github.com/walterlow/freecut

Vactior exports a FreeCut `.freecut.zip` bundle containing `manifest.json`, `project.json`, media files, video/audio/title tracks, narration and subtitle sidecars where present. It also exports OpenTimelineIO and a compatibility report. The bundle includes uploaded project source assets in the editor media library. Unsupported properties remain documented in the compatibility report or Vactior-side metadata; this is not guaranteed to be a lossless roundtrip.

An edited MP4 can be imported back after FFmpeg decode validation. The previous final video is backed up and the project returns to `NEEDS_REVIEW`; editor import does not clear rights or approve publication.

## 5. Native media worker

The optional C++20 worker invokes the existing FFmpeg executable with argument arrays (not a shell) for media decode validation and CPU-safe proxy MP4 creation. CMake/MSVC builds and a version smoke test run in Windows CI. The Python/FFmpeg implementation remains the fallback when the native executable is absent.

## 6. Compatibility and migration

SQLite schema migration adds universal project-profile columns while retaining existing project records. Existing legacy project databases are reused in place when present instead of silently switching to a new empty Vactior database. Legacy Python imports and old project-backup formats remain supported as compatibility paths.

## 7. Hardware

Primary target: Windows 11, Intel Core i5-1135G7, 16 GB RAM and Intel Iris Xe integrated graphics. The default path is CPU-safe. GPU features and optional model-backed features are capability-gated; the native C++ worker does not replace FFmpeg.

## 8. Verification boundaries

CI verifies imports, configuration, C++ build/smoke tests, automated Python tests and deterministic agent evaluation. CI does not certify a complete user-produced documentary, the upstream FreeCut browser editor installation, all local codecs, every media licence, or public channel uploads.