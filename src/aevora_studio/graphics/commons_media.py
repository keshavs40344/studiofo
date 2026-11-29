"""Free-first, licence-filtered visual research from Wikimedia Commons.

Only CC BY, CC0, and public-domain still images are eligible for the documentary
pipeline. Non-commercial, no-derivatives, share-alike, unknown, or missing licence
records are rejected. Search results are media references, not factual claim sources.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
import textwrap
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageOps

from aevora_studio.core.hardware import find_ffmpeg
from aevora_studio.db.schemas import RightsStatus, SceneSpec
from aevora_studio.graphics.design_system import ColorPalette, FontManager
from aevora_studio.graphics.rights import AssetRightsLedger


class WikimediaCommonsVisualResearcher:
    """Retrieve attributable Commons photographs for archaeological and archival B-roll."""

    API_URL = "https://commons.wikimedia.org/w/api.php"
    MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
    MAX_VIDEO_BYTES = 80 * 1024 * 1024

    def __init__(
        self,
        project_dir: Path,
        rights_ledger: AssetRightsLedger,
        session: requests.Session | None = None,
    ) -> None:
        self.project_dir = Path(project_dir)
        self.rights_ledger = rights_ledger
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "UPSC-Studio-DocumentaryMedia/1.0 (https://github.com/keshavs40344/studiofo)",
                "Accept": "application/json",
            }
        )
        self.media_dir = self.project_dir / "assets" / "research" / "commons"
        self.composed_dir = self.project_dir / "assets" / "generated" / "documentary_broll"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.composed_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _plain_text(value: Any) -> str:
        raw = str(value or "").strip()
        if raw.startswith(("https://", "http://")):
            return raw
        return " ".join(html.unescape(BeautifulSoup(raw, "html.parser").get_text(" ")).split())

    @classmethod
    def _licence_decision(cls, extmetadata: dict[str, Any]) -> tuple[bool, str, str, RightsStatus | None]:
        short_name = cls._plain_text(extmetadata.get("LicenseShortName", {}).get("value", ""))
        usage_terms = cls._plain_text(extmetadata.get("UsageTerms", {}).get("value", ""))
        license_url = cls._plain_text(extmetadata.get("LicenseUrl", {}).get("value", ""))
        combined = f"{short_name} {usage_terms}".lower()

        if any(token in combined for token in ("by-sa", "by-nc", "noncommercial", "no derivatives", "nd 4.0", "nd 3.0")):
            return False, short_name, license_url, None
        if "public domain" in combined or "cc0" in combined:
            return True, short_name or usage_terms or "Public domain", license_url, RightsStatus.PUBLIC_DOMAIN
        if "cc by" in combined and not any(token in combined for token in ("by-sa", "by-nc", "by-nd")):
            return True, short_name or usage_terms, license_url, RightsStatus.LICENSED
        return False, short_name, license_url, None

    @staticmethod
    def _query_tokens(query: str) -> set[str]:
        ignored = {
            "the", "and", "with", "from", "into", "about", "ancient", "historical",
            "documentary", "civilization", "civilisation", "explanation", "overview",
            "what", "when", "where", "how", "why", "chapter", "complete",
        }
        return {
            token for token in re.findall(r"[a-z0-9]{3,}", query.lower())
            if token not in ignored
        }

    def _search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}",
            "gsrnamespace": 6,
            "gsrlimit": min(max(limit, 1), 10),
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size|mime",
            "iiurlwidth": 2400,
            "format": "json",
            "formatversion": 2,
        }
        response = self.session.get(self.API_URL, params=params, timeout=(5, 15))
        response.raise_for_status()
        payload = response.json()
        pages = payload.get("query", {}).get("pages", [])
        if isinstance(pages, dict):
            pages = list(pages.values())

        results: list[dict[str, Any]] = []
        for page in pages:
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime") or "").lower()
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            if mime not in {"image/jpeg", "image/png", "image/webp"} or width < 640 or height < 360:
                continue
            if int(info.get("size") or 0) > self.MAX_DOWNLOAD_BYTES:
                continue

            extmetadata = info.get("extmetadata") or {}
            eligible, licence, license_url, rights_status = self._licence_decision(extmetadata)
            if not eligible or rights_status is None:
                continue
            media_url = str(info.get("thumburl") or info.get("url") or "")
            if not media_url.startswith("https://upload.wikimedia.org/"):
                continue

            title = self._plain_text(page.get("title") or "").removeprefix("File:")
            artist = self._plain_text(extmetadata.get("Artist", {}).get("value", ""))
            credit = self._plain_text(extmetadata.get("Credit", {}).get("value", ""))
            description = self._plain_text(extmetadata.get("ImageDescription", {}).get("value", ""))
            source_url = str(page.get("canonicalurl") or "")
            if not source_url:
                page_id = page.get("pageid")
                source_url = f"https://commons.wikimedia.org/?curid={page_id}" if page_id else ""
            if not source_url:
                continue

            results.append(
                {
                    "page_id": str(page.get("pageid") or ""),
                    "title": title,
                    "artist": artist,
                    "credit": credit,
                    "description": description,
                    "media_url": media_url,
                    "source_url": source_url,
                    "licence": licence,
                    "license_url": license_url,
                    "rights_status": rights_status,
                    "mime": mime,
                    "width": width,
                    "height": height,
                }
            )
        return results

    def _search_videos(self, query: str, limit: int = 6) -> list[dict[str, Any]]:
        """Search Commons for downloadable WebM footage with explicit reuse metadata."""
        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"filetype:video {query}",
            "gsrnamespace": 6,
            "gsrlimit": min(max(limit, 1), 8),
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size|mime",
            "format": "json",
            "formatversion": 2,
        }
        response = self.session.get(self.API_URL, params=params, timeout=(5, 20))
        response.raise_for_status()
        payload = response.json()
        pages = payload.get("query", {}).get("pages", [])
        if isinstance(pages, dict):
            pages = list(pages.values())

        results: list[dict[str, Any]] = []
        for page in pages:
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = str(info.get("mime") or "").lower()
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            size = int(info.get("size") or 0)
            # Keep the first implementation to WebM video: it is broadly supported by FFmpeg.
            if mime != "video/webm" or width < 640 or height < 360:
                continue
            if size <= 0 or size > self.MAX_VIDEO_BYTES:
                continue
            media_url = str(info.get("url") or "")
            if not media_url.startswith("https://upload.wikimedia.org/"):
                continue

            extmetadata = info.get("extmetadata") or {}
            eligible, licence, license_url, rights_status = self._licence_decision(extmetadata)
            if not eligible or rights_status is None:
                continue
            title = self._plain_text(page.get("title") or "").removeprefix("File:")
            artist = self._plain_text(extmetadata.get("Artist", {}).get("value", ""))
            credit = self._plain_text(extmetadata.get("Credit", {}).get("value", ""))
            description = self._plain_text(extmetadata.get("ImageDescription", {}).get("value", ""))
            source_url = str(page.get("canonicalurl") or "")
            if not source_url and page.get("pageid"):
                source_url = f"https://commons.wikimedia.org/?curid={page['pageid']}"
            if not title or not source_url:
                continue
            results.append({
                "page_id": str(page.get("pageid") or ""),
                "title": title,
                "artist": artist,
                "credit": credit,
                "description": description,
                "media_url": media_url,
                "source_url": source_url,
                "licence": licence,
                "license_url": license_url,
                "rights_status": rights_status,
                "mime": mime,
                "width": width,
                "height": height,
                "size": size,
            })
        return results

    def _download_video(self, project_id: str, scene_id: str, result: dict[str, Any]) -> Path:
        """Download and decode-check one rights-eligible WebM source clip."""
        identity = hashlib.sha256(
            f"{result['source_url']}|{result['licence']}".encode("utf-8")
        ).hexdigest()[:12]
        path = self.media_dir / f"{scene_id}_{identity}.webm"
        if path.is_file() and path.stat().st_size > 1000:
            return path

        response = self.session.get(result["media_url"], timeout=(5, 30), stream=True)
        response.raise_for_status()
        content_length = int(response.headers.get("Content-Length") or result.get("size") or 0)
        if content_length > self.MAX_VIDEO_BYTES:
            raise ValueError("Wikimedia video exceeds the 80 MB project media limit.")
        payload = bytearray()
        for chunk in response.iter_content(chunk_size=256 * 1024):
            if not chunk:
                continue
            payload.extend(chunk)
            if len(payload) > self.MAX_VIDEO_BYTES:
                raise ValueError("Wikimedia video exceeded the 80 MB download limit.")
        if not payload:
            raise ValueError("Wikimedia Commons returned an empty video.")
        temp = path.with_suffix(".webm.tmp")
        temp.write_bytes(bytes(payload))
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            temp.unlink(missing_ok=True)
            raise RuntimeError("FFmpeg is required to validate and process archival video.")
        try:
            subprocess.run(
                [ffmpeg, "-v", "error", "-i", str(temp), "-t", "0.5", "-f", "null", "-"],
                check=True,
                capture_output=True,
                text=True,
                timeout=45,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            temp.unlink(missing_ok=True)
            raise ValueError("Wikimedia WebM file failed the FFmpeg decode check.") from exc
        temp.replace(path)

        self.rights_ledger.register_asset(
            project_id=project_id,
            asset_type="commons_archival_video",
            file_path=path,
            creator=result["artist"] or result["credit"] or "Wikimedia Commons contributor",
            licence=result["licence"],
            rights_status=result["rights_status"],
            origin_url=result["source_url"],
            attribution=(
                f"{result['artist'] or result['credit'] or 'Creator not listed'}; "
                f"{result['licence']}; {result['source_url']}"
            ),
        )
        sidecar = {
            key: (value.value if isinstance(value, RightsStatus) else value)
            for key, value in result.items()
        }
        sidecar["local_path"] = str(path)
        path.with_suffix(".webm.json").write_text(
            json.dumps(sidecar, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return path

    def compose_documentary_video(
        self,
        project_id: str,
        scene: SceneSpec,
        source_path: Path,
        provenance: dict[str, Any],
        duration_sec: float,
    ) -> Path:
        """Burn an attributable lower-third into an archival clip and create a muted MP4."""
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("FFmpeg is required to compose licensed archival video.")
        if duration_sec <= 0:
            raise ValueError("Archival video scene duration must be positive.")

        f_kicker = FontManager.get_font(22, bold=True)
        f_title = FontManager.get_font(42, bold=True)
        f_meta = FontManager.get_font(17, bold=False)
        overlay = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        draw.rectangle([0, 760, 1920, 1080], fill=(4, 10, 20, 185))
        draw.rectangle([0, 760, 1920, 768], fill=ColorPalette.ACCENT_GOLD)
        draw.text((100, 800), "ARCHIVAL FOOTAGE  |  WIKIMEDIA COMMONS", fill=ColorPalette.ACCENT_GOLD, font=f_kicker)
        title_lines = textwrap.wrap(scene.section_title.strip(), width=76) or [scene.section_title.strip()]
        if len(title_lines) > 2 or any(draw.textlength(line, font=f_title) > 1710 for line in title_lines):
            raise ValueError("Archival video lower-third title exceeds the safe layout.")
        for index, line in enumerate(title_lines):
            draw.text((100, 842 + index * 48), line, fill=(248, 250, 252), font=f_title)

        artist = provenance.get("artist") or provenance.get("credit") or "Creator not listed"
        credit = f"Video: {artist}  |  {provenance.get('licence')}  |  See asset_rights.json for source link"
        draw.text((100, 1000), credit[:170], fill=(226, 232, 240), font=f_meta)

        identity = hashlib.sha256(
            f"{scene.scene_id}|{source_path}|{duration_sec}|{provenance.get('source_url')}".encode("utf-8")
        ).hexdigest()[:12]
        overlay_path = self.composed_dir / f"{scene.scene_id}_video_credit_{identity}.png"
        overlay.save(overlay_path, format="PNG")
        output = self.composed_dir / f"{scene.scene_id}_commons_video_{identity}.mp4"
        if output.is_file() and output.stat().st_size > 10000:
            return output

        graph = (
            "[0:v]scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,"
            "crop=1920:1080,setsar=1[base];"
            "[1:v]format=rgba[credit];"
            "[base][credit]overlay=0:0:shortest=1,format=yuv420p[v]"
        )
        command = [
            ffmpeg, "-y",
            "-stream_loop", "-1", "-i", str(source_path),
            "-loop", "1", "-i", str(overlay_path),
            "-filter_complex", graph,
            "-map", "[v]",
            "-t", f"{duration_sec:.3f}",
            "-r", "24",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "22",
            "-an",
            "-movflags", "+faststart",
            str(output),
        ]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True, timeout=300)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            output.unlink(missing_ok=True)
            raise RuntimeError("FFmpeg could not compose the licensed archival clip.") from exc
        if not output.is_file() or output.stat().st_size <= 10000:
            raise RuntimeError("FFmpeg did not produce a valid archival B-roll MP4.")

        self.rights_ledger.register_asset(
            project_id=project_id,
            asset_type="documentary_archival_video_composite",
            file_path=output,
            creator="Aevora Studio documentary video composer",
            licence=str(provenance.get("licence") or "Unknown"),
            rights_status=provenance.get("rights_status", RightsStatus.UNVERIFIED),
            origin_url=str(provenance.get("source_url") or ""),
            attribution=(
                f"Edited archival footage: {provenance.get('title')}; {artist}; "
                f"{provenance.get('licence')}; {provenance.get('source_url')}"
            ),
        )
        return output

    def _download(self, project_id: str, scene_id: str, result: dict[str, Any]) -> Path:
        suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[result["mime"]]
        identity = hashlib.sha256(
            f"{result['source_url']}|{result['licence']}".encode("utf-8")
        ).hexdigest()[:12]
        path = self.media_dir / f"{scene_id}_{identity}{suffix}"
        if path.is_file() and path.stat().st_size > 1000:
            return path

        response = self.session.get(result["media_url"], timeout=(5, 25), stream=True)
        response.raise_for_status()
        content_length = int(response.headers.get("Content-Length") or 0)
        if content_length > self.MAX_DOWNLOAD_BYTES:
            raise ValueError("Wikimedia thumbnail exceeds the 20 MB media limit.")
        payload = bytearray()
        for chunk in response.iter_content(chunk_size=128 * 1024):
            if not chunk:
                continue
            payload.extend(chunk)
            if len(payload) > self.MAX_DOWNLOAD_BYTES:
                raise ValueError("Wikimedia thumbnail exceeded the 20 MB download limit.")
        if not payload:
            raise ValueError("Wikimedia Commons returned an empty image.")
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_bytes(bytes(payload))
        try:
            with Image.open(temp) as image:
                image.verify()
        except Exception:
            temp.unlink(missing_ok=True)
            raise ValueError("Wikimedia Commons result is not a decodable still image.")
        temp.replace(path)

        attribution = (
            f"{result['artist'] or result['credit'] or 'Creator not listed'}; "
            f"{result['licence']}; {result['source_url']}"
        )
        self.rights_ledger.register_asset(
            project_id=project_id,
            asset_type="commons_archival_visual",
            file_path=path,
            creator=result["artist"] or result["credit"] or "Wikimedia Commons contributor",
            licence=result["licence"],
            rights_status=result["rights_status"],
            origin_url=result["source_url"],
            attribution=attribution,
        )
        sidecar = {
            key: (value.value if isinstance(value, RightsStatus) else value)
            for key, value in result.items()
        }
        sidecar["local_path"] = str(path)
        path.with_suffix(path.suffix + ".json").write_text(
            json.dumps(sidecar, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return path

    def compose_documentary_frame(
        self,
        project_id: str,
        scene: SceneSpec,
        source_path: Path,
        provenance: dict[str, Any],
    ) -> Path:
        """Create an editorial B-roll frame with lower-third and visible image credit."""
        with Image.open(source_path) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
            canvas = ImageOps.fit(image, (1920, 1080), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))

        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        draw_overlay = ImageDraw.Draw(overlay)
        for y in range(780, 1080):
            alpha = int(205 * ((y - 780) / 300))
            draw_overlay.line((0, y, 1920, y), fill=(4, 10, 20, alpha), width=1)
        canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay)
        draw = ImageDraw.Draw(canvas)
        f_kicker = FontManager.get_font(22, bold=True)
        f_title = FontManager.get_font(44, bold=True)
        f_meta = FontManager.get_font(17, bold=False)

        draw.rectangle([0, 0, 1920, 8], fill=ColorPalette.ACCENT_GOLD)
        draw.text((100, 820), "ARCHIVAL VISUAL  |  WIKIMEDIA COMMONS", fill=ColorPalette.ACCENT_GOLD, font=f_kicker)
        title = scene.section_title.strip()
        title_lines = textwrap.wrap(title, width=72) or [title]
        if len(title_lines) > 2 or any(draw.textlength(line, font=f_title) > 1710 for line in title_lines):
            raise ValueError("B-roll lower-third title does not fit; shorten the authored scene title.")
        for line_index, line in enumerate(title_lines):
            draw.text((100, 860 + line_index * 48), line, fill=(248, 250, 252), font=f_title)

        credit = (
            f"Image: {provenance.get('artist') or provenance.get('credit') or 'Creator not listed'}"
            f"  |  {provenance.get('licence')}"
        )
        if draw.textlength(credit, font=f_meta) > 1710:
            credit = f"Image licence: {provenance.get('licence')}  |  See project asset_rights.json for full credit"
        draw.text((100, 1004), credit, fill=(226, 232, 240), font=f_meta)

        identity = hashlib.sha256(
            f"{scene.scene_id}|{source_path}|{scene.section_title}".encode("utf-8")
        ).hexdigest()[:12]
        output = self.composed_dir / f"{scene.scene_id}_commons_{identity}.jpg"
        canvas.convert("RGB").save(output, format="JPEG", quality=94, optimize=True)
        self.rights_ledger.register_asset(
            project_id=project_id,
            asset_type="documentary_broll_composite",
            file_path=output,
            creator="Aevora Studio documentary media composer",
            licence=str(provenance.get("licence") or "Unknown"),
            rights_status=provenance.get("rights_status", RightsStatus.UNVERIFIED),
            origin_url=str(provenance.get("source_url") or ""),
            attribution=(
                f"Derivative B-roll frame of {provenance.get('title')}; "
                f"{provenance.get('artist') or provenance.get('credit')}; "
                f"{provenance.get('licence')}; {provenance.get('source_url')}"
            ),
        )
        return output

    def research_scene(
        self,
        project_id: str,
        scene: SceneSpec,
        query: str,
    ) -> dict[str, Any]:
        """Find, licence-check and compose one archival still for a storyboard scene."""
        normalized_query = " ".join(query.split())
        if len(normalized_query) < 4:
            return {"status": "SKIPPED_INVALID_QUERY", "asset_path": None}
        failures: list[str] = []
        query_tokens = self._query_tokens(normalized_query)
        # Prefer real moving footage when a sufficiently relevant, rights-eligible Commons clip exists.
        try:
            video_candidates = self._search_videos(normalized_query, limit=6)
            video_candidates.sort(
                key=lambda item: (
                    len(query_tokens & self._query_tokens(item["title"])),
                    min(item["width"] * item["height"], 20_000_000),
                ),
                reverse=True,
            )
            for candidate in video_candidates[:3]:
                overlap = len(query_tokens & self._query_tokens(candidate["title"]))
                if query_tokens and overlap == 0:
                    continue
                try:
                    source_path = self._download_video(project_id, scene.scene_id, candidate)
                    output = self.compose_documentary_video(
                        project_id, scene, source_path, candidate,
                        duration_sec=min(24.0, max(4.0, float(scene.estimated_duration_sec))),
                    )
                    return {
                        "status": "ARCHIVAL_VISUAL_READY",
                        "asset_path": str(output),
                        "source_path": str(source_path),
                        "visual_kind": (
                            "ARCHAEOLOGICAL_BROLL"
                            if str(scene.metadata.get("visual_type", "")).upper() == "ARCHAEOLOGICAL_BROLL"
                            else "ARCHIVAL_BROLL"
                        ),
                        "media_kind": "VIDEO",
                        "provenance": {
                            "title": candidate["title"],
                            "artist": candidate["artist"],
                            "licence": candidate["licence"],
                            "license_url": candidate["license_url"],
                            "source_url": candidate["source_url"],
                            "description": candidate["description"],
                            "rights_status": candidate["rights_status"].value,
                        },
                    }
                except Exception as exc:
                    failures.append(f"{candidate.get('title', 'unknown')}: {type(exc).__name__}")
        except Exception as exc:
            failures.append(f"video search: {type(exc).__name__}")

        try:
            candidates = self._search(normalized_query, limit=8)
        except Exception as exc:
            return {
                "status": "SEARCH_ERROR",
                "error": f"{type(exc).__name__}: {str(exc)[:240]}",
                "asset_path": None,
            }
        candidates.sort(
            key=lambda item: (
                len(query_tokens & self._query_tokens(item["title"])),
                min(item["width"] * item["height"], 20_000_000),
            ),
            reverse=True,
        )
        for candidate in candidates[:4]:
            try:
                source_path = self._download(project_id, scene.scene_id, candidate)
                output = self.compose_documentary_frame(project_id, scene, source_path, candidate)
                return {
                    "status": "ARCHIVAL_VISUAL_READY",
                    "asset_path": str(output),
                    "source_path": str(source_path),
                    "visual_kind": (
                        "ARCHAEOLOGICAL_BROLL"
                        if str(scene.metadata.get("visual_type", "")).upper() == "ARCHAEOLOGICAL_BROLL"
                        else "ARCHIVAL_BROLL"
                    ),
                    "media_kind": "STILL_IMAGE",
                    "provenance": {
                        "title": candidate["title"],
                        "artist": candidate["artist"],
                        "licence": candidate["licence"],
                        "license_url": candidate["license_url"],
                        "source_url": candidate["source_url"],
                        "description": candidate["description"],
                        "rights_status": candidate["rights_status"].value,
                    },
                }
            except Exception as exc:
                failures.append(f"{candidate.get('title', 'unknown')}: {type(exc).__name__}")
        return {
            "status": "NO_ELIGIBLE_MEDIA",
            "candidate_count": len(candidates),
            "failures": failures,
            "asset_path": None,
        }
