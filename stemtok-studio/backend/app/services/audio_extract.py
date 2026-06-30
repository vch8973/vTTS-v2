"""Audio extraction and probing helpers built on top of FFmpeg/FFprobe.

Everything here uses ``subprocess.run`` with explicit argument lists (never
``shell=True``) so user-supplied filenames cannot be interpreted as shell
commands.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from app import config


class FFmpegError(RuntimeError):
    """Raised when an ffmpeg/ffprobe invocation fails."""


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args,
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:  # binary missing
        raise FFmpegError(
            f"Could not find '{args[0]}'. Install FFmpeg and ensure it is on your PATH. "
            "See the README setup section."
        ) from exc
    except subprocess.CalledProcessError as exc:
        tail = (exc.stderr or "").strip().splitlines()[-5:]
        raise FFmpegError("FFmpeg failed:\n" + "\n".join(tail)) from exc


def probe_duration(media_path: Path) -> float:
    """Return the media duration in seconds using ffprobe."""
    args = [
        config.FFPROBE_BIN,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(media_path),
    ]
    proc = _run(args)
    try:
        data = json.loads(proc.stdout)
        return float(data["format"]["duration"])
    except (json.JSONDecodeError, KeyError, ValueError) as exc:
        raise FFmpegError(f"Could not read duration from {media_path.name}") from exc


def extract_audio(source_path: Path, out_path: Path, sample_rate: int = 44100) -> Path:
    """Extract a stereo WAV from any audio/video source.

    The WAV is the canonical input for both Demucs and librosa analysis.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    args = [
        config.FFMPEG_BIN,
        "-y",
        "-i",
        str(source_path),
        "-vn",  # drop video
        "-ac",
        "2",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        str(out_path),
    ]
    _run(args)
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise FFmpegError("Audio extraction produced an empty file.")
    return out_path
