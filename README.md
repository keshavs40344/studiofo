# Vactior Studio

Vactior Studio is a local-first universal video creation and editing platform. It combines an automated media-production workflow with an optional research/evidence profile and external non-linear editor handoff.

## Creative project types

Cinematic documentaries, historical reconstructions, science explainers, current-affairs videos, product advertisements, marketing, YouTube long-form, vertical Shorts/Reels, travel films, interviews, podcasts, music videos, animated explainers, training/tutorials and custom projects.

Exam-preparation and syllabus features remain optional project profiles; they are not the identity or a requirement of the application.

## Production capabilities

- PDF, DOCX, PPTX, XLSX, text and media ingestion with provenance and duplicate detection.
- Optional research, source/claim ledger, evidence review and date-bounded current-affairs discovery.
- Project presets, aspect ratios, resolution, frame-rate and platform targets.
- Script, storyboard, visual direction, maps, charts, animations and rights-aware media retrieval.
- Creator narration processing, subtitle generation and optional multilingual script/dubbing paths.
- FFmpeg scene rendering, camera moves, transitions, audio mixing, proxy media and vertical Shorts.
- OpenTimelineIO interchange and editable-project handoff for compatible editors.
- Separate technical, rights, evidence and human-review gates; editing a video never auto-approves public release.
- Persistent tasks, bounded retries, recovery, project backup and restoration.

## Installation

Python 3.11 or newer is required.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[docs,dev,charts]"
vactior
```

Open http://127.0.0.1:8765.

The internal implementation namespace remains compatible with existing scripts. The supported product name, distribution and console command are Vactior Studio, vactior-studio and vactior. Existing project databases and legacy imports remain supported.

## Editing handoff

The automated pipeline can export scene metadata and an OpenTimelineIO timeline. FreeCut is a separate MIT-licensed editor at https://github.com/walterlow/freecut; its complete source checkout is not bundled in this repository. A video exported from an external editor can be returned for technical QA and a new human review.

## Tests

Run python -m pytest -q. Windows CI also runs deterministic agent evaluations. Optional integrations are reported as installed only when their required executable or dependency is actually present.