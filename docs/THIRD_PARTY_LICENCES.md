# Third-Party Licences & Open-Source Integration Audit

Aevora Studio prioritizes **MIT**, **Apache-2.0**, and **BSD**-licensed local-first components with zero mandatory paid cloud APIs.

## 1. Integrated & Audited Open-Source Components

| Component | GitHub / Upstream URL | Licence | Platform & Runtime | Role in Aevora Studio | Security / Licence Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FreeCut** | https://github.com/walterlow/freecut | **MIT** | Node.js 24+, React 19, TypeScript, WebCodecs/WebGPU | Isolated multi-track NLE (timeline, keyframes, transitions, LUTs, captions) | Original MIT `LICENSE` preserved at `editor/freecut/LICENSE`. Requires Chromium browser for WebCodecs. |
| **FFmpeg / imageio-ffmpeg** | https://github.com/imageio/imageio-ffmpeg | **BSD-2-Clause** (wrapper) / LGPL-GPL binary | Windows x64 CPU (`libx264`) | Server-side video assembly, proxy generation, audio mixing, ducking | Runs locally as subprocess; CPU-safe `veryfast`/`ultrafast` presets. |
| **Piper TTS (`piper-tts`)** | https://github.com/rhasspy/piper | **MIT** | Python / ONNX Runtime (CPU) | Local neural speech synthesis (`en_US-ryan-medium`, `hi_IN-pratham-medium`) | 100% offline inference; MIT voice models. |
| **FastAPI & Pydantic** | https://github.com/fastapi/fastapi | **MIT** | Python 3.11+ | Local web control centre API & schema validation | Zero telemetry, bound to `127.0.0.1`. |
| **Pillow** | https://github.com/python-pillow/Pillow | **HPND (MIT-like)** | Python 3.11+ | 1080p vector/raster graphics, lower thirds, animation frames | Local image synthesis. |
| **psutil** | https://github.com/giampaolo/psutil | **BSD-3-Clause** | Windows / Cross-platform | CPU, RAM, and disk monitoring for batch throttling | Read-only system telemetry. |

## 2. Evaluated Open-Source Candidates (Not Bundled by Default to Keep Footprint Light)

| Candidate | GitHub URL | Licence | Maintenance / Compatibility | Hardware / Footprint Notes |
| :--- | :--- | :--- | :--- | :--- |
| **OpenTimelineIO** | https://github.com/AcademySoftwareFoundation/OpenTimelineIO | **Apache-2.0** | Active; Python + C++ | Aevora writes standard `.otio` JSON directly without requiring a C++ compiler on Windows. |
| **Manim Community** | https://github.com/ManimCommunity/manim | **MIT** | Active; Python + Cairo/LaTeX | Optional integration via `manim_worker.py`; heavy LaTeX footprint kept optional. |
| **faster-whisper** | https://github.com/SYSTRAN/faster-whisper | **MIT** | Active; CTranslate2 CPU/GPU | Optional speech-to-text alignment; requires explicit user model download confirmation. |
| **PySceneDetect** | https://github.com/Breakthrough/PySceneDetect | **BSD-3-Clause** | Active; Python + OpenCV | Optional automated shot/scene boundary detection for imported raw footage. |
| **Mediabunny** | https://github.com/Vanilagy/mediabunny | **MIT** | Active; TypeScript / WebCodecs | Bundled inside `editor/freecut` for browser MP4/WebM/MOV muxing. |
