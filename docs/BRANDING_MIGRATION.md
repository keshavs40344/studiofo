# Aevora Studio — Branding & Package Migration Plan

## 1. Overview
This document records the repository-wide transformation from **UPSC Studio** (`upsc_studio`) to **Aevora Studio** (`aevora_studio`) on branch `feature/aevora-universal-studio`.

## 2. Pre-Migration Safety Actions
- **Database Backups:** Existing SQLite databases (`upsc_studio.db`, `indus_valley_production.db`, `universal_acceptance.db`) were backed up to `backups/pre_aevora_migration/` prior to schema or package changes.
- **Branch Isolation:** All work is performed on `feature/aevora-universal-studio` branched from `phase17/recovery-runtime-integration`. `main` and PR #2 remain untouched.

## 3. File-Level Migration Scope
- **Package Rename:** `src/upsc_studio/` → `src/aevora_studio/` (119+ Python files across `src/`, `tests/`, `scripts/`).
- **Backwards-Compatibility Layer:** `src/upsc_studio/__init__.py` retained as a lightweight compatibility shim aliasing `upsc_studio` submodules to `aevora_studio` so existing user scripts and imports do not break.
- **Packaging & Configuration:** `pyproject.toml` updated to `name = "aevora-studio"` with `aevora_studio` as primary package and `upsc_studio` compatibility retained.
- **Public Branding:** Dashboard HTML title/headers, CLI output, lower-thirds defaults, script headers, and README updated to **Aevora Studio**.
- **Domain Datasets Preserved:** `data/upsc_syllabus_v1.json`, `data/gs_profiles.json`, `data/pyq_bank.json`, and `data/knowledge_packs/` are preserved intact as optional domain profiles rather than the application's sole identity.
- **Database Schema Migration (v2 → v3):** Existing `projects` rows are preserved; universal project columns (`project_type`, `video_format`, `aspect_ratio`, `resolution`, `target_platform`, `audience`, `language`, `visual_style`, `narration_type`, `editing_preset`, `export_profile`) are added via non-destructive `ALTER TABLE` migrations with safe defaults.
