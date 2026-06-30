"""AI director: turn the (deterministic) analysis into a concrete edit plan.

Design goals — accurate, good, and free:

* **Accurate** — every timing decision (clip window, caption timing, which
  section is the "hook") is derived from the real librosa analysis. The AI is
  never allowed to invent timestamps; it only picks *creative* options (style,
  title wording, caption text) and those are validated against a fixed set.
* **Good** — when a local Gemma model is available (via Ollama) it refines the
  plan: a punchy title, section-aware caption lines, a style judgement and a
  short human-readable explanation of the track.
* **Free / local** — the only model is a local Gemma via Ollama. With no model
  available, a deterministic heuristic planner produces a solid plan offline.

The output ``EditPlan`` is a plain dict the render pipeline consumes; it is also
returned to the UI so a user can review/tweak the AI's decisions before
rendering ("AI in the loop at every step").
"""
from __future__ import annotations

from typing import Any

from app.services import captions as captions_svc

STYLES = ("dark_neon", "clean_minimal", "analyzer_grid")
ALL_STEMS = ("vocals", "drums", "bass", "other")

# Genre keyword → style affinity (from web-lookup tags, when present).
_ELECTRONIC = {"edm", "house", "techno", "trance", "dubstep", "electronic",
               "hyperpop", "drum and bass", "dnb", "bass", "synthwave", "electro"}
_ORGANIC = {"acoustic", "folk", "classical", "jazz", "ambient", "piano",
            "singer-songwriter", "lo-fi", "lofi", "soul", "blues"}


def _fmt_clock(seconds: float) -> str:
    m, s = divmod(int(round(seconds)), 60)
    return f"{m}:{s:02d}"


def _hook_start(analysis: dict[str, Any]) -> float:
    """Pick the most compelling place to start the clip (the 'hook').

    Preference: first drop/chorus section start → the loudest point of the
    energy curve → 0. All values come from the real analysis.
    """
    for sec in analysis.get("sections", []):
        if sec.get("label") in ("drop", "chorus"):
            return float(sec["start"])
    curve = analysis.get("energy_curve") or []
    duration = float(analysis.get("duration") or 0)
    if curve and duration:
        peak_idx = max(range(len(curve)), key=lambda i: curve[i])
        # Back up a beat or two so the hook isn't cut off.
        return max(0.0, (peak_idx / len(curve)) * duration - 2.0)
    return 0.0


def _choose_style(analysis: dict[str, Any], tags: list[str]) -> tuple[str, list[str]]:
    notes: list[str] = []
    tagset = {t.lower() for t in tags}
    if tagset & _ELECTRONIC:
        notes.append(f"Genre tags {sorted(tagset & _ELECTRONIC)} → energetic analyzer style.")
        return "analyzer_grid", notes
    if tagset & _ORGANIC:
        notes.append(f"Genre tags {sorted(tagset & _ORGANIC)} → clean minimal style.")
        return "clean_minimal", notes

    energy = float((analysis.get("descriptors") or {}).get("energy") or 0.5)
    if energy >= 0.6:
        notes.append(f"High energy ({energy:.2f}) → dark neon.")
        return "dark_neon", notes
    if energy <= 0.3:
        notes.append(f"Low energy ({energy:.2f}) → clean minimal.")
        return "clean_minimal", notes
    notes.append(f"Balanced energy ({energy:.2f}) → dark neon.")
    return "dark_neon", notes


