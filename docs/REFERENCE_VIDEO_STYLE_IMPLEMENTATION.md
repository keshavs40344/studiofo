# Reference-video style implementation

This implementation adapts documentary production techniques from the creator-supplied references. It does not copy their footage, scripts, music, branding, or finished graphics.

## Reference-to-technique mapping

| Reference | Technique being adapted |
|---|---|
| Dhruv Rathee — Could 26/11 Attack Have Been STOPPED? | Question-led investigative narrative, evidence callouts, event chronology and location context |
| DW Documentary — Space power struggle | Restrained documentary pacing, explanatory visuals and archival B-roll |
| Are We Alone? — Fermi paradox | Scientific scale explanations, observation-led visuals and concept-to-evidence progression |
| The Great War — Eastern Front 1914–1918 | Archival imagery, dated events, geographic context and restrained transitions |
| Indus Valley Civilization — Greatest Mystery of Ancient India | Archaeology-led narrative, artefact imagery and uncertainty-aware reconstruction |
| UPSC Indus Valley complete analysis | Full syllabus-oriented topic coverage and exam-relevant explanations |
| Discovery Channel India — Sinauli excavations | Excavation and artefact imagery, visual attribution and evidence-led interpretation |
| First supplied URL: MkrfVSVO5m0 | Title and production style not verified; no style assumption made |

## Implemented in this branch

### Cinematic scene editing
- Scene-specific Ken Burns camera movement: push-in, pull-out, horizontal pan, vertical drift or static hold.
- Subtle contrast and saturation grade, vignette and controlled scene fades.
- Cross-dissolves enabled by default.
- Outgoing segments are extended by the overlap duration so transitions preserve the narration-aligned programme duration.
- Render cache fingerprints include the cinematic filter and render version.

### Archival and archaeological B-roll
- Optional free-first still-image research via Wikimedia Commons.
- CC BY, CC0 and Public Domain licences are accepted; NC, ND, ShareAlike, unknown and missing licence records are rejected.
- Retrieved images are registered with creator, licence, attribution and source-page URL.
- Generated B-roll includes a lower-third and visible image credit.
- Media images are treated as visual assets, not factual evidence for academic claims.
- Local execution enables media research by default; set UPSC_STUDIO_MEDIA_RESEARCH_ENABLED=0 to disable it. CI disables remote media lookup by default.

### Maps and 3D reconstruction
- GeoJSON WGS84 map renderer uses supplied geometry, named features, source URL and reference date.
- Region cards are not labelled as geographic maps.
- Optional Blender renderer accepts a structured 3D scene specification with source-pinned object geometry and materials.
- If a source-backed spec or Blender is missing, the pipeline creates only a draft fallback and blocks visual release; it does not invent a reconstruction.

### Sound design
- Optional music bed is read from audio/music/ only when the exact file has an allowed asset-rights ledger record.
- Narration side-chain ducking and final limiting are applied when an approved music bed is used.
- Unregistered or rights-uncleared music is not mixed.

### Quality and evidence
- Fake bibliography fallback and internal claim-ID citations have been removed from rendered source attribution.
- Placeholder, missing asset, provenance, requested-versus-rendered visual type and fallback warnings are checked by the visual audit.
- Gate F blocks publication when a specialist visual is replaced by a generic card or a requested map/timeline/reconstruction is missing.
- Semantic relevance and full programme playback still require a human reviewer.

## Not yet complete

- The Commons integration retrieves still images, not a comprehensive licensed archival-video or stock-footage library.
- It does not yet automatically author archaeological reconstruction specifications from source documents. Every 3D object must be measured and linked to a source pinpoint before Blender can render it.
- No actual Indus Valley pilot from this branch has yet been rendered and inspected frame by frame.
- Interview capture, speaker diarisation, automatically generated sound effects, and fully automated documentary montage selection are not implemented.
- No reference video has been copied or used as an asset.

## Indus Valley pilot acceptance

1. Use an attributable, licence-eligible archaeological or site image for each suitable B-roll scene.
2. Render actual GeoJSON maps wherever a geographic map is requested.
3. Require source-pinned dimensions and materials for any 3D reconstruction.
4. Preserve narration duration through transitions and verify audio ducking.
5. Record rights and attribution for every non-generated media asset.
6. Inspect the completed MP4 frame by frame and play it fully before human release approval.