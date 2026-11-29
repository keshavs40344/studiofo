"""FastAPI local desktop web application for Vactior Studio."""

from __future__ import annotations

import json
import re
import requests
import uuid
from pathlib import Path
from urllib.parse import urlparse
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from aevora_studio.core.hardware import detect_hardware
from aevora_studio.core.paths import DEFAULT_DB_PATH, DEFAULT_PROJECTS_DIR, sha256_file
from aevora_studio.db.database import init_db
from aevora_studio.db.schemas import (
    ClaimVerificationRequest,
    DubLanguageRequest,
    ManualRetryRequest,
    ManualQAReview,
    ProjectCreate,
    ProjectStatus,
    RightsStatus,
    ResearchClaimCreate,
    ResearchDiscoveryRequest,
    ResearchSourceCreate,
    YouTubePublishRequest,
    SceneSpec,
    VerificationStatus,
    utc_now_iso,
)
from aevora_studio.agents.runtime import AgentTaskStore
from aevora_studio.agents.supervisor import ExecutiveProducer
from aevora_studio.projects.manager import ProjectManager
from aevora_studio.qa.ten_gates import TenGateAuditor
from aevora_studio.research.verifier import EvidenceEngine
from aevora_studio.research.discovery import ResearchDiscovery
from aevora_studio.i18n.translation import LANGUAGE_LABELS, TranslationService, TranslationUnavailable
from aevora_studio.audio.processor import VoiceAudioProcessor
from aevora_studio.tts.adapter import PiperTTSEngine
from aevora_studio.graphics.rights import AssetRightsLedger
from aevora_studio.video.renderer import VideoRenderer
from aevora_studio.publishing.youtube_publisher import YouTubePublisher
from aevora_studio.pipeline.monitoring import RuntimeMonitor
from aevora_studio.pipeline.recovery import RecoveryCoordinator

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Vactior Studio — Universal Video Creation & Editing</title>
  <style>
    :root { --bg: #0b1120; --surface: #131c31; --surface-alt: #0f172a; --border: rgba(148, 163, 184, 0.18); --accent: #f59e0b; --accent-2: #38bdf8; --text: #f8fafc; --muted: #94a3b8; }
    body { font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; background: radial-gradient(circle at top right, #172554 0%, var(--bg) 45%); color: var(--text); margin: 0; padding: 24px; min-height: 100vh; }
    .topbar { max-width: 1440px; margin: 0 auto 20px; display: flex; justify-content: space-between; align-items: center; padding: 14px 20px; background: rgba(19, 28, 49, 0.85); backdrop-filter: blur(10px); border: 1px solid var(--border); border-radius: 12px; }
    .grid { display: grid; grid-template-columns: 360px 1fr; gap: 20px; max-width: 1440px; margin: auto; }
    .card { background: rgba(19, 28, 49, 0.9); border: 1px solid var(--border); border-radius: 12px; padding: 18px; margin-bottom: 16px; box-shadow: 0 8px 24px rgba(0,0,0,0.25); }
    h1, h2, h3, h4 { margin-top: 0; color: var(--accent); letter-spacing: -0.01em; }
    label { display: block; margin: 10px 0 4px; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }
    input, textarea, select { width: 100%; box-sizing: border-box; padding: 9px 11px; border-radius: 8px; border: 1px solid #334155; background: var(--surface-alt); color: var(--text); font-size: 14px; }
    input:focus, textarea:focus, select:focus { outline: none; border-color: var(--accent-2); }
    button { background: linear-gradient(135deg, #f59e0b, #d97706); color: #0f172a; font-weight: 700; border: none; padding: 10px 15px; border-radius: 8px; cursor: pointer; margin-top: 10px; transition: transform 0.12s, opacity 0.12s; }
    button:hover { transform: translateY(-1px); opacity: 0.95; }
    button.secondary { background: linear-gradient(135deg, #38bdf8, #0284c7); color: #0f172a; }
    .badge { display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 11px; font-weight: 700; background: #334155; letter-spacing: 0.03em; }
    .PASSED, .COMPLETED, .APPROVED { background: #166534; color: #dcfce7; }
    .FAILED { background: #991b1b; color: #fee2e2; }
    .PENDING, .WAITING_FOR_VOICE, .NEEDS_REVIEW, .REVIEW_REQUIRED { background: #92400e; color: #fef3c7; }
    pre { background: var(--surface-alt); padding: 12px; border-radius: 8px; border: 1px solid var(--border); overflow-x: auto; font-size: 12px; max-height: 320px; }
    .proj-item { padding: 10px; border-bottom: 1px solid var(--border); cursor: pointer; border-radius: 6px; transition: background 0.12s; }
    .proj-item:hover { background: rgba(56, 189, 248, 0.08); }
    .progress-track { width: 100%; height: 10px; background: #0f172a; border-radius: 999px; overflow: hidden; border: 1px solid var(--border); margin: 8px 0 14px; }
    .progress-fill { height: 100%; width: 0%; background: linear-gradient(90deg, #38bdf8, #f59e0b); transition: width 0.3s ease; }
    a { color: var(--accent-2); text-decoration: none; }
    a:hover { text-decoration: underline; }
    input[type=checkbox] { width: auto; margin-right: 8px; }
  </style>
</head>
<body>
  <div class="topbar">
    <div>
      <h1 style="margin:0;font-size:20px;">Vactior Studio — Autonomous Documentary Production Suite</h1>
      <small style="color:var(--muted);">Local-first creative production, editing, research and publishing</small>
    </div>
    <span id="hw-summary" class="badge">Detecting hardware...</span>
  </div>
  <div class="grid">
    <div>
      <div class="card">
        <h3>New Creative Project</h3>
        <label>Project Name</label>
        <input id="p-name" placeholder="e.g. Brand film, history documentary or travel video" />
        <label>Chapter / Topic Title</label>
        <input id="p-topic" placeholder="e.g. Product launch, World War history or space science" />
        <label>Project Type &amp; Format Preset</label>
        <select id="p-type">
          <option value="documentary">Cinematic documentary</option>
          <option value="historical_reconstruction">Historical reconstruction</option>
          <option value="science_explainer">Science &amp; technology explainer</option>
          <option value="news_current_affairs">News and current affairs</option>
          <option value="business_ad">Business / product advertisement</option>
          <option value="marketing">Marketing and social campaign</option>
          <option value="short_vertical">Short-form vertical video</option>
          <option value="interview_podcast">Interview / podcast</option>
          <option value="music_video">Music video</option>
          <option value="travel_film">Travel film</option>
          <option value="training_tutorial">Training / tutorial</option>
          <option value="upsc_exam_prep">Exam preparation (optional profile)</option>
          <option value="custom">Custom creative project</option>
        </select>
        <label>Aspect Ratio &amp; Resolution</label>
        <select id="p-aspect">
          <option value="16:9">16:9 Landscape (1920x1080)</option>
          <option value="9:16">9:16 Vertical (1080x1920)</option>
          <option value="1:1">1:1 Square (1080x1080)</option>
          <option value="custom">Custom aspect ratio</option>
        </select>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <div><label>Custom width</label><input id="p-width" type="number" min="320" max="3840" step="2" value="1920" /></div>
          <div><label>Custom height</label><input id="p-height" type="number" min="240" max="3840" step="2" value="1080" /></div>
        </div>
        <label>Frame rate</label>
        <select id="p-fps"><option value="24">24 FPS</option><option value="25">25 FPS</option><option value="30" selected>30 FPS</option><option value="50">50 FPS</option><option value="60">60 FPS</option></select>
        <label>Target platform</label>
        <select id="p-platform">
          <option value="youtube">YouTube</option><option value="youtube_shorts">YouTube Shorts</option>
          <option value="instagram_reels">Instagram Reels</option><option value="tiktok">TikTok</option>
          <option value="facebook">Facebook</option><option value="other">Other / custom</option>
        </select>
        <label>Visual treatment</label>
        <select id="p-style">
          <option value="cinematic_documentary">Cinematic</option><option value="documentary">Documentary</option>
          <option value="commercial">Commercial / product</option><option value="minimal_explainer">Minimal explainer</option>
          <option value="vintage">Vintage</option><option value="corporate_clean">Corporate clean</option>
        </select>
        <label>Narration / audio format</label>
        <select id="p-narration">
          <option value="own_voice">Creator voice</option><option value="ai_tts">AI voice (optional)</option>
          <option value="voiceover_plus_music">Voice-over + music</option><option value="silent_captions">No narration / captions</option>
        </select>
        <label>Audience</label><input id="p-audience" value="general" maxlength="64" />
        <label>Primary language code</label><input id="p-language" value="en" maxlength="32" />
        <label>Content profile</label>
        <select id="p-category">
          <option value="general" selected>General creative content</option>
          <option value="general_knowledge">Knowledge / explainer</option>
          <option value="current_affairs">News / current affairs</option>
          <option value="deep_dive">Research deep dive</option>
          <option value="upsc">Exam preparation (optional profile)</option>
        </select>
        <label>Optional exam / series label</label>
        <input id="p-cycle" placeholder="Optional — leave blank for general projects" />
        <label>Research Cutoff Date</label>
        <input id="p-cutoff" type="date" />
        <button onclick="createProject()">Create Project</button>
      </div>
      <div class="card">
        <h3>Projects</h3>
        <input id="project-search" placeholder="Search projects..." oninput="filterProjects()" style="margin-bottom:10px;" />
        <div id="projects-list">Loading...</div>
      </div>
    </div>
    <div>
      <div class="card" id="workspace-card" style="display:none;">
        <h2 id="w-title">Project</h2>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;">
          <span id="w-status" class="badge"></span>
          <span id="w-progress-label" class="badge">0% Complete</span>
          <button class="secondary" onclick="backupCurrent()">Create Backup ZIP</button>
          <button onclick="approveCurrent()">Record Final Human Approval</button>
        </div>
        <div class="progress-track"><div id="w-progress-bar" class="progress-fill"></div></div>
        <video id="w-video-player" controls style="width:100%;max-height:420px;border-radius:10px;margin-bottom:14px;display:none;background:#000;"></video>
        <div class="card" id="editor-workspace">
          <h3>Manual video editing</h3>
          <p id="editor-status">Checking external editor availability...</p>
          <button class="secondary" onclick="downloadFreeCutBundle()">Download editable FreeCut project (.freecut.zip)</button>
          <a href="https://freecut.net" target="_blank" rel="noopener noreferrer">Open FreeCut editor</a>
          <label>Import edited MP4 (maximum 2 GB)</label>
          <input type="file" id="edited-video-file" accept=".mp4,video/mp4" />
          <button onclick="importEditedVideo()">Import edited MP4 for QA</button>
          <pre id="editor-output">Editing export and import receipts appear here.</pre>
        </div>
        <div class="card" style="background:#0f172a;">
          <h3>Run Automated Production Pipeline</h3>
          <label>Upload Notes (PDF, DOCX, PPTX, XLSX, TXT, MD)</label>
          <input type="file" id="notes-file" />
          <label>Or Paste Chapter Notes</label>
          <textarea id="typed-notes" rows="4" placeholder="Optional chapter notes..."></textarea>
          <label>Upload Your Own Voice Recording (WAV/MP3 — optional; if omitted, pauses at WAITING_FOR_VOICE)</label>
          <input type="file" id="voice-file" accept=".wav,.mp3,.m4a" />
          <label>Optional source video / audio / image assets</label>
          <input type="file" id="source-media-files" multiple accept="video/*,audio/*,image/*" />
          <small style="color:var(--muted);">Uploaded assets are saved to this project and added to the editor bundle. Usage rights stay unverified until reviewed.</small>
          <button class="secondary" onclick="uploadSourceMedia()">Save Source Media to Project</button>
          <button onclick="runPipeline()">Run Production Pipeline</button>
        </div>
        <div class="card" style="background:#0f172a;">
          <h3>Research & Evidence Ledger</h3>
          <p>Register sources first. A URL being present does not prove the claim; review the source text and excerpt yourself.</p>
          <h4>Multilingual Script, Subtitles & Dub</h4>
          <label>Target language</label>
          <select id="dub-language">
            <option value="en">English</option><option value="hi">Hindi</option>
            <option value="bn">Bengali</option><option value="ta">Tamil</option>
            <option value="te">Telugu</option><option value="mr">Marathi</option>
            <option value="gu">Gujarati</option><option value="kn">Kannada</option>
            <option value="ml">Malayalam</option><option value="pa">Punjabi</option>
            <option value="or">Odia</option>
          </select>
          <button class="secondary" onclick="createLanguageOutput()">Translate Script / Subtitles / Dub</button>
          <pre id="i18n-output">Translation provider and target-language voice availability are checked when requested.</pre>
          <h4>Discover Research Sources</h4>
          <label>Search query</label><input id="discovery-query" placeholder="Topic, policy, committee, case or report" />
          <button class="secondary" onclick="discoverResearch()">Find Source Candidates</button>
          <p>Search results are unverified candidates. Current Affairs excludes sources without a publication date or after the project cutoff.</p>
          <h4>Register External Source</h4>
          <label>Source title</label><input id="source-title" placeholder="Report / Act / Paper title" />
          <label>Publisher</label><input id="source-publisher" placeholder="Ministry / Institution / Journal" />
          <label>Source tier</label>
          <select id="source-tier">
            <option value="PRIMARY_OFFICIAL">Primary official</option>
            <option value="ACADEMIC_PEER_REVIEWED">Academic peer reviewed</option>
            <option value="REPUTABLE_NEWS">Reputable news</option>
            <option value="OTHER">Other</option>
          </select>
          <label>HTTP(S) source URL</label><input id="source-url" type="url" placeholder="https://..." />
          <label>Publication date (optional)</label><input id="source-date" placeholder="YYYY-MM-DD" />
          <button class="secondary" onclick="registerSource()">Register Source</button>
          <h4>Register Factual Claim</h4>
          <label>Claim statement (one factual statement)</label><textarea id="claim-statement" rows="2"></textarea>
          <label>Chapter section</label><input id="claim-section" placeholder="Definition / Mechanism / Data" />
          <label>Source ID (optional at first)</label><input id="claim-source-id" placeholder="src_..." />
          <label>Source page / section (optional until reviewed)</label><input id="claim-page" placeholder="Page 12 / Section 3.2" />
          <button class="secondary" onclick="registerClaim()">Register Claim for Review</button>
          <h4>Human Verification Attestation</h4>
          <label>Claim ID</label><input id="verify-claim-id" placeholder="clm_..." />
          <label>Source ID</label><input id="verify-source-id" placeholder="src_..." />
          <label>Exact page / section</label><input id="verify-page" placeholder="Page 12 / Section 3.2" />
          <label>Evidence excerpt (minimum 10 characters)</label><textarea id="verify-excerpt" rows="3"></textarea>
          <label>Reviewer</label><input id="verify-reviewer" placeholder="Name of reviewer" />
          <button onclick="verifyClaim()">Mark Claim VERIFIED after source review</button>
          <pre id="research-output">No research records loaded.</pre>
        </div>
        <div class="card" style="background:#0f172a;">
          <h3>YouTube Publishing</h3>
          <p id="youtube-oauth-status">OAuth connection status not checked.</p>
          <button class="secondary" onclick="refreshYouTubeStatus()">Check YouTube Connection</button>
          <label>Privacy status</label>
          <select id="youtube-privacy">
            <option value="private">Private (default)</option>
            <option value="unlisted">Unlisted</option>
            <option value="public">Public</option>
          </select>
          <label><input type="checkbox" id="youtube-confirm" /> I reviewed the approved final video and explicitly authorise this upload for this run.</label>
          <button onclick="publishVideo()">Upload Approved Video</button>
          <pre id="youtube-output">Upload requires an OAuth token created from your own Google Desktop App credentials.</pre>
        </div>
        <h3>QA Gates & Release Readiness</h3>
        <div id="qa-badges" style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;"></div>
        <div class="card" style="background:#0f172a;">
          <h3>Manual Quality Review</h3>
          <p id="manual-review-status">No current review is recorded.</p>
          <label><input type="checkbox" id="review-scope" /> I checked the complete topic/syllabus scope and confirmed included, missing and out-of-scope areas.</label>
          <p>Final release remains blocked until these checks are actually reviewed. Tick only after inspecting the generated files/video.</p>
          <label>Reviewer</label>
          <input id="reviewer-name" value="" placeholder="Your name" />
          <label><input type="checkbox" id="review-teaching" /> I reviewed the teaching script for clarity, completeness and unsupported statements.</label>
          <label><input type="checkbox" id="review-visuals" /> I checked scene-by-scene visual relevance, labels, maps, charts and asset attribution.</label>
          <label><input type="checkbox" id="review-subtitles" /> I checked subtitle wording and timing against the narration.</label>
          <label><input type="checkbox" id="review-playback" /> I played the final video and checked beginning, middle, end, audio, transitions and subtitles.</label>
          <label>Review notes (optional)</label>
          <textarea id="review-notes" rows="2" placeholder="List any issues or corrections..."></textarea>
          <button class="secondary" onclick="saveManualReview()">Save Manual Review</button>
        </div>
        <h3>Production Stage Status</h3>
        <div id="pipeline-stages"><p>No production run recorded.</p></div>
        <div class="card" style="background:#0f172a;">
          <h3>Controlled Stage Retry</h3>
          <p>Use only after inspecting partial files. A failed stage and its downstream stages will be reset; completed upstream stages stay intact.</p>
          <label>Reviewer</label><input id="retry-reviewer" placeholder="Reviewer name" />
          <label>Retry reason</label><textarea id="retry-reason" rows="2" placeholder="Describe the failure and fix..."></textarea>
          <label><input type="checkbox" id="retry-inspected" /> I inspected partial output files and understand they may be overwritten.</label>
          <button class="secondary" onclick="prepareRetry()">Prepare Failed-Stage Retry</button>
          <p>After preparation, click Run Production again. Saved notes and voice recordings are reused when no new files are supplied.</p>
        </div>
        <div class="card" style="background:#0f172a;" id="knowledge-pack-card">
          <h3>Verified Knowledge Packs &amp; Study Pack</h3>
          <label>Select Verified Knowledge Pack</label>
          <select id="kp-select"><option value="">Loading packs...</option></select>
          <button class="secondary" onclick="loadSelectedKnowledgePack()">Load Verified Knowledge Pack</button>
          <h4>Generated Study Pack &amp; Interactive Revision</h4>
          <div id="study-pack-links"><p>Run pipeline to generate study pack.</p></div>
        </div>
        <div class="card" style="background:#0f172a;" id="operations-card">
          <h3>Production Control Centre & Operations</h3>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
            <button class="secondary" onclick="runAutoRecovery()">Auto-Recover / Quarantine</button>
            <button class="secondary" onclick="cleanTempFiles()">Clean Temp Files</button>
            <button class="secondary" onclick="verifyDatabaseIntegrity()">Verify DB Integrity</button>
            <button class="secondary" onclick="refreshOperations()">Refresh Operations Status</button>
          </div>
          <div id="operations-summary"><p>Select or run a project to view operational observability metrics.</p></div>
        </div>
        <h3>Rendered Shorts</h3>
        <div id="rendered-shorts"><p>No Shorts rendered yet.</p></div>
        <h3>Pipeline Output & Diagnostics</h3>
        <pre id="w-output">Select or run a project to inspect deliverables.</pre>
      </div>
    </div>
  </div>
<script>
let currentProjectId = null;
const cutoffInput = document.getElementById('p-cutoff');
const localNow = new Date();
const localCutoff = new Date(localNow.getTime() - localNow.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
cutoffInput.value = localCutoff;

async function loadHardware() {
  const res = await fetch('/api/hardware');
  const hw = await res.json();
  document.getElementById('hw-summary').textContent =
    `${hw.cpu_model} | ${hw.total_ram_gb} GB RAM | Free: ${hw.free_disk_gb} GB | FFmpeg: ${hw.ffmpeg_path ? 'OK' : 'MISSING'}`;
}

async function uploadSourceMedia() {
  if (!currentProjectId) return;
  const files = document.getElementById('source-media-files').files;
  if (!files || !files.length) { alert('Select at least one source media file.'); return; }
  const form = new FormData();
  for (const file of files) form.append('media_files', file);
  const output = document.getElementById('w-output');
  output.textContent = 'Saving media to the project library...';
  const response = await fetch(`/api/projects/${currentProjectId}/media`, {method:'POST', body:form});
  const data = await response.json();
  output.textContent = JSON.stringify(data, null, 2);
  if (!response.ok) { alert('Media upload failed: ' + (data.detail || 'Unknown error')); return; }
  document.getElementById('source-media-files').value = '';
  alert(`Saved ${data.saved_count} media file(s). Rights remain unverified until reviewed.`);
}

async function loadEditorStatus() {
  const el = document.getElementById('editor-status');
  if (!el) return;
  try {
    const res = await fetch('/api/editor/status');
    const data = await res.json();
    const status = data.status || {};
    el.textContent = status.source_present
      ? 'FreeCut source, dependencies and runtime can be checked locally.'
      : 'FreeCut is an external editor. This installation does not contain the full FreeCut source; download the project bundle and open FreeCut separately.';
  } catch (error) {
    el.textContent = 'Editor status unavailable. Vactior rendering remains available.';
  }
}

function downloadFreeCutBundle() {
  if (!currentProjectId) return;
  window.location.href = `/api/projects/${currentProjectId}/editor/bundle`;
}

async function importEditedVideo() {
  if (!currentProjectId) return;
  const file = document.getElementById('edited-video-file').files[0];
  if (!file) { alert('Select an edited MP4 first.'); return; }
  if (!file.name.toLowerCase().endsWith('.mp4') || file.size > 2 * 1024 * 1024 * 1024) {
    alert('Select an MP4 file no larger than 2 GB.'); return;
  }
  const form = new FormData();
  form.append('edited_video', file);
  const out = document.getElementById('editor-output');
  out.textContent = 'Uploading and validating edited MP4...';
  const res = await fetch(`/api/projects/${currentProjectId}/editor/import`, {method:'POST', body:form});
  const data = await res.json();
  out.textContent = JSON.stringify(data, null, 2);
  if (!res.ok) { alert('Edited video was not imported: ' + (data.detail || 'Validation failed')); return; }
  await loadProjects();
  await openProject(currentProjectId);
}

async function loadProjects() {
  const res = await fetch('/api/projects');
  const list = await res.json();
  const el = document.getElementById('projects-list');
  if (!list.length) { el.innerHTML = '<p>No projects yet.</p>'; return; }
  el.replaceChildren();
  for (const p of list) {
    const item = document.createElement('div');
    item.className = 'proj-item';
    item.addEventListener('click', () => openProject(p.id));
    const name = document.createElement('strong');
    name.textContent = p.name;
    const details = document.createElement('small');
    details.textContent = `${p.project_type || 'documentary'} · ${p.aspect_ratio || '16:9'} · ${p.resolution || '1920x1080'} · ${p.target_platform || 'youtube'} — ${p.status}`;
    item.append(name, document.createElement('br'), details);
    el.appendChild(item);
  }
}

async function createProject() {
  const aspect = document.getElementById('p-aspect').value;
  const resMap = {
    '16:9': [1920,1080], '9:16': [1080,1920], '1:1': [1080,1080]
  };
  const dimensions = resMap[aspect] || [
    Number.parseInt(document.getElementById('p-width').value, 10),
    Number.parseInt(document.getElementById('p-height').value, 10)
  ];
  const width = dimensions[0], height = dimensions[1];
  if (!Number.isInteger(width) || !Number.isInteger(height)) {
    alert('Enter valid output dimensions.'); return;
  }
  const payload = {
    name: document.getElementById('p-name').value,
    chapter_title: document.getElementById('p-topic').value,
    project_type: document.getElementById('p-type').value,
    aspect_ratio: aspect,
    resolution: width + 'x' + height,
    frame_rate: Number.parseInt(document.getElementById('p-fps').value, 10),
    video_format: 'mp4',
    target_platform: document.getElementById('p-platform').value,
    visual_style: document.getElementById('p-style').value,
    narration_type: document.getElementById('p-narration').value,
    audience: document.getElementById('p-audience').value,
    language: document.getElementById('p-language').value,
    editing_preset: 'balanced_cpu',
    export_profile: document.getElementById('p-platform').value + '_' + width + 'x' + height,
    content_category: document.getElementById('p-category').value,
    exam_cycle: document.getElementById('p-cycle').value,
    cutoff_date: document.getElementById('p-cutoff').value || new Date().toISOString().slice(0, 10)
  };
  const res = await fetch('/api/projects', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  if (!res.ok) { alert('Error creating project'); return; }
  const proj = await res.json();
  await loadProjects();
  await openProject(proj.id);
}

async function openProject(id) {
  currentProjectId = id;
  const res = await fetch(`/api/projects/${id}`);
  const data = await res.json();
  document.getElementById('workspace-card').style.display = 'block';
  document.getElementById('w-title').textContent = `${data.project.name} (${data.project.id})`;
  const st = document.getElementById('w-status');
  st.textContent = data.project.status;
  st.className = `badge ${data.project.status}`;
  const tenGateRows = Object.entries((data.ten_gates || {}).gates || {})
    .map(([gate_name, status]) => ({gate_name, status}));
  const visibleGates = tenGateRows.length ? tenGateRows : (data.qa_gates || []);
  document.getElementById('qa-badges').innerHTML = visibleGates.map(g =>
    `<span class="badge ${g.status}">${g.gate_name}: ${g.status}</span>`
  ).join('');
  const review = data.manual_review || {};
  const checks = review.checks || {};
  const reviewCurrent = review.review_is_current === true;
  document.getElementById('reviewer-name').value = review.reviewer || '';
  document.getElementById('review-notes').value = review.notes || '';
  document.getElementById('review-scope').checked = reviewCurrent && checks.content_scope_coverage === true;
  document.getElementById('manual-review-status').textContent = reviewCurrent
    ? `Current review by ${review.reviewer}`
    : (review.reviewer ? 'Saved review is stale; re-check the current outputs.' : 'No current review is recorded.');
  document.getElementById('review-teaching').checked = reviewCurrent && checks.teaching_clarity === true;
  document.getElementById('review-visuals').checked = reviewCurrent && checks.visual_relevance === true;
  document.getElementById('review-subtitles').checked = reviewCurrent && checks.voice_subtitle_alignment === true;
  document.getElementById('review-playback').checked = reviewCurrent && checks.final_playback_inspection === true;
  const stageRows = data.pipeline_tasks || [];
  const stageContainer = document.getElementById('pipeline-stages');
  stageContainer.replaceChildren();
  if (!stageRows.length) {
    const empty = document.createElement('p');
    empty.textContent = 'No production stages have been run yet.';
    stageContainer.appendChild(empty);
  } else {
    for (const stage of stageRows) {
      const item = document.createElement('div');
      item.className = 'proj-item';
      const heading = document.createElement('strong');
      heading.textContent = stage.stage_name;
      const status = document.createElement('span');
      const allowedStatuses = ['PENDING', 'RUNNING', 'RETRY_WAIT', 'COMPLETED', 'FAILED', 'BLOCKED', 'SKIPPED', 'REVIEW_REQUIRED'];
      status.textContent = allowedStatuses.includes(stage.status) ? stage.status : 'UNKNOWN';
      status.className = 'badge ' + (allowedStatuses.includes(stage.status) ? stage.status : 'UNKNOWN');
      const meta = document.createElement('small');
      meta.textContent = `Attempts: ${Number(stage.attempts) || 0} · Updated: ${stage.updated_at || 'not started'}`;
      item.append(heading, status, document.createElement('br'), meta);
      if (stage.error) {
        const error = document.createElement('p');
        error.textContent = stage.error;
        item.appendChild(error);
      }
      stageContainer.appendChild(item);
    }
  }
  const shorts = (data.shorts_manifest || {}).shorts || [];
  const shortsContainer = document.getElementById('rendered-shorts');
  shortsContainer.replaceChildren();
  if (!shorts.length) {
    const emptyShorts = document.createElement('p');
    emptyShorts.textContent = 'No Shorts rendered yet.';
    shortsContainer.appendChild(emptyShorts);
  } else {
    for (const shortItem of shorts) {
      const card = document.createElement('div');
      card.className = 'proj-item';
      const title = document.createElement('strong');
      title.textContent = shortItem.title || shortItem.short_id;
      const videoLink = document.createElement('a');
      videoLink.href = `/api/projects/${currentProjectId}/shorts/${encodeURIComponent(shortItem.short_id)}/video`;
      videoLink.textContent = 'Open MP4';
      const srtLink = document.createElement('a');
      srtLink.href = `/api/projects/${currentProjectId}/shorts/${encodeURIComponent(shortItem.short_id)}/subtitles`;
      srtLink.textContent = 'Download SRT';
      card.append(title, document.createElement('br'), videoLink, document.createTextNode(' · '), srtLink);
      shortsContainer.appendChild(card);
    }
  }
  document.getElementById('w-output').textContent = JSON.stringify(data, null, 2);
  await loadResearch();
  await refreshOperations();
  await refreshStudyPack();
}

async function refreshYouTubeStatus() {
  const res = await fetch('/api/youtube/status');
  const data = await res.json();
  document.getElementById('youtube-oauth-status').textContent = data.connected
    ? 'YouTube OAuth token file is present. Upload permissions will be checked by Google when used.'
    : 'YouTube is not connected. Run the local OAuth setup command after adding your Google client_secrets.json.';
  document.getElementById('youtube-output').textContent = JSON.stringify(data, null, 2);
}

async function publishVideo() {
  if (!currentProjectId) return;
  if (!document.getElementById('youtube-confirm').checked) {
    alert('Tick the per-run upload confirmation after reviewing the final video.');
    return;
  }
  const approver = document.getElementById('reviewer-name').value.trim();
  const payload = {
    privacy_status: document.getElementById('youtube-privacy').value,
    approver,
    confirm_publish: true
  };
  if (payload.privacy_status === 'public' && !window.confirm('This will publish the video publicly. Continue?')) return;
  const res = await fetch(`/api/projects/${currentProjectId}/publish`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await res.json();
  document.getElementById('youtube-output').textContent = JSON.stringify(data, null, 2);
  if (!res.ok) alert('Upload not completed: ' + (data.detail || 'Review release gates.'));
}

async function createLanguageOutput() {
  if (!currentProjectId) return;
  const target_language = document.getElementById('dub-language').value;
  const output = document.getElementById('i18n-output');
  output.textContent = 'Checking translation provider and target-language voice models...';
  const res = await fetch(`/api/projects/${currentProjectId}/dub`, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({target_language})
  });
  const data = await res.json();
  output.textContent = JSON.stringify(data, null, 2);
  if (!res.ok) alert('Language output not completed: ' + (data.detail || 'Provider unavailable.'));
}

async function loadResearch() {
  if (!currentProjectId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/research`);
  const data = await res.json();
  if (!res.ok) {
    document.getElementById('research-output').textContent = JSON.stringify(data, null, 2);
    return;
  }
  const lines = [
    `Category: ${data.content_category}`,
    'SOURCES:',
    ...data.sources.map(s => `- ${s.id} | ${s.source_tier} | ${s.title} | ${s.url || 'no URL'}`),
    'CLAIMS:',
    ...data.claims.map(cl => `- ${cl.id} | ${cl.status} | ${cl.statement} | source=${cl.source_id || 'none'}`)
  ];
  document.getElementById('research-output').textContent = lines.join(String.fromCharCode(10));
}

async function discoverResearch() {
  if (!currentProjectId) return;
  const query = document.getElementById('discovery-query').value;
  const output = document.getElementById('research-output');
  output.textContent = 'Querying configured discovery providers...';
  const res = await fetch(`/api/projects/${currentProjectId}/research/discover`, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({query, limit: 8})
  });
  const data = await res.json();
  output.textContent = JSON.stringify(data, null, 2);
  if (!res.ok) alert('Research discovery failed: ' + (data.detail || 'Provider error'));
  else await loadResearch();
}

async function registerSource() {
  if (!currentProjectId) return;
  const payload = {
    title: document.getElementById('source-title').value,
    publisher: document.getElementById('source-publisher').value,
    source_tier: document.getElementById('source-tier').value,
    url: document.getElementById('source-url').value,
    pub_date: document.getElementById('source-date').value || null,
    notes: ''
  };
  const res = await fetch(`/api/projects/${currentProjectId}/sources`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) { alert('Source not registered: ' + (data.detail || 'Invalid source')); return; }
  document.getElementById('claim-source-id').value = data.source_id;
  document.getElementById('verify-source-id').value = data.source_id;
  await loadResearch();
}

async function registerClaim() {
  if (!currentProjectId) return;
  const payload = {
    statement: document.getElementById('claim-statement').value,
    chapter_section: document.getElementById('claim-section').value,
    source_id: document.getElementById('claim-source-id').value || null,
    page_or_section: document.getElementById('claim-page').value || null
  };
  const res = await fetch(`/api/projects/${currentProjectId}/claims`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) { alert('Claim not registered: ' + (data.detail || 'Invalid claim')); return; }
  document.getElementById('verify-claim-id').value = data.claim_id;
  document.getElementById('verify-source-id').value = payload.source_id || '';
  await loadResearch();
}

async function verifyClaim() {
  if (!currentProjectId) return;
  const claimId = document.getElementById('verify-claim-id').value.trim();
  const payload = {
    source_id: document.getElementById('verify-source-id').value.trim(),
    page_or_section: document.getElementById('verify-page').value,
    evidence_excerpt: document.getElementById('verify-excerpt').value,
    reviewer: document.getElementById('verify-reviewer').value,
    ref_period: null
  };
  const res = await fetch(`/api/projects/${currentProjectId}/claims/${claimId}/verify`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) { alert('Claim verification not recorded: ' + (data.detail || 'Review failed')); return; }
  alert('Human verification attestation saved. The system did not independently compare semantic support.');
  await loadResearch();
}

async function prepareRetry() {
  if (!currentProjectId) return;
  const payload = {
    reviewer: document.getElementById('retry-reviewer').value,
    reason: document.getElementById('retry-reason').value,
    partial_outputs_inspected: document.getElementById('retry-inspected').checked
  };
  const res = await fetch(`/api/projects/${currentProjectId}/retry`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) {
    alert('Retry not prepared: ' + (data.detail || 'Review the stage status.'));
    return;
  }
  alert(`Retry prepared from ${data.start_stage}. Click Run Production to execute the reset stages.`);
  await openProject(currentProjectId);
  document.getElementById('w-output').textContent = JSON.stringify(data, null, 2);
}

async function runPipeline() {
  if (!currentProjectId) return;
  const fd = new FormData();
  fd.append('typed_notes', document.getElementById('typed-notes').value);
  const nf = document.getElementById('notes-file').files[0];
  if (nf) fd.append('notes_file', nf);
  const vf = document.getElementById('voice-file').files[0];
  if (vf) fd.append('voice_file', vf);
  document.getElementById('w-output').textContent = 'Running pipeline... please wait.';
  const res = await fetch(`/api/projects/${currentProjectId}/run`, { method: 'POST', body: fd });
  const result = await res.json();
  await loadProjects();
  await openProject(currentProjectId);
  document.getElementById('w-output').textContent = JSON.stringify(result, null, 2);
}

async function saveManualReview() {
  if (!currentProjectId) return;
  const payload = {
    reviewer: document.getElementById('reviewer-name').value,
    content_scope_coverage: document.getElementById('review-scope').checked,
    teaching_clarity: document.getElementById('review-teaching').checked,
    visual_relevance: document.getElementById('review-visuals').checked,
    voice_subtitle_alignment: document.getElementById('review-subtitles').checked,
    final_playback_inspection: document.getElementById('review-playback').checked,
    notes: document.getElementById('review-notes').value
  };
  const res = await fetch(`/api/projects/${currentProjectId}/review`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok) { alert('Review not saved: ' + (data.detail || 'Unknown error')); return; }
  await openProject(currentProjectId);
  document.getElementById('w-output').textContent = JSON.stringify(data, null, 2);
}

async function backupCurrent() {
  if (!currentProjectId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/backup`, { method: 'POST' });
  const data = await res.json();
  alert('Backup created: ' + data.backup_path);
}

async function approveCurrent() {
  if (!currentProjectId) return;
  const approver = encodeURIComponent(document.getElementById('reviewer-name').value || 'User');
  const res = await fetch(`/api/projects/${currentProjectId}/approve?approver=${approver}`, { method: 'POST' });
  const data = await res.json();
  if (!res.ok) { alert('Cannot approve: ' + data.detail); return; }
  await openProject(currentProjectId);
}

function filterProjects() {
  const q = (document.getElementById('project-search').value || '').toLowerCase();
  const items = document.querySelectorAll('#projects-list .proj-item');
  for (const el of items) {
    el.style.display = el.textContent.toLowerCase().includes(q) ? 'block' : 'none';
  }
}

async function refreshOperations() {
  if (!currentProjectId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/operations`);
  const data = await res.json();
  const el = document.getElementById('operations-summary');
  if (!res.ok) {
    el.innerHTML = `<p style="color:#ef4444;">Operations error: ${data.detail || 'Unavailable'}</p>`;
    return;
  }
  const pct = Number(data.overall_progress_pct || 0);
  document.getElementById('w-progress-bar').style.width = `${pct}%`;
  document.getElementById('w-progress-label').textContent = `${pct}% Complete`;
  const vp = document.getElementById('w-video-player');
  if (data.final_video) {
    vp.src = `/api/projects/${currentProjectId}/video?t=${Date.now()}`;
    vp.style.display = 'block';
  } else {
    vp.removeAttribute('src');
    vp.style.display = 'none';
  }
  const stagesHtml = (data.stages || []).map(s => {
    const dur = s.duration_sec ? `${s.duration_sec}s` : '-';
    const err = s.error_category ? ` · [${s.error_category}]` : '';
    return `<div class="proj-item"><strong>${s.stage}</strong> <span class="badge ${s.status}">${s.status}</span> <small>Attempts: ${s.attempts} · Dur: ${dur}${err}</small></div>`;
  }).join('');
  const resHtml = data.system_resources ? `CPU: ${data.system_resources.system_cpu_percent}% · RAM: ${data.system_resources.process_memory_rss_mb} MB (Process) · Free Disk: ${data.system_resources.free_disk_gb} GB` : '';
  const elig = data.recovery_eligibility || {};
  const eligHtml = elig.action ? `Action: <strong>${elig.action}</strong> · Suggestion: ${elig.recovery_suggestion || elig.recommended_action || 'None'}` : '';
  el.innerHTML = `
    <div style="margin-bottom:8px;"><small>${resHtml}</small></div>
    <div style="margin-bottom:8px;">${eligHtml}</div>
    <div style="margin-bottom:8px;"><strong>Stage Progress:</strong>${stagesHtml}</div>
  `;
}

async function runAutoRecovery() {
  if (!currentProjectId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/recover`, { method: 'POST' });
  const data = await res.json();
  alert(`Auto-recovery completed: ${data.interrupted_tasks_quarantined.length} interrupted tasks quarantined, ${data.temporary_artifacts_cleaned.count} temp files cleaned.`);
  await openProject(currentProjectId);
}

async function cleanTempFiles() {
  if (!currentProjectId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/cleanup-temp`, { method: 'POST' });
  const data = await res.json();
  alert(`Cleaned ${data.count} temp files (${(data.bytes_freed / 1024).toFixed(1)} KB freed).`);
  await refreshOperations();
}

async function verifyDatabaseIntegrity() {
  if (!currentProjectId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/verify-db`, { method: 'POST' });
  const data = await res.json();
  alert(`DB Integrity: ${data.integrity_check} | Foreign Keys: ${data.foreign_key_violations ? data.foreign_key_violations.length : 0} violations.`);
  await refreshOperations();
}

async function loadKnowledgePacks() {
  const res = await fetch('/api/knowledge-packs');
  const packs = await res.json();
  const sel = document.getElementById('kp-select');
  sel.replaceChildren();
  for (const p of packs) {
    const opt = document.createElement('option');
    opt.value = p.pack_id;
    opt.textContent = `${p.chapter_title} (${p.claims_count} verified claims)`;
    sel.appendChild(opt);
  }
}

async function loadSelectedKnowledgePack() {
  if (!currentProjectId) return;
  const packId = document.getElementById('kp-select').value;
  if (!packId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/load-knowledge-pack?pack_id=${encodeURIComponent(packId)}`, { method: 'POST' });
  const data = await res.json();
  if (!res.ok) { alert('Failed to load pack: ' + (data.detail || 'Error')); return; }
  alert(`Loaded ${data.claims_added} verified claims from ${data.sources_added} sources.`);
  await loadResearch();
}

async function refreshStudyPack() {
  if (!currentProjectId) return;
  const res = await fetch(`/api/projects/${currentProjectId}/study-pack`);
  const data = await res.json();
  const container = document.getElementById('study-pack-links');
  const files = Object.keys(data.files || {});
  if (!files.length) { container.innerHTML = '<p>No study pack files yet.</p>'; return; }
  container.innerHTML = files.map(f =>
    `<div class="proj-item"><a href="/api/projects/${currentProjectId}/study-pack/${encodeURIComponent(f)}" target="_blank">${f}</a></div>`
  ).join('');
}

loadHardware();
loadProjects();
loadKnowledgePacks();
loadEditorStatus();
</script>
</body>
</html>"""


def create_app(db_path: Path | None = None, projects_root: Path | None = None) -> FastAPI:
    """Build and configure the FastAPI application."""
    resolved_db = db_path or DEFAULT_DB_PATH
    resolved_projects = projects_root or DEFAULT_PROJECTS_DIR
    conn = init_db(resolved_db)
    mgr = ProjectManager(conn, resolved_projects)

    app = FastAPI(title="Vactior Studio", version="0.2.0")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return DASHBOARD_HTML

    @app.get("/api/hardware")
    def hardware_info() -> dict:
        return detect_hardware(resolved_projects).to_dict()

    @app.get("/api/project-presets")
    def list_project_presets() -> dict:
        from dataclasses import asdict
        from aevora_studio.universal.project_presets import (
            ASPECT_RATIO_PRESETS,
            READY_MADE_PRESETS,
            UNIVERSAL_PROJECT_TYPES,
        )
        return {
            "project_types": list(UNIVERSAL_PROJECT_TYPES),
            "aspect_ratios": ASPECT_RATIO_PRESETS,
            "presets": {k: asdict(v) for k, v in READY_MADE_PRESETS.items()},
        }

    @app.get("/api/system/preflight")
    def system_preflight() -> dict:
        from aevora_studio.core.paths import PROJECT_ROOT
        hw = detect_hardware(resolved_projects).to_dict()
        piper_models = PiperTTSEngine.inventory_piper_models()
        db_ok = RecoveryCoordinator(conn, resolved_projects).check_database_integrity()
        packs_dir = PROJECT_ROOT / "data" / "knowledge_packs"
        packs_count = len(list(packs_dir.glob("*.json"))) if packs_dir.is_dir() else 0
        return {
            "status": "READY" if hw.get("ffmpeg_path") and db_ok.get("database_ok") else "DEGRADED",
            "hardware": hw,
            "piper_models": piper_models,
            "database_integrity": db_ok,
            "knowledge_packs_count": packs_count,
        }

    @app.get("/api/projects")
    def list_projects() -> list[dict]:
        return [p.model_dump() for p in mgr.list_projects()]

    @app.post("/api/projects")
    def create_project(payload: ProjectCreate) -> dict:
        return mgr.create_project(payload).model_dump()

    @app.get("/api/projects/{project_id}")
    def get_project_detail(project_id: str) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        gates = [
            dict(r)
            for r in conn.execute("SELECT * FROM qa_gates WHERE project_id = ?", (project_id,)).fetchall()
        ]
        claims_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM claims WHERE project_id = ?", (project_id,)
        ).fetchone()["cnt"]
        review_path = Path(proj.root_dir) / "qa" / "manual_review.json"
        manual_review = {}
        if review_path.is_file():
            try:
                manual_review = json.loads(review_path.read_text(encoding="utf-8"))
                storyboard_path = Path(proj.root_dir) / "storyboard" / "storyboard.json"
                scenes: list[SceneSpec] = []
                if storyboard_path.is_file():
                    raw_scenes = json.loads(storyboard_path.read_text(encoding="utf-8"))
                    scenes = [SceneSpec.model_validate(item) for item in raw_scenes]
                final_video = Path(proj.root_dir) / "render" / "final" / "final_video.mp4"
                auditor = TenGateAuditor(conn, Path(proj.root_dir))
                current_fingerprint = auditor.review_fingerprint(
                    project_id, scenes, final_video if final_video.is_file() else None
                )
                manual_review["review_is_current"] = (
                    manual_review.get("artifact_fingerprint") == current_fingerprint
                )
            except (OSError, ValueError, json.JSONDecodeError):
                manual_review = {
                    "review_error": "Saved manual review is unreadable or its reviewed artifacts changed.",
                    "review_is_current": False,
                }
        ten_gate_path = Path(proj.root_dir) / "qa" / "final_10_gate_report.json"
        ten_gates = {}
        if ten_gate_path.is_file():
            try:
                ten_gates = json.loads(ten_gate_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                ten_gates = {"report_error": "Saved 10-gate report is unreadable."}
        if (
            proj.status == ProjectStatus.APPROVED
            and (
                manual_review.get("review_is_current") is not True
                or ten_gates.get("ready_for_publication") != "PASSED"
            )
        ):
            proj = mgr.update_status(project_id, ProjectStatus.NEEDS_REVIEW)
        pipeline_tasks: list[dict] = []
        task_table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'agent_tasks'"
        ).fetchone()
        if task_table_exists:
            rows = conn.execute(
                """
                SELECT task_id, handler, status, attempts, error, updated_at, created_at
                FROM agent_tasks
                WHERE workflow_id = ?
                ORDER BY updated_at DESC, created_at DESC
                """,
                (f"chapter-pipeline:{project_id}",),
            ).fetchall()
            latest_by_handler: dict[str, dict] = {}
            stage_names = {
                "pipeline_ingestion": "1. Input ingestion",
                "pipeline_academic": "2. Academic research & evidence",
                "pipeline_teaching": "3. Teaching script & study material",
                "pipeline_visuals": "4. Storyboard & visual production",
                "pipeline_voice": "5. Voice & subtitles",
                "pipeline_render": "6. Video rendering",
                "pipeline_qa": "7. Quality assurance",
            }
            for row in rows:
                handler = row["handler"]
                if handler in stage_names and handler not in latest_by_handler:
                    latest_by_handler[handler] = {
                        "task_id": row["task_id"],
                        "handler": handler,
                        "stage_name": stage_names[handler],
                        "status": row["status"],
                        "attempts": row["attempts"],
                        "error": row["error"],
                        "updated_at": row["updated_at"],
                    }
            pipeline_tasks = [
                latest_by_handler[key]
                for key in stage_names
                if key in latest_by_handler
            ]
        render_stage_path = Path(proj.root_dir) / "workflow" / "stages" / "render.json"
        render_stage = {}
        if render_stage_path.is_file():
            try:
                render_stage = json.loads(render_stage_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                render_stage = {"report_error": "Render-stage report is unreadable."}
        shorts_manifest = render_stage.get("shorts_manifest") or {}
        return {
            "project": proj.model_dump(),
            "qa_gates": gates,
            "ten_gates": ten_gates,
            "claims_count": claims_count,
            "manual_review": manual_review,
            "pipeline_tasks": pipeline_tasks,
            "shorts_manifest": shorts_manifest,
        }

    @app.get("/api/projects/{project_id}/shorts")
    def list_project_shorts(project_id: str) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        manifest_path = Path(proj.root_dir) / "render" / "shorts" / "shorts_manifest.json"
        if not manifest_path.is_file():
            return {"status": "NO_SHORTS_RENDERED", "rendered_count": 0, "shorts": []}
        try:
            report = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=500, detail="Shorts manifest is unreadable.") from exc
        return report

    @app.get("/api/projects/{project_id}/shorts/{short_id}/video")
    def download_project_short(project_id: str, short_id: str) -> FileResponse:
        if not re.fullmatch(r"SHORT_\d{2}", short_id):
            raise HTTPException(status_code=400, detail="Invalid Short ID.")
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        path = Path(proj.root_dir) / "render" / "shorts" / f"{short_id}.mp4"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Rendered Short not found.")
        return FileResponse(path, media_type="video/mp4", filename=f"{proj.slug}_{short_id}.mp4")

    @app.get("/api/projects/{project_id}/shorts/{short_id}/subtitles")
    def download_project_short_subtitles(project_id: str, short_id: str) -> FileResponse:
        if not re.fullmatch(r"SHORT_\d{2}", short_id):
            raise HTTPException(status_code=400, detail="Invalid Short ID.")
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        path = Path(proj.root_dir) / "render" / "shorts" / f"{short_id}.srt"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Short subtitles not found.")
        return FileResponse(path, media_type="application/x-subrip", filename=f"{short_id}.srt")

    @app.post("/api/projects/{project_id}/media")
    async def upload_project_media(
        project_id: str,
        media_files: list[UploadFile] = File(...),
    ) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not media_files:
            raise HTTPException(status_code=400, detail="Select at least one media file.")
        if len(media_files) > 20:
            raise HTTPException(status_code=413, detail="A maximum of 20 source media files may be uploaded per request.")
        allowed = {
            ".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi",
            ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg",
            ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg",
        }
        project_dir = Path(proj.root_dir)
        media_dir = project_dir / "assets" / "source_media"
        media_dir.mkdir(parents=True, exist_ok=True)
        saved: list[dict] = []
        total_bytes = 0
        ledger = AssetRightsLedger(conn, project_dir)
        for upload in media_files:
            original_name = (upload.filename or "").replace("\\", "/").split("/")[-1]
            suffix = Path(original_name).suffix.lower()
            if not original_name or suffix not in allowed:
                raise HTTPException(status_code=415, detail=f"Unsupported source media format: {suffix or 'no extension'}.")
            destination = media_dir / f"{uuid.uuid4().hex}{suffix}"
            written = 0
            try:
                with destination.open("wb") as output:
                    while True:
                        chunk = await upload.read(1024 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        total_bytes += len(chunk)
                        if written > 1024 * 1024 * 1024 or total_bytes > 2 * 1024 * 1024 * 1024:
                            raise HTTPException(status_code=413, detail="Source media limit is 1 GB per file and 2 GB per request.")
                        output.write(chunk)
                if written == 0:
                    raise HTTPException(status_code=400, detail=f"Source media file is empty: {original_name}.")
                media_kind = (
                    "user_source_video" if suffix in {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}
                    else "user_source_audio" if suffix in {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
                    else "user_source_image"
                )
                asset_id = ledger.register_asset(
                    project_id=project_id,
                    asset_type=media_kind,
                    file_path=destination,
                    creator="User upload (ownership not verified)",
                    licence="UNKNOWN_USER_UPLOAD",
                    rights_status=RightsStatus.UNVERIFIED,
                    attribution="User-uploaded source media. Licence and permission must be reviewed before publication.",
                )
                saved.append({
                    "asset_id": asset_id,
                    "file_name": original_name,
                    "stored_path": str(destination),
                    "size_bytes": written,
                    "rights_status": RightsStatus.UNVERIFIED.value,
                })
            except HTTPException:
                destination.unlink(missing_ok=True)
                raise
            except Exception:
                destination.unlink(missing_ok=True)
                raise
        return {
            "project_id": project_id,
            "saved_count": len(saved),
            "rights_status": RightsStatus.UNVERIFIED.value,
            "warning": "Uploaded media is available to the editor bundle, but rights have not been cleared for publication.",
            "assets": saved,
        }

    @app.post("/api/projects/{project_id}/run")
    def run_project_pipeline(
        project_id: str,
        typed_notes: str = Form(default=""),
        notes_file: Optional[UploadFile] = File(default=None),
        voice_file: Optional[UploadFile] = File(default=None),
    ) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        if len(typed_notes.encode("utf-8")) > 512 * 1024:
            raise HTTPException(status_code=413, detail="Pasted notes exceed the 512 KB limit.")

        proj_dir = Path(proj.root_dir)
        tmp_dir = proj_dir / "inputs" / "uploads_tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        def save_bounded_upload(
            upload: UploadFile,
            allowed_extensions: set[str],
            max_bytes: int,
            label: str,
        ) -> Path:
            original_name = (upload.filename or "").replace("\\", "/").split("/")[-1]
            suffix = Path(original_name).suffix.lower()
            if not original_name or suffix not in allowed_extensions:
                raise HTTPException(
                    status_code=415,
                    detail=f"{label} extension must be one of: {', '.join(sorted(allowed_extensions))}.",
                )
            destination = tmp_dir / f"{uuid.uuid4().hex}{suffix}"
            written = 0
            try:
                with destination.open("wb") as output:
                    while True:
                        chunk = upload.file.read(1024 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > max_bytes:
                            raise HTTPException(
                                status_code=413,
                                detail=f"{label} exceeds the {max_bytes // (1024 * 1024)} MB limit.",
                            )
                        output.write(chunk)
                if written == 0:
                    raise HTTPException(status_code=400, detail=f"{label} file is empty.")
                return destination
            except Exception:
                destination.unlink(missing_ok=True)
                raise

        notes_paths: list[Path] = []
        if notes_file and notes_file.filename:
            notes_paths.append(save_bounded_upload(
                notes_file,
                {".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".md"},
                100 * 1024 * 1024,
                "Notes file",
            ))

        voice_path: Optional[Path] = None
        if voice_file and voice_file.filename:
            voice_path = save_bounded_upload(
                voice_file,
                {".wav", ".mp3", ".m4a"},
                250 * 1024 * 1024,
                "Voice recording",
            )

        producer = ExecutiveProducer(conn, resolved_projects)
        return producer.execute_task_graph(
            project_id=project_id,
            notes_files=notes_paths,
            typed_notes=typed_notes,
            voice_path=voice_path,
            ai_narration=False,
            allow_youtube_upload=False,
            human_publish_approval=False,
        )

    @app.post("/api/projects/{project_id}/research/discover")
    def discover_project_research(
        project_id: str, payload: ResearchDiscoveryRequest
    ) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        result = ResearchDiscovery(
            EvidenceEngine(conn, Path(proj.root_dir))
        ).discover(
            project_id=project_id,
            query=payload.query,
            limit=payload.limit,
            cutoff_date=proj.cutoff_date if proj.content_category == "current_affairs" else None,
            require_dated_sources=proj.content_category == "current_affairs",
        )
        return result

    @app.get("/api/i18n/capabilities")
    def get_i18n_capabilities() -> dict:
        translation = TranslationService().capabilities()
        models = PiperTTSEngine.inventory_piper_models()
        return {
            "translation": translation,
            "language_catalogue": [
                {"code": code, "label": label}
                for code, label in LANGUAGE_LABELS.items()
            ],
            "piper_models": models,
            "license_policy": (
                "Dubbing is allowed only when the model entry in voice_licenses.json "
                "contains license, attribution, commercial_use=true and confirmed_by."
            ),
        }

    @app.post("/api/projects/{project_id}/dub")
    def create_language_output(project_id: str, payload: DubLanguageRequest) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        project_dir = Path(proj.root_dir)
        storyboard_path = project_dir / "storyboard" / "storyboard.json"
        if not storyboard_path.is_file():
            raise HTTPException(status_code=409, detail="Run production and generate a storyboard before translation.")
        try:
            scenes = [
                SceneSpec.model_validate(item)
                for item in json.loads(storyboard_path.read_text(encoding="utf-8"))
            ]
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=409, detail=f"Storyboard cannot be translated: {exc}") from exc
        if not scenes:
            raise HTTPException(status_code=409, detail="Storyboard contains no scenes.")

        translator = TranslationService()
        try:
            translation = translator.translate_segments(
                [scene.narration_text for scene in scenes], payload.target_language
            )
        except TranslationUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except (ValueError, requests.RequestException) as exc:
            raise HTTPException(status_code=502, detail=f"Translation provider failed: {exc}") from exc

        translated_texts = translation["translated_texts"]
        translated_scenes = [
            scene.model_copy(update={"narration_text": translated})
            for scene, translated in zip(scenes, translated_texts)
        ]
        script_path = translator.write_translated_script(
            project_dir, proj.chapter_title, scenes, translated_texts,
            payload.target_language, translation["provider"],
        )
        language_dir = project_dir / "subtitles" / payload.target_language
        language_dir.mkdir(parents=True, exist_ok=True)
        subtitle_path = language_dir / "subtitles.srt"
        estimated_duration = sum(max(1.0, scene.estimated_duration_sec) for scene in scenes)
        VoiceAudioProcessor(project_dir).generate_subtitles(
            translated_scenes, total_audio_sec=estimated_duration, output_path=subtitle_path
        )

        tts = PiperTTSEngine(project_dir, rights_ledger=AssetRightsLedger(conn, project_dir))
        matching_models = [
            model for model in tts.discover_piper_models()
            if model["language_code"] == payload.target_language
        ]
        usable_models = [model for model in matching_models if model["usable_for_dubbing"]]
        response: dict[str, Any] = {
            "status": "TRANSLATION_READY_VOICE_MODEL_REQUIRED",
            "translation": {
                **{key: value for key, value in translation.items() if key != "translated_texts"},
                "source_language": "AUTO_DETECTED",
                "human_review_required": True,
            },
            "translated_script": str(script_path),
            "translated_subtitles": str(subtitle_path),
            "matching_piper_models": matching_models,
            "dubbed_audio": None,
            "dubbed_video": None,
        }
        if not usable_models:
            response["voice_requirement"] = (
                "Install a target-language Piper model and verify its licence in "
                "data/tts_models/piper/voice_licenses.json. No substitute voice is used."
            )
        else:
            model = usable_models[0]
            try:
                audio = tts.synthesize_translated_scenes(
                    project_id, scenes, translated_texts,
                    payload.target_language, Path(model["model_path"]),
                )
                response["dubbed_audio"] = audio
                base_video = project_dir / "render" / "final" / "final_video.mp4"
                if base_video.is_file():
                    response["dubbed_video"] = VideoRenderer.render_dubbed_variant(
                        project_dir, payload.target_language, base_video,
                        Path(audio["narration_wav"]), Path(audio["subtitles_srt"]),
                    )
                    response["status"] = "DUBBED_VIDEO_RENDERED_NEEDS_HUMAN_REVIEW"
                else:
                    response["status"] = "DUBBED_AUDIO_READY_VIDEO_RENDER_REQUIRED"
            except (OSError, RuntimeError, ValueError, PermissionError) as exc:
                response["status"] = "VOICE_GENERATION_BLOCKED"
                response["voice_error"] = f"{type(exc).__name__}: {str(exc)[:500]}"

        output_dir = project_dir / "render" / "languages" / payload.target_language
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "language_output_manifest.json").write_text(
            json.dumps(response, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
        return response

    @app.get("/api/projects/{project_id}/research")
    def get_research_ledger(project_id: str) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        sources = [
            dict(row) for row in conn.execute(
                "SELECT * FROM sources WHERE project_id = ? ORDER BY id", (project_id,)
            ).fetchall()
        ]
        claims = [
            dict(row) for row in conn.execute(
                """
                SELECT c.*, s.title AS source_title, s.url AS source_url,
                       s.source_tier AS source_tier
                FROM claims AS c
                LEFT JOIN sources AS s ON s.id = c.source_id
                WHERE c.project_id = ? ORDER BY c.id
                """,
                (project_id,),
            ).fetchall()
        ]
        return {"project_id": proj.id, "content_category": proj.content_category,
                "sources": sources, "claims": claims}

    @app.post("/api/projects/{project_id}/sources")
    def create_research_source(project_id: str, payload: ResearchSourceCreate) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        parsed = urlparse(payload.url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(status_code=422, detail="Research source URL must use http or https.")
        source_id = EvidenceEngine(conn, Path(proj.root_dir)).add_source(
            project_id=project_id,
            title=payload.title,
            publisher=payload.publisher,
            source_tier=payload.source_tier,
            url=payload.url,
            pub_date=payload.pub_date,
            notes=payload.notes,
        )
        return {"source_id": source_id, "status": "SOURCE_REGISTERED"}

    @app.post("/api/projects/{project_id}/claims")
    def create_research_claim(project_id: str, payload: ResearchClaimCreate) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if payload.source_id:
            source = conn.execute(
                "SELECT id FROM sources WHERE id = ? AND project_id = ?",
                (payload.source_id, project_id),
            ).fetchone()
            if source is None:
                raise HTTPException(status_code=404, detail="Source does not belong to this project.")
        evidence = EvidenceEngine(conn, Path(proj.root_dir))
        claim_id = evidence.add_claim(
            project_id=project_id,
            statement=payload.statement,
            chapter_section=payload.chapter_section,
            status=(
                VerificationStatus.HUMAN_REVIEW_REQUIRED
                if payload.source_id else VerificationStatus.UNSUPPORTED
            ),
            source_id=payload.source_id,
            page_or_section=payload.page_or_section,
            ref_period=payload.ref_period,
            verification_notes="Manually entered; requires review against the cited source.",
        )
        return {"claim_id": claim_id, "status": "HUMAN_REVIEW_REQUIRED"}

    @app.post("/api/projects/{project_id}/claims/{claim_id}/verify")
    def verify_research_claim(
        project_id: str, claim_id: str, payload: ClaimVerificationRequest
    ) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        claim = conn.execute(
            "SELECT id FROM claims WHERE id = ? AND project_id = ?",
            (claim_id, project_id),
        ).fetchone()
        source = conn.execute(
            "SELECT id FROM sources WHERE id = ? AND project_id = ?",
            (payload.source_id, project_id),
        ).fetchone()
        if claim is None:
            raise HTTPException(status_code=404, detail="Claim not found in this project.")
        if source is None:
            raise HTTPException(status_code=404, detail="Source not found in this project.")
        try:
            EvidenceEngine(conn, Path(proj.root_dir)).verify_claim_against_source(
                claim_id=claim_id,
                source_id=payload.source_id,
                page_or_section=payload.page_or_section,
                evidence_excerpt=payload.evidence_excerpt,
                ref_period=payload.ref_period,
                reviewer=payload.reviewer,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "claim_id": claim_id,
            "status": VerificationStatus.VERIFIED.value,
            "verification_method": "HUMAN_ATTESTED_SOURCE_EXCERPT",
            "limitation": "The system records the reviewer attestation; it does not independently prove semantic support.",
        }

    @app.post("/api/projects/{project_id}/retry")
    def prepare_pipeline_retry(project_id: str, payload: ManualRetryRequest) -> dict:
        try:
            mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        store = AgentTaskStore(conn)
        inner_workflow_id = f"chapter-pipeline:{project_id}"
        inner_rows = store.list_workflow(inner_workflow_id)
        stage_order = [
            "pipeline_ingestion",
            "pipeline_academic",
            "pipeline_teaching",
            "pipeline_visuals",
            "pipeline_voice",
            "pipeline_render",
            "pipeline_qa",
        ]
        latest: dict[str, dict] = {}
        for row in inner_rows:
            handler = row["handler"]
            previous = latest.get(handler)
            current_time = str(row.get("updated_at") or row.get("created_at") or "")
            previous_time = str(
                (previous or {}).get("updated_at") or (previous or {}).get("created_at") or ""
            )
            if previous is None or current_time >= previous_time:
                latest[handler] = row

        if not latest:
            raise HTTPException(status_code=409, detail="No persisted production stages are available to retry.")

        voice_row = latest.get("pipeline_voice")
        if voice_row and voice_row["status"] == "BLOCKED":
            try:
                voice_output = json.loads(voice_row.get("output_json") or "{}")
            except (TypeError, json.JSONDecodeError):
                voice_output = {}
            if voice_output.get("pipeline_status") == ProjectStatus.WAITING_FOR_VOICE.value:
                raise HTTPException(
                    status_code=409,
                    detail="Voice is the missing input, not a failed task. Upload the creator recording in Run Production to continue.",
                )

        target_handler = next(
            (
                handler for handler in stage_order
                if handler in latest
                and latest[handler]["status"] in {"FAILED", "BLOCKED", "REVIEW_REQUIRED"}
            ),
            None,
        )
        if target_handler is None:
            raise HTTPException(
                status_code=409,
                detail="No failed or blocked production stage exists. Review the current stage and QA status before retrying.",
            )

        try:
            reset_inner = store.retry_from_handler(
                inner_workflow_id,
                target_handler,
                reviewer=payload.reviewer,
                reason=payload.reason,
                partial_outputs_inspected=payload.partial_outputs_inspected,
                ordered_handlers=stage_order,
            )
            outer_row = conn.execute(
                """
                SELECT workflow_id FROM agent_tasks
                WHERE workflow_id LIKE ? AND handler = 'chapter_pipeline'
                ORDER BY updated_at DESC, created_at DESC
                LIMIT 1
                """,
                (f"production:{project_id}:%",),
            ).fetchone()
            reset_outer: list[str] = []
            if outer_row:
                reset_outer = store.retry_from_handler(
                    outer_row["workflow_id"],
                    "chapter_pipeline",
                    reviewer=payload.reviewer,
                    reason=payload.reason,
                    partial_outputs_inspected=payload.partial_outputs_inspected,
                    ordered_handlers=[
                        "preflight",
                        "chapter_pipeline",
                        "editorial_packaging",
                        "gated_private_publish",
                    ],
                    allow_completed_start=True,
                )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        return {
            "status": "RETRY_PREPARED",
            "start_stage": target_handler,
            "reset_inner_tasks": reset_inner,
            "reset_outer_tasks": reset_outer,
            "reviewer": payload.reviewer,
            "next_action": "Run production again. The saved project input bundle will be reused when no new notes are uploaded.",
        }

    @app.post("/api/projects/{project_id}/review")
    def save_manual_review(project_id: str, payload: ManualQAReview) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        project_dir = Path(proj.root_dir)
        review_path = project_dir / "qa" / "manual_review.json"
        review_path.parent.mkdir(parents=True, exist_ok=True)
        storyboard_path = project_dir / "storyboard" / "storyboard.json"
        scenes: list[SceneSpec] = []
        if storyboard_path.is_file():
            try:
                raw_scenes = json.loads(storyboard_path.read_text(encoding="utf-8"))
                scenes = [SceneSpec.model_validate(item) for item in raw_scenes]
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                raise HTTPException(status_code=400, detail=f"Storyboard cannot be reviewed: {exc}") from exc
        final_video = project_dir / "render" / "final" / "final_video.mp4"
        final_video_arg = final_video if final_video.is_file() else None
        auditor = TenGateAuditor(conn, project_dir)
        artifact_fingerprint = auditor.review_fingerprint(project_id, scenes, final_video_arg)
        review = {
            "artifact_fingerprint": artifact_fingerprint,
            "reviewer": payload.reviewer,
            "checks": {
                "content_scope_coverage": payload.content_scope_coverage,
                "teaching_clarity": payload.teaching_clarity,
                "visual_relevance": payload.visual_relevance,
                "voice_subtitle_alignment": payload.voice_subtitle_alignment,
                "final_playback_inspection": payload.final_playback_inspection,
            },
            "notes": payload.notes,
            "reviewed_at": utc_now_iso(),
        }
        temp_path = review_path.with_suffix(".json.tmp")
        temp_path.write_text(json.dumps(review, indent=2, ensure_ascii=False), encoding="utf-8")
        temp_path.replace(review_path)
        response = {"manual_review": review}
        if storyboard_path.is_file():
            response["ten_gates"] = auditor.run_ten_gates(
                project_id, scenes, final_video_arg
            )
        return response

    @app.post("/api/projects/{project_id}/backup")
    def backup_project(project_id: str) -> dict:
        bkp_path = mgr.backup_project(project_id, resolved_projects.parent / "backups")
        return {"backup_path": str(bkp_path)}

    @app.get("/api/youtube/status")
    def youtube_oauth_status() -> dict:
        return YouTubePublisher().get_oauth_status()

    @app.post("/api/projects/{project_id}/publish")
    def publish_approved_project(
        project_id: str, payload: YouTubePublishRequest
    ) -> dict:
        if not payload.confirm_publish:
            raise HTTPException(
                status_code=409,
                detail="Explicit per-run publication confirmation is required.",
            )
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if proj.status != ProjectStatus.APPROVED:
            raise HTTPException(
                status_code=409,
                detail="Project must have current final human approval before upload.",
            )

        project_dir = Path(proj.root_dir)
        storyboard_path = project_dir / "storyboard" / "storyboard.json"
        final_video = project_dir / "render" / "final" / "final_video.mp4"
        review_path = project_dir / "qa" / "manual_review.json"
        if not storyboard_path.is_file() or not final_video.is_file() or not review_path.is_file():
            raise HTTPException(status_code=409, detail="Final video, storyboard or manual review is missing.")
        try:
            scenes = [
                SceneSpec.model_validate(item)
                for item in json.loads(storyboard_path.read_text(encoding="utf-8"))
            ]
            review = json.loads(review_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=409, detail=f"Release files cannot be validated: {exc}") from exc

        auditor = TenGateAuditor(conn, project_dir)
        current_fingerprint = auditor.review_fingerprint(project_id, scenes, final_video)
        if review.get("artifact_fingerprint") != current_fingerprint:
            mgr.update_status(project_id, ProjectStatus.NEEDS_REVIEW)
            raise HTTPException(
                status_code=409,
                detail="Manual review is stale because reviewed artifacts or evidence changed. Review the current outputs again.",
            )
        report = auditor.run_ten_gates(
            project_id, scenes, final_video, human_approved_by=payload.approver
        )
        if report.get("ready_for_publication") != "PASSED":
            mgr.update_status(project_id, ProjectStatus.NEEDS_REVIEW)
            blockers = [
                f"{name}={status}" for name, status in report.get("gates", {}).items()
                if status != "PASSED"
            ]
            raise HTTPException(
                status_code=409,
                detail="Publication QA is not ready: " + (", ".join(blockers) or "review requirements remain pending"),
            )

        receipt_path = project_dir / "publishing" / "youtube_upload_receipt.json"
        lock_path = project_dir / "publishing" / "youtube_upload_in_progress.json"
        video_sha256 = sha256_file(final_video)
        if receipt_path.is_file():
            try:
                previous_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                previous_receipt = {}
            previous_upload = previous_receipt.get("upload_result", {})
            if (
                previous_upload.get("status") == "UPLOADED"
                and previous_receipt.get("video_sha256") == video_sha256
            ):
                return {
                    **previous_receipt,
                    "status": "ALREADY_UPLOADED",
                    "message": "This exact approved video has already been uploaded. No second upload was attempted.",
                }
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with lock_path.open("x", encoding="utf-8") as descriptor:
                descriptor.write(json.dumps({
                    "project_id": project_id,
                    "requested_by": payload.approver,
                    "requested_at": utc_now_iso(),
                    "video_sha256": video_sha256,
                }))
        except FileExistsError as exc:
            raise HTTPException(
                status_code=409,
                detail="An upload attempt is already in progress or needs reconciliation.",
            ) from exc

        publisher = YouTubePublisher()
        metadata = {
            "video_title": proj.chapter_title[:100],
            "description": (
                f"{proj.content_category.replace('_', ' ').title()} educational documentary. "
                f"Research cutoff: {proj.cutoff_date}. Human-reviewed before upload."
            ),
            "tags": ["Education", "Learning", proj.content_category.replace("_", " ")],
            "chapters": report.get("chapters", []),
        }
        result = publisher.upload_video(
            final_video,
            metadata=metadata,
            qa_passed=True,
            privacy_status=payload.privacy_status,
            human_approved_by=payload.approver,
        )
        receipt = {
            "project_id": project_id,
            "requested_by": payload.approver,
            "requested_privacy": payload.privacy_status,
            "confirmed_this_run": payload.confirm_publish,
            "requested_at": utc_now_iso(),
            "video_sha256": video_sha256,
            "qa_status": report.get("ready_for_publication"),
            "upload_result": result,
        }
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
        lock_path.unlink(missing_ok=True)
        return receipt

    @app.post("/api/projects/{project_id}/approve")
    def approve_project(project_id: str, approver: str = "User") -> dict:
        proj = mgr.get_project(project_id)
        project_dir = Path(proj.root_dir)
        storyboard_path = project_dir / "storyboard" / "storyboard.json"
        if not storyboard_path.is_file():
            raise HTTPException(status_code=400, detail="Storyboard is not available for final review.")
        try:
            raw_scenes = json.loads(storyboard_path.read_text(encoding="utf-8"))
            scenes = [SceneSpec.model_validate(item) for item in raw_scenes]
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Storyboard cannot be reviewed: {exc}") from exc
        final_video = project_dir / "render" / "final" / "final_video.mp4"
        report = TenGateAuditor(conn, project_dir).run_ten_gates(
            project_id, scenes, final_video if final_video.is_file() else None,
            human_approved_by=approver,
        )
        if report["ready_for_publication"] != "PASSED":
            mgr.update_status(project_id, ProjectStatus.NEEDS_REVIEW)
            blockers = [
                f"{name}={status}"
                for name, status in report.get("gates", {}).items()
                if status != "PASSED"
            ]
            raise HTTPException(
                status_code=400,
                detail="Final approval blocked: " + (", ".join(blockers) or "QA requirements are not satisfied."),
            )
        mgr.update_status(project_id, ProjectStatus.APPROVED)
        return {**report, "project_status": ProjectStatus.APPROVED.value}

    @app.get("/api/projects/{project_id}/video")
    def download_video(project_id: str) -> FileResponse:
        proj = mgr.get_project(project_id)
        mp4 = Path(proj.root_dir) / "render" / "final" / "final_video.mp4"
        if not mp4.exists():
            raise HTTPException(status_code=404, detail="Final video not rendered yet.")
        return FileResponse(mp4, media_type="video/mp4", filename=f"{proj.slug}.mp4")

    @app.get("/api/projects/{project_id}/operations")
    def get_project_operations(project_id: str) -> dict:
        try:
            mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        monitor = RuntimeMonitor(conn, resolved_projects)
        return monitor.get_live_project_status(project_id)

    @app.post("/api/projects/{project_id}/recover")
    def auto_recover_project(project_id: str) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        recovery = RecoveryCoordinator(conn, resolved_projects)
        interrupted = recovery.detect_interrupted_tasks(project_id)
        temp_cleaned = recovery.clean_temporary_artifacts(Path(proj.root_dir))
        db_status = recovery.check_database_integrity()
        freshness = recovery.validate_approval_freshness(project_id, Path(proj.root_dir))
        eligibility = recovery.assess_recovery_eligibility(project_id, Path(proj.root_dir))
        return {
            "project_id": project_id,
            "status": "RECOVERED",
            "interrupted_tasks_quarantined": interrupted,
            "temporary_artifacts_cleaned": temp_cleaned,
            "database_integrity": db_status,
            "approval_freshness": freshness,
            "recovery_eligibility": eligibility,
            "recovered_at": utc_now_iso(),
        }

    @app.post("/api/projects/{project_id}/cleanup-temp")
    def cleanup_temp_files(project_id: str) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        recovery = RecoveryCoordinator(conn, resolved_projects)
        result = recovery.clean_temporary_artifacts(Path(proj.root_dir))
        return {"project_id": project_id, **result}

    @app.post("/api/projects/{project_id}/verify-db")
    def verify_database() -> dict:
        recovery = RecoveryCoordinator(conn, resolved_projects)
        return recovery.check_database_integrity()

    @app.get("/api/knowledge-packs")
    def list_knowledge_packs() -> list[dict]:
        from aevora_studio.core.paths import PROJECT_ROOT
        packs_dir = PROJECT_ROOT / "data" / "knowledge_packs"
        if not packs_dir.is_dir():
            return []
        items = []
        for p in sorted(packs_dir.glob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                items.append({
                    "pack_id": p.stem,
                    "chapter_title": data.get("chapter_title", p.stem),
                    "content_category": data.get("content_category", "upsc"),
                    "sources_count": len(data.get("sources", [])),
                    "claims_count": len(data.get("claims", [])),
                })
            except (OSError, json.JSONDecodeError):
                continue
        return items

    @app.post("/api/projects/{project_id}/load-knowledge-pack")
    def load_knowledge_pack(project_id: str, pack_id: str) -> dict:
        from aevora_studio.core.paths import PROJECT_ROOT
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if not re.fullmatch(r"[A-Za-z0-9_-]+", pack_id):
            raise HTTPException(status_code=400, detail="Invalid knowledge pack identifier.")
        pack_path = PROJECT_ROOT / "data" / "knowledge_packs" / f"{pack_id}.json"
        if not pack_path.is_file():
            raise HTTPException(status_code=404, detail=f"Knowledge pack not found: {pack_id}")
        data = json.loads(pack_path.read_text(encoding="utf-8"))
        ev = EvidenceEngine(conn, Path(proj.root_dir))
        source_map: dict[str, str] = {}
        for src in data.get("sources", []):
            source_map[src["key"]] = ev.add_source(
                project_id=project_id,
                title=src["title"],
                publisher=src["publisher"],
                source_tier=src["source_tier"],
                url=src["url"],
                pub_date=src.get("pub_date"),
            )
        claims_added = 0
        for clm in data.get("claims", []):
            ev.add_claim(
                project_id=project_id,
                statement=clm["statement"],
                chapter_section=clm["section"],
                status=VerificationStatus.VERIFIED,
                source_id=source_map.get(clm["source_key"]),
                page_or_section=clm.get("page_or_section"),
            )
            claims_added += 1
        return {"project_id": project_id, "pack_id": pack_id, "sources_added": len(source_map), "claims_added": claims_added}

    @app.get("/api/projects/{project_id}/study-pack")
    def get_study_pack(project_id: str) -> dict:
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        t_dir = Path(proj.root_dir) / "teaching"
        files = {}
        if t_dir.is_dir():
            for f in sorted(t_dir.iterdir()):
                if f.is_file():
                    files[f.name] = str(f)
        return {"project_id": project_id, "teaching_dir": str(t_dir), "files": files}

    @app.get("/api/projects/{project_id}/study-pack/{filename}")
    def download_study_pack_file(project_id: str, filename: str) -> FileResponse:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", filename) or ".." in filename:
            raise HTTPException(status_code=400, detail="Invalid filename.")
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        target = (Path(proj.root_dir) / "teaching" / filename).resolve()
        teaching_root = (Path(proj.root_dir) / "teaching").resolve()
        if target.parent != teaching_root or not target.is_file():
            raise HTTPException(status_code=404, detail="Study pack file not found.")
        media = "text/html" if target.suffix == ".html" else ("application/json" if target.suffix == ".json" else "text/plain")
        return FileResponse(target, media_type=media)

    @app.get("/api/editor/status")
    def editor_status() -> dict:
        from aevora_studio.editor import FreeCutBridge
        bridge = FreeCutBridge()
        return {"status": bridge.inspect_status(), "capabilities": bridge.get_capabilities()}

    @app.post("/api/projects/{project_id}/editor/export")
    def export_project_to_editor(project_id: str) -> dict:
        from aevora_studio.editor import EditorHandoffEngine
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        try:
            return EditorHandoffEngine(conn, Path(proj.root_dir)).export_to_editor(
                project_id,
                fps=getattr(proj, "frame_rate", 30),
                resolution=getattr(proj, "resolution", "1920x1080"),
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/editor/bundle")
    def download_freecut_bundle(project_id: str) -> FileResponse:
        from aevora_studio.editor import EditorHandoffEngine
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        try:
            report = EditorHandoffEngine(conn, Path(proj.root_dir)).export_to_editor(
                project_id,
                fps=getattr(proj, "frame_rate", 30),
                resolution=getattr(proj, "resolution", "1920x1080"),
            )
            bundle_path = Path(report["freecut_bundle_path"])
            return FileResponse(
                bundle_path,
                media_type="application/zip",
                filename=f"{proj.slug}.freecut.zip",
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/editor/import")
    async def import_project_from_editor(
        project_id: str,
        edited_video: UploadFile = File(...),
    ) -> dict:
        from aevora_studio.editor import EditorHandoffEngine
        try:
            proj = mgr.get_project(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        project_dir = Path(proj.root_dir)
        tmp_dir = project_dir / "editor_handoff" / "imports"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(edited_video.filename or "edited.mp4").suffix.lower() or ".mp4"
        if suffix != ".mp4":
            raise HTTPException(status_code=415, detail="Only MP4 editor exports are accepted.")
        dest = tmp_dir / f"editor_upload_{uuid.uuid4().hex[:8]}.mp4"
        written = 0
        max_upload_bytes = 2 * 1024 * 1024 * 1024
        try:
            with dest.open("wb") as output:
                while True:
                    chunk = await edited_video.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > max_upload_bytes:
                        raise HTTPException(status_code=413, detail="Edited MP4 exceeds the 2 GB import limit.")
                    output.write(chunk)
            if written == 0:
                raise HTTPException(status_code=400, detail="Edited MP4 is empty.")
            return EditorHandoffEngine(conn, project_dir).import_from_editor(project_id, dest)
        except HTTPException:
            dest.unlink(missing_ok=True)
            raise
        except (ValueError, FileNotFoundError, RuntimeError) as exc:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception:
            dest.unlink(missing_ok=True)
            raise

    return app
