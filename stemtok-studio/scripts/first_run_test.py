"""End-to-end first-run test for StemTok Studio.

Generates a short royalty-free test tone (no copyrighted audio), then runs the
full pipeline — extract → split (fallback band-split) → analyze → render — and
prints the path to the exported MP4. Uses the static-ffmpeg binaries if present.
"""
import math
import struct
import sys
import wave
from pathlib import Path

# Point the app at the static-ffmpeg binaries (no system install needed).
try:
    import static_ffmpeg.run as _sf

    _ff, _fp = _sf.get_or_fetch_platform_executables_else_raise()
    import os

    os.environ.setdefault("STEMTOK_FFMPEG", _ff)
    os.environ.setdefault("STEMTOK_FFPROBE", _fp)
except Exception:
    pass

# Don't hit the network for the smoke test.
import os
os.environ.setdefault("STEMTOK_WEB_LOOKUP", "0")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import config  # noqa: E402
from app.services import analyze as analyze_svc  # noqa: E402
from app.services import audio_extract, render_video, stem_split  # noqa: E402


def make_test_tone(path: Path, seconds: float = 12.0, sr: int = 44100) -> None:
    """Write a simple stereo WAV: a chord pad + a 2 Hz amplitude pulse to give
    'beats'. Entirely synthetic — safe to ship/test with."""
    path.parent.mkdir(parents=True, exist_ok=True)
    freqs = [220.0, 277.18, 329.63]  # A3 major-ish chord
    n = int(seconds * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            pulse = 0.5 + 0.5 * abs(math.sin(math.pi * t * 2.0))  # 2 Hz = 120 BPM feel
            s = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
            val = int(max(-1.0, min(1.0, s * pulse)) * 28000)
            frames += struct.pack("<hh", val, val)
        wf.writeframes(bytes(frames))


def main() -> int:
    work = ROOT / "projects" / "_smoketest"
    work.mkdir(parents=True, exist_ok=True)
    src = work / "source.wav"
    print("→ generating synthetic test tone…")
    make_test_tone(src)

    print(f"  ffmpeg:  {os.environ.get('STEMTOK_FFMPEG', 'ffmpeg')}")
    print(f"  ffmpeg available: {config.ffmpeg_available()}")
    print(f"  demucs available: {config.demucs_available()} (fallback used if False)")

    print("→ extracting audio…")
    wav = work / "audio.wav"
    audio_extract.extract_audio(src, wav)

    print("→ splitting stems…")
    stems, used_demucs = stem_split.separate(wav, work / "stems")
    print(f"  stems: {list(stems)}  (demucs={used_demucs})")

    print("→ analyzing…")
    analysis = analyze_svc.analyze(wav)
    analysis["stem_files"] = {k: str(v) for k, v in stems.items()}
    analysis["used_demucs"] = used_demucs
    print(f"  engine={analysis['engine']}  bpm={analysis['bpm']}  key={analysis['key']}  "
          f"sections={[s['label'] for s in analysis['sections']]}")

    print("→ rendering video…")
    out = render_video.render(
        work,
        config.EXPORTS_DIR,
        "smoketest",
        wav,
        stems,
        analysis,
        clip_length=15,
        style_name="dark_neon",
        title="StemTok Demo",
    )
    print(f"\n✅ Rendered: {out}")
    print(f"   size: {out.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
