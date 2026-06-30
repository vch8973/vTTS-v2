"""Look up public information about an uploaded track.

This enriches a project with metadata about the *song the user already owns* —
it does NOT download audio and does NOT search for tracks to obtain. Sources are
free, key-less and open:

- Embedded tags (title/artist/album/genre/year) read from the file via ffprobe.
- MusicBrainz (https://musicbrainz.org) — open music metadata database.
- Wikipedia REST summary — a short human-readable description.

All network calls are best-effort with short timeouts; any failure degrades to
"no info" rather than breaking the pipeline. Everything is opt-out via
``STEMTOK_WEB_LOOKUP=0``.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

from app import config

USER_AGENT = "StemTokStudio/0.1 (local, non-commercial)"
MB_BASE = "https://musicbrainz.org/ws/2"
WIKI_BASE = "https://en.wikipedia.org/api/rest_v1/page/summary"


def web_lookup_enabled() -> bool:
    return os.environ.get("STEMTOK_WEB_LOOKUP", "1") in ("1", "true", "True")


def _get_json(url: str, timeout: float = 6.0) -> Optional[Any]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def extract_tags(media_path: Path) -> dict[str, str]:
    """Read embedded metadata tags from the source file via ffprobe."""
    import subprocess

    args = [
        config.FFPROBE_BIN,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        str(media_path),
    ]
    try:
        proc = subprocess.run(args, check=True, capture_output=True, text=True)
        data = json.loads(proc.stdout)
        tags = {k.lower(): v for k, v in (data.get("format", {}).get("tags", {}) or {}).items()}
    except Exception:
        return {}

    out: dict[str, str] = {}
    for key in ("title", "artist", "album", "album_artist", "genre", "date", "year"):
        if key in tags and tags[key]:
            out[key] = str(tags[key])
    return out


def _musicbrainz(title: str, artist: str) -> Optional[dict[str, Any]]:
    query_parts = []
    if title:
        query_parts.append(f'recording:"{title}"')
    if artist:
        query_parts.append(f'artist:"{artist}"')
    if not query_parts:
        return None
    query = urllib.parse.quote(" AND ".join(query_parts))
    url = f"{MB_BASE}/recording?query={query}&fmt=json&limit=3"
    data = _get_json(url)
    if not data or not data.get("recordings"):
        return None

    rec = data["recordings"][0]
    artists = [a.get("name") for a in rec.get("artist-credit", []) if a.get("name")]
    releases = rec.get("releases", []) or []
    first_release = releases[0] if releases else {}
    tags = sorted(
        (t.get("name") for t in rec.get("tags", []) if t.get("name")),
        key=lambda _t: 0,
    )
    return {
        "title": rec.get("title"),
        "artist": ", ".join(artists) if artists else artist,
        "release": first_release.get("title"),
        "date": rec.get("first-release-date") or first_release.get("date"),
        "length_ms": rec.get("length"),
        "tags": tags[:8],
        "score": rec.get("score"),
        "mbid": rec.get("id"),
        "source_url": f"https://musicbrainz.org/recording/{rec.get('id')}" if rec.get("id") else None,
    }


def _wikipedia(title: str, artist: str) -> Optional[dict[str, Any]]:
    # Try a few sensible page titles, most-specific first.
    candidates = []
    if title and artist:
        candidates.append(f"{title} ({artist} song)")
        candidates.append(title)
    elif title:
        candidates.append(title)
    if artist:
        candidates.append(artist)

    for cand in candidates:
        url = f"{WIKI_BASE}/{urllib.parse.quote(cand)}"
        data = _get_json(url)
        if data and data.get("type") == "standard" and data.get("extract"):
            return {
                "title": data.get("title"),
                "summary": data.get("extract"),
                "source_url": (data.get("content_urls", {}).get("desktop", {}) or {}).get("page"),
            }
    return None


def lookup_track(
    media_path: Optional[Path],
    title: Optional[str] = None,
    artist: Optional[str] = None,
) -> dict[str, Any]:
    """Gather what we can about a track. Returns a dict that's always safe to
    store, even when offline or when nothing is found."""
    tags = extract_tags(media_path) if media_path and media_path.exists() else {}

    # Resolve the best title/artist we have: explicit args > tags.
    use_title = (title or tags.get("title") or "").strip()
    use_artist = (artist or tags.get("artist") or tags.get("album_artist") or "").strip()

    info: dict[str, Any] = {
        "queried": False,
        "title": use_title or None,
        "artist": use_artist or None,
        "tags": tags,
        "musicbrainz": None,
        "wikipedia": None,
        "sources": [],
    }

    if not web_lookup_enabled():
        info["note"] = "Web lookup disabled (STEMTOK_WEB_LOOKUP=0)."
        return info
    if not (use_title or use_artist):
        info["note"] = "No title/artist found in tags. Enter them to look up info."
        return info

    info["queried"] = True
    mb = _musicbrainz(use_title, use_artist)
    if mb:
        info["musicbrainz"] = mb
        info["sources"].append("MusicBrainz")
        if mb.get("source_url"):
            pass
    wiki = _wikipedia(use_title, use_artist)
    if wiki:
        info["wikipedia"] = wiki
        info["sources"].append("Wikipedia")

    if not info["sources"]:
        info["note"] = "No public info found for this title/artist."
    return info
