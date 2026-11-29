"""Interactive offline HTML5 Flashcard & Revision Exporter for Aevora Studio."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


class InteractiveRevisionExporter:
    """Builds a self-contained, offline-capable HTML5 revision & flashcard deck."""

    def __init__(self, teaching_dir: Path) -> None:
        self.teaching_dir = Path(teaching_dir)
        self.teaching_dir.mkdir(parents=True, exist_ok=True)

    def export(
        self,
        chapter_title: str,
        flashcards: list[dict[str, Any]],
        glossary: list[dict[str, Any]],
        key_takeaways: list[str] | None = None,
    ) -> Path:
        """Render a standalone interactive HTML file in teaching/interactive_revision.html."""
        safe_title = html.escape(chapter_title)
        cards_json = json.dumps(flashcards, ensure_ascii=False)
        glossary_json = json.dumps(glossary, ensure_ascii=False)
        takeaways_html = "".join(
            f"<li>{html.escape(t)}</li>" for t in (key_takeaways or [])
        ) or "<li>Review verified study notes and Prelims/Mains tracks.</li>"

        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title} — Interactive Revision Deck</title>
  <style>
    body {{ font-family: 'Segoe UI', sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 24px; }}
    .container {{ max-width: 900px; margin: auto; }}
    h1 {{ color: #f59e0b; margin-bottom: 6px; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 24px; margin: 16px 0; }}
    .flashcard {{ min-height: 150px; display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center; cursor: pointer; transition: transform 0.15s; }}
    .flashcard:hover {{ border-color: #f59e0b; }}
    button {{ background: #f59e0b; color: #0f172a; border: none; padding: 10px 16px; border-radius: 8px; font-weight: 600; cursor: pointer; margin-right: 8px; }}
    button.secondary {{ background: #38bdf8; }}
    .muted {{ color: #94a3b8; font-size: 13px; }}
    .term-row {{ padding: 8px 0; border-bottom: 1px solid #334155; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{safe_title}</h1>
    <p class="muted">Aevora Studio — Offline Interactive Flashcards &amp; Glossary</p>

    <div class="card">
      <h2>Flashcards (<span id="fc-counter">0 / 0</span>)</h2>
      <div class="card flashcard" id="fc-box" onclick="flipCard()">
        <div id="fc-text" style="font-size: 19px; font-weight: 600;">No flashcards loaded.</div>
        <div id="fc-hint" class="muted" style="margin-top: 12px;">Click card to flip</div>
      </div>
      <button class="secondary" onclick="prevCard()">Previous</button>
      <button onclick="nextCard()">Next Card</button>
    </div>

    <div class="card">
      <h2>Key Takeaways</h2>
      <ul>{takeaways_html}</ul>
    </div>

    <div class="card">
      <h2>Glossary</h2>
      <div id="glossary-list"></div>
    </div>
  </div>
  <script>
    const cards = {cards_json};
    const glossary = {glossary_json};
    let idx = 0, flipped = false;
    function renderCard() {{
      const counter = document.getElementById('fc-counter');
      const txt = document.getElementById('fc-text');
      const hint = document.getElementById('fc-hint');
      if (!cards.length) {{ counter.textContent = '0 / 0'; return; }}
      counter.textContent = `${{idx + 1}} / ${{cards.length}}`;
      const c = cards[idx];
      txt.textContent = flipped ? (c.back || c.answer || '') : (c.front || c.question || '');
      hint.textContent = flipped ? 'Answer (click to show question)' : 'Question (click to reveal answer)';
    }}
    function flipCard() {{ flipped = !flipped; renderCard(); }}
    function nextCard() {{ if (cards.length) {{ idx = (idx + 1) % cards.length; flipped = false; renderCard(); }} }}
    function prevCard() {{ if (cards.length) {{ idx = (idx - 1 + cards.length) % cards.length; flipped = false; renderCard(); }} }}
    const gEl = document.getElementById('glossary-list');
    gEl.innerHTML = glossary.map(g => `<div class="term-row"><strong>${{g.term || ''}}:</strong> ${{g.definition || ''}}</div>`).join('') || '<p class="muted">No glossary terms.</p>';
    renderCard();
  </script>
</body>
</html>"""
        out_path = self.teaching_dir / "interactive_revision.html"
        out_path.write_text(doc, encoding="utf-8")
        return out_path
