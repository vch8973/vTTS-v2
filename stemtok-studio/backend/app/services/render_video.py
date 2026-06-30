"""Render a premium 9:16 (1080x1920) TikTok-style video with FFmpeg.

The look targets an "Apple keynote" feel: a slowly drifting gradient backdrop,
a neon waveform with a soft bloom/glow, a soft pulsing orb that breathes on the
beat, a glowing playhead that sweeps the clip, a thin refined progress bar, a
gentle vignette for depth, and smooth fade-in/out plus per-caption fades.

Everything is one FFmpeg filtergraph (no MoviePy) so it's fast and deterministic.
Captions, title and stem labels are burned via a generated ASS file.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app import config
from app.services.audio_extract import FFmpegError, _run
from app.services.captions import captions_for_window

WIDTH, HEIGHT = 1080, 1920
WAVE_H = 460            # height of the waveform band
WAVE_Y = 730            # top of the waveform band
MARKER_Y = 430         # centre of the pulsing orb
FPS = 30

# Per-style design tokens.
STYLES: dict[str, dict[str, Any]] = {
    "dark_neon": {
        "grad": ["0x0A0A16", "0x1B1140", "0x06121F", "0x0A0A16"],
        "grad_speed": 0.012,
        "wave": "0x00F0FF",
        "glow": 20,
        "accent": "0xFF2BD6",
        "playhead": "white@0.45",
        "orb_blend": "screen",
        "grid": "",
        "text": "FFFFFF",
        "outline": "0A0A16",
        "vignette": 0.9,
    },
    "clean_minimal": {
        "grad": ["0xFBFBF9", "0xEFEFEC", "0xFFFFFF", "0xF4F4F1"],
        "grad_speed": 0.008,
        "wave": "0x111111",
        "glow": 8,
        "accent": "0x111111",
        "playhead": "black@0.35",
        "orb_blend": None,
        "grid": "",
        "text": "151515",
        "outline": "FFFFFF",
        "vignette": 0.4,
    },
    "analyzer_grid": {
        "grad": ["0x04130A", "0x07210F", "0x02100A", "0x04130A"],
        "grad_speed": 0.01,
        "wave": "0x39FF14",
        "glow": 16,
        "accent": "0x39FF14",
        "playhead": "white@0.4",
        "orb_blend": "screen",
        "grid": "0x10401F",
        "text": "DFFFE0",
        "outline": "031008",
        "vignette": 0.8,
    },
}


def _ass_color(hex_rgb: str) -> str:
    r, g, b = hex_rgb[0:2], hex_rgb[2:4], hex_rgb[4:6]
    return f"&H00{b}{g}{r}"


def _rgb01(color: str) -> tuple[float, float, float]:
    """'0xRRGGBB' (or 'RRGGBB') -> (r, g, b) floats in 0..1, for tinting."""
    h = color.replace("0x", "").replace("#", "")
    return int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255


def _ass_escape_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def _fmt_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def build_ass(
    out_path: Path,
    title: str,
    stems: list[str],
    captions: list[dict[str, Any]],
    style: dict[str, Any],
    length: float,
    *,
    analysis: dict[str, Any] | None = None,
    track_info: dict[str, Any] | None = None,
    audio_mode: str = "original",
) -> Path:
    """ASS overlays modelled on the dominant "music-analysis" TikTok format:
    a now-playing header (title + artist), an at-a-glance stat row
    (BPM • KEY • ENERGY), stem-isolation reveal labels, and punchy
    beat-synced captions — all with smooth fades."""
    analysis = analysis or {}
    track_info = track_info or {}
    primary = _ass_color(style["text"])
    outline = _ass_color(style["outline"])
    accent = _ass_color(style["accent"].replace("0x", ""))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {WIDTH}
PlayResY: {HEIGHT}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,DejaVu Sans,90,{primary},{primary},{outline},&HB4000000,1,0,0,0,100,100,2,0,1,0,6,8,90,90,80,1
Style: Artist,DejaVu Sans,46,{accent},{accent},{outline},&HA0000000,0,1,0,0,100,100,2,0,1,0,4,8,80,80,220,1
Style: Chip,DejaVu Sans,35,{primary},{primary},{outline},&HA0000000,1,0,0,0,100,100,1,0,1,0,3,8,50,50,300,1
Style: Label,DejaVu Sans,46,{accent},{accent},{outline},&H96000000,1,0,0,0,100,100,2,0,1,0,4,8,40,40,600,1
Style: Caption,DejaVu Sans,62,{primary},{primary},{outline},&HA0000000,1,0,0,0,100,100,1,0,1,0,5,2,80,80,250,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    lines = [header]
    end = _fmt_ass_time(length)

    # --- Now-playing header: title + (optional) artist ---
    if title:
        eff = "{\\fad(650,450)\\blur4\\t(0,500,\\fscx104\\fscy104)}"
        lines.append(f"Dialogue: 0,0:00:00.00,{end},Title,,0,0,0,,{eff}{_ass_escape_text(title)}")

    mb = track_info.get("musicbrainz") or {}
    artist = mb.get("artist") or track_info.get("artist")
    if artist:
        eff = "{\\fad(800,350)}"
        lines.append(
            f"Dialogue: 0,0:00:00.00,{end},Artist,,0,0,0,,{eff}{_ass_escape_text(str(artist))}"
        )

    # --- Stat row (the "analysis hook"): BPM • KEY • ENERGY ---
    chips: list[str] = []
    bpm = analysis.get("bpm")
    if bpm:
        chips.append(f"{round(float(bpm))} BPM")
    key = analysis.get("key")
    if key and key != "unknown":
        chips.append(str(key).upper())
    mood = (analysis.get("descriptors") or {}).get("mood")
    if mood:
        chips.append(str(mood).upper())
    if chips:
        eff = "{\\fad(950,300)}"
        lines.append(
            f"Dialogue: 0,0:00:00.00,{end},Chip,,0,0,0,,{eff}"
            + _ass_escape_text("   •   ".join(chips))
        )

    # --- Stem row: static list, OR an isolation-reveal sequence in cycle mode ---
    if audio_mode == "cycle_stems" and stems:
        slot = length / len(stems)
        for i, stem in enumerate(stems):
            s0 = _fmt_ass_time(i * slot)
            s1 = _fmt_ass_time(min(length, (i + 1) * slot))
            eff = "{\\fad(250,250)\\t(0,180,\\fscx112\\fscy112)\\t(180,360,\\fscx100\\fscy100)}"
            lines.append(
                f"Dialogue: 0,{s0},{s1},Label,,0,0,0,,{eff}●  {stem.upper()}  SOLO"
            )
    elif stems:
        eff = "{\\fad(900,300)}"
        label = "   •   ".join(s.upper() for s in stems)
        lines.append(f"Dialogue: 0,0:00:00.00,{end},Label,,0,0,0,,{eff}{_ass_escape_text(label)}")

    # --- Captions with a quick beat-synced "pop" on entry ---
    for cue in captions:
        cstart = _fmt_ass_time(cue["start"])
        cend = _fmt_ass_time(min(length, cue["end"]))
        eff = "{\\fad(340,340)\\blur1\\t(0,150,\\fscx110\\fscy110)\\t(150,320,\\fscx100\\fscy100)}"
        lines.append(
            f"Dialogue: 0,{cstart},{cend},Caption,,0,0,0,,{eff}{_ass_escape_text(cue['text'])}"
        )

    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def _escape_filter_path(p: Path) -> str:
    s = str(p).replace("\\", "/").replace(":", "\\:")
    return s


def _prepare_audio(
    project_dir: Path,
    original_audio: Path,
    stem_paths: dict[str, Path],
    stems: list[str],
    audio_mode: str,
    start: float,
    length: float,
) -> Path:
    out = project_dir / "render_audio.wav"
    if audio_mode == "cycle_stems" and stems:
        available = [s for s in stems if s in stem_paths]
        if available:
            slice_len = length / len(available)
            filt, parts = [], []
            for i, stem in enumerate(available):
                seg_start = start + i * slice_len
                filt.append(
                    f"[{i}:a]atrim=start={seg_start}:duration={slice_len},"
                    f"asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.12,"
                    f"afade=t=out:st={max(0, slice_len - 0.12)}:d=0.12[a{i}]"
                )
                parts.append(f"[a{i}]")
            args = [config.FFMPEG_BIN, "-y"]
            for stem in available:
                args += ["-i", str(stem_paths[stem])]
            concat = "".join(parts) + f"concat=n={len(available)}:v=0:a=1[out]"
            args += ["-filter_complex", ";".join(filt) + ";" + concat,
                     "-map", "[out]", "-c:a", "pcm_s16le", str(out)]
            _run(args)
            return out

    args = [config.FFMPEG_BIN, "-y", "-ss", str(start), "-t", str(length),
            "-i", str(original_audio), "-c:a", "pcm_s16le", str(out)]
    _run(args)
    return out


def _build_filtergraph(style: dict[str, Any], length: float, bpm: float, ass_path: Path,
                       show_progress_bar: bool, show_beat_marker: bool,
                       show_spectrum: bool = False) -> str:
    grad = style["grad"]
    grad_args = ":".join(f"c{i}={c}" for i, c in enumerate(grad))
    parts: list[str] = []

    # --- 1. Drifting gradient backdrop (Apple-style soft motion) ---
    parts.append(
        f"gradients=s={WIDTH}x{HEIGHT}:{grad_args}:nb_colors={len(grad)}:"
        f"x0=120:y0=120:x1={WIDTH-120}:y1={HEIGHT-120}:"
        f"speed={style['grad_speed']}:d={length}:r={FPS},format=rgba[bg0]"
    )
    last = "bg0"

    # Optional analyzer grid.
    if style.get("grid"):
        g = style["grid"]
        grid_ops = []
        for gx in range(0, WIDTH + 1, 135):
            grid_ops.append(f"drawbox=x={gx}:y=0:w=2:h={HEIGHT}:color={g}@0.5:t=fill")
        for gy in range(0, HEIGHT + 1, 135):
            grid_ops.append(f"drawbox=x=0:y={gy}:w={WIDTH}:h=2:color={g}@0.5:t=fill")
        parts.append(f"[{last}]" + ",".join(grid_ops) + "[bgg]")
        last = "bgg"

    # --- 2. Bloomed waveform. With a perspective reflection "floor" for 3D depth,
    #        or — in spectrum mode — a frequency analyzer band below it (the most
    #        iconic music-visualizer element). ---
    if show_spectrum:
        # No reflection; just core + glow.
        parts.append(
            f"[0:a]aformat=channel_layouts=stereo,showwaves=s={WIDTH}x{WAVE_H}:"
            f"mode=cline:rate={FPS}:colors={style['wave']},format=rgba,split=2[wsharp][wb]"
        )
        parts.append(f"[wb]gblur=sigma={style['glow']}[wglow]")
        parts.append(f"[{last}][wglow]overlay=0:{WAVE_Y}:format=auto[c1]")
        parts.append(f"[c1][wsharp]overlay=0:{WAVE_Y}:format=auto[c2]")
        last = "c2"
    else:
        parts.append(
            f"[0:a]aformat=channel_layouts=stereo,showwaves=s={WIDTH}x{WAVE_H}:"
            f"mode=cline:rate={FPS}:colors={style['wave']},format=rgba,split=3[wsharp][wb][wr]"
        )
        parts.append(f"[wb]gblur=sigma={style['glow']}[wglow]")
        # 3D reflection: flip, converge the far edge with `perspective` to fake a
        # receding floor, dim and soften it.
        parts.append(
            f"[wr]vflip,perspective=x0=300:y0=0:x1={WIDTH-300}:y1=0:"
            f"x2=0:y2={WAVE_H}:x3={WIDTH}:y3={WAVE_H}:interpolation=linear,"
            f"colorchannelmixer=aa=0.30,gblur=sigma=3[refl]"
        )
        refl_y = WAVE_Y + WAVE_H
        parts.append(f"[{last}][refl]overlay=0:{refl_y}:format=auto[r0]")
        parts.append(f"[r0][wglow]overlay=0:{WAVE_Y}:format=auto[c1]")
        parts.append(f"[c1][wsharp]overlay=0:{WAVE_Y}:format=auto[c2]")
        last = "c2"

    # --- 3. Glowing playhead sweeping across the clip ---
    ph = style["playhead"]
    parts.append(
        f"[{last}]drawbox=x='({WIDTH})*t/{length}-2':y={WAVE_Y-30}:w=4:h={WAVE_H+60}:"
        f"color={ph}:t=fill[c3]"
    )
    last = "c3"

    # --- 4. Glossy 3D sphere orb that breathes on the beat. Built on an opaque
    #        black layer (a pulsing accent disc + an offset white specular
    #        highlight), heavily blurred into a shaded sphere, then composited
    #        with a `screen` blend in RGB so the glow adds light without tinting
    #        the rest of the frame. (drawbox doesn't write alpha, so the
    #        overlay-with-alpha approach can't be used here.) ---
    if show_beat_marker and style.get("orb_blend"):
        sz = f"(60+95*abs(sin(PI*t*{bpm}/60)))"
        hw = f"(0.42*{sz})"  # specular highlight size
        parts.append(f"[{last}]format=gbrp[obase]")
        parts.append(
            f"color=c=black:s={WIDTH}x{HEIGHT}:r={FPS}:d={length},format=gbrp,"
            f"drawbox=x='({WIDTH}-{sz})/2':y='{MARKER_Y}-{sz}/2':w='{sz}':h='{sz}':"
            f"color={style['accent']}:t=fill,"
            f"drawbox=x='({WIDTH}-{hw})/2-0.16*{sz}':y='{MARKER_Y}-{hw}/2-0.18*{sz}':"
            f"w='{hw}':h='{hw}':color=white:t=fill,"
            f"gblur=sigma=34,format=gbrp[orb]"
        )
        parts.append(f"[obase][orb]blend=all_mode={style['orb_blend']}[c4]")
        last = "c4"

    # --- 4b. Frequency spectrum analyzer band (the iconic visualizer element).
    #         Rendered as a few chunky FFT bars, grayscaled then tinted to the
    #         wave colour, glowed and screen-blended in (black = no-op). ---
    if show_spectrum:
        cr, cg, cb = _rgb01(style["wave"])
        spec_h = 300
        spec_y = WAVE_Y + WAVE_H + 10
        tint = f"colorchannelmixer=rr={cr:.3f}:gg={cg:.3f}:bb={cb:.3f}"
        parts.append(
            f"[0:a]showfreqs=s=80x{spec_h}:mode=bar:ascale=sqrt:fscale=log:"
            f"win_size=2048:averaging=2,format=gray,scale={WIDTH}:{spec_h}:flags=neighbor,"
            f"pad={WIDTH}:{HEIGHT}:0:{spec_y}:color=black,format=gbrp,{tint},split=2[sp][spb]"
        )
        parts.append(f"[spb]gblur=sigma=14[spg]")
        parts.append(f"[{last}]format=gbrp[sbase]")
        parts.append(f"[sbase][spg]blend=all_mode=screen[sp1]")
        parts.append(f"[sp1][sp]blend=all_mode=screen[c4b]")
        last = "c4b"

    # --- 5. Thin premium progress bar (track + accent fill) ---
    if show_progress_bar:
        m = 90
        y = HEIGHT - 96
        parts.append(
            f"[{last}]drawbox=x={m}:y={y}:w={WIDTH-2*m}:h=6:color=white@0.14:t=fill,"
            f"drawbox=x={m}:y={y}:w='({WIDTH-2*m})*t/{length}':h=6:"
            f"color={style['accent']}:t=fill[c5]"
        )
        last = "c5"

    # --- 6. Captions/title/labels, vignette for depth, clip fades ---
    fade_out = max(0.0, length - 0.6)
    parts.append(
        f"[{last}]subtitles='{_escape_filter_path(ass_path)}',"
        f"vignette=PI/5:mode=backward,"
        f"fade=t=in:st=0:d=0.6,fade=t=out:st={fade_out}:d=0.6,"
        f"format=yuv420p[vout]"
    )
    return ";".join(parts)


def render(
    project_dir: Path,
    exports_dir: Path,
    project_id: str,
    original_audio: Path,
    stem_paths: dict[str, Path],
    analysis: dict[str, Any],
    *,
    clip_length: int = 30,
    start_time: float = 0.0,
    style_name: str = "dark_neon",
    stems: list[str] | None = None,
    audio_mode: str = "original",
    title: str = "",
    include_captions: bool = True,
    show_progress_bar: bool = True,
    show_beat_marker: bool = True,
    show_spectrum: bool = False,
    captions: list[dict[str, Any]] | None = None,
) -> Path:
    """Render the final MP4 and return its path under ``exports_dir``.

    ``captions`` may be supplied explicitly (e.g. from the AI director); if
    ``None`` and captions are enabled, they're generated at render time.
    """
    stems = stems or ["vocals", "drums", "bass", "other"]
    style = STYLES.get(style_name, STYLES["dark_neon"])

    duration = float(analysis.get("duration", 0) or 0)
    length = float(clip_length)
    if duration:
        start_time = max(0.0, min(start_time, max(0.0, duration - 1)))
        length = min(length, duration - start_time)
    if length <= 0:
        length = float(clip_length)

    bpm = float(analysis.get("bpm") or 0.0)
    if not (bpm and bpm > 0):
        bpm = 120.0

    clip_audio = _prepare_audio(
        project_dir, original_audio, stem_paths, stems, audio_mode, start_time, length
    )

    if not include_captions:
        captions = []
    elif captions is None:
        captions = captions_for_window(analysis, stems, title, start_time, length)
    # else: use the explicit caption cues passed in (AI director).
    ass_path = build_ass(
        project_dir / "render.ass", title, stems, captions, style, length,
        analysis=analysis, track_info=analysis.get("track_info"), audio_mode=audio_mode,
    )

    filtergraph = _build_filtergraph(
        style, length, bpm, ass_path, show_progress_bar, show_beat_marker, show_spectrum
    )

    exports_dir.mkdir(parents=True, exist_ok=True)
    out_name = f"{project_id}_{style_name}_{int(length)}s.mp4"
    out_path = exports_dir / out_name

    args = [
        config.FFMPEG_BIN, "-y",
        "-i", str(clip_audio),
        "-filter_complex", filtergraph,
        "-map", "[vout]", "-map", "0:a",
        "-t", str(length),
        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-preset", "medium", "-crf", "19",
        "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_path),
    ]
    _run(args)
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise FFmpegError("Render produced an empty MP4.")
    return out_path
