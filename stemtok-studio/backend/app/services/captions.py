"""Script/caption generation.

Two modes:

1. **Template** (default, fully free, no network): captions are produced from
   the analysis numbers using simple templates and light randomness.
2. **Local AI** (optional, opt-in): if ``STEMTOK_USE_AI=1`` and a local Ollama
   server is running a small **Gemma** model, captions are written by that
   model. This stays 100% local and free — no cloud, no API keys, no paid
   services. Off by default; see the README "Local AI captions" section.

Each caption is timed so the renderer can show it as a subtitle.
"""
from __future__ import annotations

import json
import os
import random
import urllib.error
import urllib.request
from typing import Any

# Local Ollama defaults. Override with env vars.
OLLAMA_URL = os.environ.get("STEMTOK_OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("STEMTOK_OLLAMA_MODEL", "gemma2:2b")


def _fmt_time(seconds: float) -> str:
    m, s = divmod(int(round(seconds)), 60)
    return f"{m}:{s:02d}"


def _loudest_stem_moment(analysis: dict[str, Any]) -> float:
    """Pick a timestamp where the track is energetic (first 'drop'/'chorus')."""
    for sec in analysis.get("sections", []):
        if sec["label"] in ("drop", "chorus"):
            return float(sec["start"])
    beats = analysis.get("beats", [])
    return float(beats[len(beats) // 2]) if beats else 0.0


def generate_script(analysis: dict[str, Any], stems: list[str], title: str = "") -> list[dict[str, Any]]:
    """Return a list of {start, end, text} caption cues spanning the clip.

    The list is ordered and non-overlapping; the renderer clamps these to the
    selected clip window.
    """
    rng = random.Random(int(analysis.get("duration", 0) * 1000) + len(stems))
    bpm = analysis.get("bpm", 0)
    key = analysis.get("key", "unknown")
    duration = analysis.get("duration", 0) or 1.0

    drum_moment = _loudest_stem_moment(analysis)

    pool: list[str] = []

    # Pull in any public info found about the track.
    ti = analysis.get("track_info") or {}
    mb = ti.get("musicbrainz") or {}
    if mb.get("artist") and mb.get("title"):
        pool.append(f"{mb['title']} — {mb['artist']}.")
    if mb.get("date"):
        pool.append(f"Released {str(mb['date'])[:4]}.")
    if mb.get("tags"):
        pool.append(f"Genre vibes: {', '.join(mb['tags'][:3])}.")
    if "drums" in stems:
        pool.append(f"The drums hit hardest around {_fmt_time(drum_moment)}.")
    if "bass" in stems:
        pool.append("The bass enters after the intro and fills the low end.")
    if "vocals" in stems:
        pool.append("Vocals sit clearly above the instrumental stem.")
    if "other" in stems:
        pool.append("The melody and synths carry the 'other' stem.")
    if bpm:
        pool.append(f"Locked in at {round(bpm)} BPM.")
    if key and key != "unknown":
        pool.append(f"Estimated key: {key}.")
    pool.append("Each stem isolated and visualized below.")
    pool.append("Watch the waveform react to every beat.")

    rng.shuffle(pool)

    # Build evenly spaced cues across the clip; renderer re-times to the window.
    # Note: the title is rendered separately by the video renderer, so it is NOT
    # added as a caption here (avoids showing the title twice).
    n = min(len(pool), 6)
    cues: list[dict[str, Any]] = []
    slot = max(3.0, duration / max(n, 1))
    t = 0.0
    for i in range(n):
        cues.append({"start": round(t, 2), "end": round(t + slot * 0.9, 2), "text": pool[i]})
        t += slot
    return cues


def ai_available() -> bool:
    """True only if the user opted in AND a local Ollama server is reachable.

    Everything stays local — no cloud, no API keys, no paid services. We never
    make a network call to anything other than the user's own Ollama instance.
    """
    if os.environ.get("STEMTOK_USE_AI", "0") not in ("1", "true", "True"):
        return False
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/tags")
        with urllib.request.urlopen(req, timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def ollama_generate(prompt: str, timeout: float = 90.0, temperature: float = 0.7) -> str | None:
    """Call the local Gemma model via Ollama. Returns the raw text or None.

    Shared by the caption generator and the AI director. Purely local — the
    only network call is to the user's own Ollama server.
    """
    payload = json.dumps(
        {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature},
        }
    ).encode("utf-8")
    try:
        req = urllib.request.Request(
            f"{OLLAMA_URL}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return (data.get("response") or "").strip() or None
    except Exception:
        return None


def extract_json(text: str) -> Any:
    """Best-effort: pull the first JSON object/array out of a model response."""
    for open_c, close_c in (("{", "}"), ("[", "]")):
        start, end = text.find(open_c), text.rfind(close_c)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                continue
    return None


def generate_script_ai(analysis: dict[str, Any], stems: list[str], title: str = "") -> list[dict[str, Any]]:
    """Generate captions with a local Gemma model via Ollama.

    Falls back to the template generator on any error (server down, model not
    pulled, bad JSON). The model is asked for a strict JSON array of short
    caption strings grounded in the real analysis numbers.
    """
    facts = {
        "title": title or "(untitled)",
        "bpm": analysis.get("bpm"),
        "key": analysis.get("key"),
        "duration_sec": analysis.get("duration"),
        "stems_shown": stems,
        "sections": analysis.get("sections", [])[:6],
        "descriptors": analysis.get("descriptors", {}),
        "band_energy": analysis.get("band_energy", {}),
    }
    prompt = (
        "You are writing punchy on-screen captions for a TikTok-style music "
        "stem-analysis video. Use ONLY the facts provided; do not invent lyrics "
        "or artist names. Respond with STRICT JSON only: an array of 4 to 6 "
        "short strings (max ~60 characters each), each one caption line. "
        "No markdown, no commentary.\n\n"
        f"Facts:\n{json.dumps(facts, indent=2)}"
    )
    text = ollama_generate(prompt, temperature=0.8)
    try:
        if not text:
            raise ValueError("no AI response")
        parsed = extract_json(text)
        lines = [str(x).strip() for x in (parsed or []) if str(x).strip()][:6]
        if not lines:
            raise ValueError("empty AI caption list")
    except Exception:
        return generate_script(analysis, stems, title)

    cues: list[dict[str, Any]] = []
    duration = analysis.get("duration", 0) or 1.0
    slot = max(3.0, duration / max(len(lines), 1))
    t = 0.0
    for line in lines:
        cues.append({"start": round(t, 2), "end": round(t + slot * 0.9, 2), "text": line})
        t += slot
    return cues


def captions_for_window(
    analysis: dict[str, Any],
    stems: list[str],
    title: str,
    start: float,
    length: float,
) -> list[dict[str, Any]]:
    """Generate captions then re-time them to fit the [start, start+length] clip."""
    if ai_available():
        script = generate_script_ai(analysis, stems, title)
    else:
        script = generate_script(analysis, stems, title)
    end = start + length
    window: list[dict[str, Any]] = []
    # Distribute captions evenly across the actual clip so they always show.
    visible = [c for c in script] or []
    if not visible:
        return []
    slot = length / len(visible)
    for i, cue in enumerate(visible):
        cstart = round(i * slot, 2)
        cend = round(min(length, cstart + slot * 0.92), 2)
        window.append({"start": cstart, "end": cend, "text": cue["text"]})
    return window
