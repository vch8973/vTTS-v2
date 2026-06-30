"""Stem separation via Demucs.

Demucs is invoked as a subprocess (``python -m demucs ...``) which is the most
robust way to use it across versions and avoids importing heavy torch modules
into the API process. If Demucs is unavailable we fall back to a naive split so
the rest of the pipeline (analysis + render) still works for a first run/demo.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from app import config
from app.services.audio_extract import FFmpegError, _run

STEMS = ["vocals", "drums", "bass", "other"]


class StemSplitError(RuntimeError):
    pass


def _demucs_output_dir(out_root: Path, audio_stem: str) -> Path:
    """Demucs writes to ``<out>/<model>/<track-name>/``."""
    return out_root / config.DEMUCS_MODEL / audio_stem


def split_with_demucs(audio_path: Path, out_root: Path) -> dict[str, Path]:
    """Run Demucs and return a mapping of stem name -> wav path.

    Raises StemSplitError if demucs is not installed or the run fails.
    """
    out_root.mkdir(parents=True, exist_ok=True)
    args = [
        sys.executable,
        "-m",
        "demucs",
        "-n",
        config.DEMUCS_MODEL,
        "--out",
        str(out_root),
        str(audio_path),
    ]
    try:
        subprocess.run(args, check=True, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise StemSplitError(
            "Demucs is not installed. Run `pip install demucs` or see README."
        ) from exc
    except subprocess.CalledProcessError as exc:
        tail = (exc.stderr or "").strip().splitlines()[-8:]
        raise StemSplitError("Demucs failed:\n" + "\n".join(tail)) from exc

    track_dir = _demucs_output_dir(out_root, audio_path.stem)
    stems: dict[str, Path] = {}
    for stem in STEMS:
        candidate = track_dir / f"{stem}.wav"
        if candidate.exists():
            stems[stem] = candidate
    if not stems:
        raise StemSplitError(
            f"Demucs produced no stems in {track_dir}. Check the Demucs install."
        )
    return stems


def _fallback_split(audio_path: Path, out_root: Path) -> dict[str, Path]:
    """A frequency-band fallback when Demucs is unavailable.

    This is NOT real source separation. It uses FFmpeg EQ filters to make a
    rough low/mid/high split so the rest of the pipeline can be exercised on
    machines without Demucs/torch. The README makes the limitation explicit.
    """
    out_root.mkdir(parents=True, exist_ok=True)
    # (stem name, ffmpeg audio filter) — rough band-pass approximations.
    bands = {
        "bass": "lowpass=f=200",
        "drums": "highpass=f=200,lowpass=f=4000",
        "other": "highpass=f=500,lowpass=f=8000",
        "vocals": "highpass=f=300,lowpass=f=3400",
    }
    stems: dict[str, Path] = {}
    for stem, afilter in bands.items():
        out_path = out_root / f"{stem}.wav"
        args = [
            config.FFMPEG_BIN,
            "-y",
            "-i",
            str(audio_path),
            "-af",
            afilter,
            "-c:a",
            "pcm_s16le",
            str(out_path),
        ]
        try:
            _run(args)
            stems[stem] = out_path
        except FFmpegError:
            continue
    if not stems:
        raise StemSplitError("Fallback split failed; FFmpeg may be missing.")
    return stems


def separate(audio_path: Path, out_root: Path) -> tuple[dict[str, Path], bool]:
    """Separate stems. Returns (stems, used_demucs).

    Tries Demucs first; on failure falls back to the band-split so the MVP is
    runnable without a GPU/torch. The boolean lets callers/UI flag the mode.
    """
    if config.demucs_available():
        try:
            return split_with_demucs(audio_path, out_root), True
        except StemSplitError:
            pass
    return _fallback_split(audio_path, out_root), False
