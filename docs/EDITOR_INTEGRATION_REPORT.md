# Aevora Studio — FreeCut Editor Integration Report

## 1. Integration Architecture
**FreeCut** (`https://github.com/walterlow/freecut`, MIT License) is integrated as an **isolated frontend NLE application** under `editor/freecut/`, connected to Aevora Studio's Python backend via `aevora_studio.editor`.

## 2. What Is Functional
- **Capability & Availability Detection (`FreeCutBridge`):** Inspects `editor/freecut/package.json`, `LICENSE`, `node_modules/`, `dist/`, and host `node`/`npm` availability.
- **Bidirectional Handoff (`EditorHandoffEngine`):**
  - `POST /api/projects/{id}/editor/export` packages scene clips, narration WAV, SRT subtitles, OpenTimelineIO (`timeline.otio`), `freecut_project.json`, and an explicit `compatibility_report.json`.
  - `POST /api/projects/{id}/editor/import` ingests manually exported `.mp4`/`.webm`/`.mov` files back into `render/final/` and runs `QAAuditor` technical checks.
- **CPU-Safe Proxy Media (`ProxyMediaGenerator`):** Generates 960x540 `ultrafast` H.264 proxies for smooth timeline scrubbing on Intel Core i5-1135G7 / 16 GB RAM.
- **Server-Side Fallback:** Full automated FFmpeg rendering remains available even when `editor/freecut` `node_modules` are not installed.

## 3. What Is Optional / Requires Installation
- **Running FreeCut UI Locally:** Requires installing npm dependencies inside `editor/freecut/` (`cd editor/freecut && npm install && npm run dev`). Node.js (`v24.18.0`) and npm (`11.16.0`) are already present on the host; `npm install` was not forced during Python CI to keep the repository lightweight.
- **C++ Native Extensions:** No C++ compiler (`cl.exe`, `g++`, `clang++`) is installed on the host PATH; therefore native C++ compilation is not required or assumed, and all video/audio processing runs via prebuilt FFmpeg/ONNX/WebCodecs runtimes.

## 4. Compatibility & Unsupported Property Reporting
- `EditorHandoffEngine.export_to_editor()` never silently discards metadata: unsupported NLE properties (such as academic `source_citations` or custom transitions) are logged explicitly in `editor_handoff/compatibility_report.json`.
- Browser-side WebCodecs/WebGPU rendering depends on a modern Chromium-based browser; if unavailable on a host, Aevora's FFmpeg CPU pipeline serves as the guaranteed fallback.
