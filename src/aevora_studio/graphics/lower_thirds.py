"""Documentary lower-thirds overlay generator and YouTube chapter formatter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from aevora_studio.graphics.design_system import ColorPalette, FontManager


class DocumentaryLowerThirds:
    """Generates transparent RGBA lower-third overlays and YouTube chapter timestamps."""

    def __init__(self, project_dir: Path) -> None:
        self.project_dir = Path(project_dir)
        self.out_dir = self.project_dir / "assets" / "generated" / "lower_thirds"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.pub_dir = self.project_dir / "publishing"
        self.pub_dir.mkdir(parents=True, exist_ok=True)

    def render_lower_third(
        self,
        scene_id: str,
        title: str,
        source_badge: str = "Verified Source",
        width: int = 1920,
        height: int = 1080,
    ) -> Path:
        """Create a transparent 1080p PNG lower-third banner for documentary compositing."""
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        box_x0, box_y0 = 72, height - 210
        box_x1, box_y1 = 1120, height - 86
        # Semi-transparent dark slate card + amber accent strip
        draw.rectangle([box_x0, box_y0, box_x1, box_y1], fill=(15, 23, 42, 225))
        draw.rectangle([box_x0, box_y0, box_x0 + 10, box_y1], fill=(245, 158, 11, 255))

        f_title = FontManager.get_font(30, bold=True)
        f_sub = FontManager.get_font(20, bold=False)

        clean_title = title[:64] + ("..." if len(title) > 64 else "")
        clean_src = f"Source: {source_badge[:72]}"
        draw.text((box_x0 + 28, box_y0 + 20), clean_title, font=f_title, fill=(248, 250, 252, 255))
        draw.text((box_x0 + 28, box_y0 + 68), clean_src, font=f_sub, fill=(56, 189, 248, 255))

        out_path = self.out_dir / f"{scene_id}_lower_third.png"
        img.save(out_path, format="PNG")
        return out_path

    def export_youtube_chapters(self, timeline_entries: list[dict[str, Any]]) -> Path:
        """Generate copy-ready YouTube description chapter timestamps (00:00 Title)."""
        lines: list[str] = []
        elapsed = 0.0
        for idx, entry in enumerate(timeline_entries):
            total_sec = int(round(elapsed))
            mins, secs = divmod(total_sec, 60)
            hrs, mins = divmod(mins, 60)
            ts = f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs > 0 else f"{mins:02d}:{secs:02d}"
            raw_title = str(entry.get("section_title") or f"Section {idx + 1}").strip()
            lines.append(f"{ts} {raw_title}")
            elapsed += float(entry.get("duration_sec") or 0.0)

        out_path = self.pub_dir / "youtube_chapters.txt"
        out_path.write_text("\n".join(lines), encoding="utf-8")
        return out_path