def _section_captions(analysis: dict[str, Any], start: float, length: float,
                      stems: list[str]) -> list[dict[str, Any]]:
    """Build caption cues anchored to real section boundaries, in clip-relative
    time. Text is templated and grounded in the numbers."""
    bpm = analysis.get("bpm")
    key = analysis.get("key")
    end = start + length
    cues: list[dict[str, Any]] = []

    label_text = {
        "intro": "Intro sets the scene.",
        "verse": f"Verse rides at {round(bpm)} BPM." if bpm else "The verse settles in.",
        "chorus": "Chorus — full energy.",
        "drop": "The drop hits.",
        "breakdown": "Breakdown strips it back.",
        "outro": "Outro fades out.",
        "full": "The full mix, broken down.",
    }

    for sec in analysis.get("sections", []):
        s, e = float(sec["start"]), float(sec["end"])
        if e <= start or s >= end:
            continue
        rel = max(0.0, s - start)
        if rel >= length:
            continue
        text = label_text.get(sec.get("label"), "")
        if sec.get("label") in ("drop", "chorus"):
            # Only cite a timestamp when the section starts later in the clip.
            text = (f"Straight into the {sec['label']}."
                    if rel < 1.0 else f"The {sec['label']} hits at {_fmt_clock(s)}.")
        if text:
            cues.append({"start": round(rel, 2), "end": round(min(length, rel + 3.5), 2),
                         "text": text})

    # Always include a couple of stem/analysis facts so it's informative.
    extra = []
    if key and key != "unknown":
        extra.append(f"Key: {key}.")
    if "bass" in stems:
        extra.append("Bass fills the low end.")
    if "vocals" in stems:
        extra.append("Vocals sit above the mix.")

    # Interleave extras into any gaps.
    t = 1.0
    for text in extra:
        if len(cues) >= 6:
            break
        cues.append({"start": round(t, 2), "end": round(t + 3.0, 2), "text": text})
        t += length / 4

    return _dedupe_cues(cues, length)[:6]


def _dedupe_cues(cues: list[dict[str, Any]], length: float,
                 gap: float = 0.3, dur: float = 3.2) -> list[dict[str, Any]]:
    """Sort cues and push later ones so none overlap on screen; drop any that
    no longer fit inside the clip."""
    out: list[dict[str, Any]] = []
    last_end = -1.0
    for cue in sorted(cues, key=lambda c: c["start"]):
        start = max(cue["start"], last_end + gap)
        if start >= length:
            break
        end = min(length, start + dur)
        out.append({"start": round(start, 2), "end": round(end, 2), "text": cue["text"]})
        last_end = end
    return out


def heuristic_plan(analysis: dict[str, Any], track_info: dict[str, Any],
                   clip_length: int) -> dict[str, Any]:
    """Deterministic, always-available edit plan."""
    duration = float(analysis.get("duration") or 0)
    length = float(min(clip_length, duration)) if duration else float(clip_length)

    mb = track_info.get("musicbrainz") or {}
    tags = list(mb.get("tags") or [])
    style, style_notes = _choose_style(analysis, tags)

    start = _hook_start(analysis)
    if duration:
        start = max(0.0, min(start, max(0.0, duration - length)))

    descriptors = analysis.get("descriptors") or {}
    energy = float(descriptors.get("energy") or 0.5)
    danceable = float(descriptors.get("danceability") or 0.5)

    # Cycle stems for energetic/danceable tracks on clips long enough to breathe.
    audio_mode = "cycle_stems" if (energy > 0.55 and danceable > 0.5 and length >= 20) else "original"
    show_spectrum = style == "analyzer_grid" or energy > 0.65

    stems = list(ALL_STEMS)
    title = mb.get("title") or track_info.get("title") or ""

    notes = list(style_notes)
    notes.append(f"Hook starts at {_fmt_clock(start)} (from section/energy analysis).")
    notes.append(
        "Cycling through stems for a solo tour." if audio_mode == "cycle_stems"
        else "Keeping the original mix."
    )
    notes.append("Spectrum analyzer on." if show_spectrum else "3D reflection floor on.")

    captions = _section_captions(analysis, start, length, stems)

    return {
        "engine": "heuristic",
        "style": style,
        "clip_length": int(length),
        "start_time": round(start, 2),
        "stems": stems,
        "audio_mode": audio_mode,
        "show_spectrum": show_spectrum,
        "show_beat_marker": True,
        "show_progress_bar": True,
        "include_captions": True,
        "title": title,
        "captions": captions,
        "notes": notes,
        "explanation": _basic_explanation(analysis, track_info),
    }


def _basic_explanation(analysis: dict[str, Any], track_info: dict[str, Any]) -> str:
    bpm = analysis.get("bpm")
    key = analysis.get("key")
    d = analysis.get("descriptors") or {}
    secs = [s.get("label") for s in analysis.get("sections", [])]
    parts = []
    if bpm:
        parts.append(f"{round(bpm)} BPM")
    if key and key != "unknown":
        parts.append(f"in {key}")
    if d.get("mood"):
        parts.append(f"{d['mood']} feel")
    head = ", ".join(parts) if parts else "this track"
    sect = " → ".join(secs[:6]) if secs else "a single section"
    return f"A {head}. Structure: {sect}."


def _apply_ai(plan: dict[str, Any], analysis: dict[str, Any],
              track_info: dict[str, Any]) -> dict[str, Any]:
    """Ask the local Gemma model to refine the plan. Only creative fields are
    accepted, and each is validated; anything invalid keeps the heuristic value.
    """
    mb = track_info.get("musicbrainz") or {}
    facts = {
        "bpm": analysis.get("bpm"),
        "key": analysis.get("key"),
        "duration_sec": analysis.get("duration"),
        "sections": analysis.get("sections", [])[:8],
        "descriptors": analysis.get("descriptors", {}),
        "band_energy": analysis.get("band_energy", {}),
        "genre_tags": mb.get("tags", []),
        "artist": mb.get("artist"),
        "track_title": mb.get("title") or track_info.get("title"),
        "available_styles": list(STYLES),
        "heuristic_choice": {"style": plan["style"], "start_sec": plan["start_time"]},
    }
    import json as _json

    prompt = (
        "You are an expert short-form video editor. Using ONLY these analysis "
        "facts about a music track, decide how to edit a vertical TikTok-style "
        "stem-analysis video. Do NOT invent timestamps or numbers. Respond with "
        "STRICT JSON only, no markdown, with keys:\n"
        '  "style": one of ' + str(list(STYLES)) + ",\n"
        '  "title": a punchy on-screen title (<= 40 chars),\n'
        '  "captions": array of 4-6 short caption strings (<= 60 chars each),\n'
        '  "explanation": one sentence describing the track for a viewer.\n\n'
        f"Facts:\n{_json.dumps(facts, indent=2)}"
    )
    text = captions_svc.ollama_generate(prompt, temperature=0.7)
    if not text:
        return plan
    parsed = captions_svc.extract_json(text)
    if not isinstance(parsed, dict):
        return plan

    plan = dict(plan)
    plan["engine"] = "ai"

    style = parsed.get("style")
    if isinstance(style, str) and style in STYLES:
        if style != plan["style"]:
            plan["notes"] = plan["notes"] + [f"AI chose '{style}' style."]
        plan["style"] = style
        plan["show_spectrum"] = style == "analyzer_grid" or plan["show_spectrum"]

    title = parsed.get("title")
    if isinstance(title, str) and title.strip():
        plan["title"] = title.strip()[:60]

    expl = parsed.get("explanation")
    if isinstance(expl, str) and expl.strip():
        plan["explanation"] = expl.strip()

    # Re-time AI caption text onto the section-grounded slots (timing stays
    # accurate; wording comes from the model).
    ai_lines = [str(x).strip() for x in (parsed.get("captions") or []) if str(x).strip()]
    if ai_lines:
        slots = plan["captions"] or _section_captions(
            analysis, plan["start_time"], plan["clip_length"], plan["stems"]
        )
        if not slots:
            length = float(plan["clip_length"])
            slot = length / max(len(ai_lines), 1)
            slots = [{"start": round(i * slot, 2), "end": round(i * slot + slot * 0.9, 2)}
                     for i in range(len(ai_lines))]
        retimed = []
        for i, line in enumerate(ai_lines[: len(slots)]):
            s = slots[i]
            retimed.append({"start": s["start"], "end": s["end"], "text": line[:80]})
        plan["captions"] = retimed
        plan["notes"] = plan["notes"] + ["AI wrote the captions (timed to real sections)."]

    return plan


def build_plan(analysis: dict[str, Any], track_info: dict[str, Any] | None,
               clip_length: int = 30, use_ai: bool = True) -> dict[str, Any]:
    """Produce an edit plan. Always returns a valid plan; uses local Gemma when
    available and requested, otherwise the deterministic heuristic."""
    track_info = track_info or {}
    plan = heuristic_plan(analysis, track_info, clip_length)
    if use_ai and captions_svc.ai_available():
        try:
            plan = _apply_ai(plan, analysis, track_info)
        except Exception:
            pass  # never let the AI break planning
    return plan
