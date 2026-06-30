"""Central configuration and path management for StemTok Studio.

All paths are resolved relative to the repository root so the app works
identically on Windows, macOS and Linux without absolute-path assumptions.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

# ---------------------------------------------------------------------------
# Directory layout
# ---------------------------------------------------------------------------
# config.py lives at  stemtok-studio/backend/app/config.py
# repo root is three levels up.
APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
ROOT_DIR = BACKEND_DIR.parent

# These can be overridden with environment variables for advanced setups.
PROJECTS_DIR = Path(os.environ.get("STEMTOK_PROJECTS_DIR", ROOT_DIR / "projects"))
EXPORTS_DIR = Path(os.environ.get("STEMTOK_EXPORTS_DIR", ROOT_DIR / "exports"))
DB_PATH = Path(os.environ.get("STEMTOK_DB_PATH", ROOT_DIR / "projects" / "stemtok.db"))

# External binaries. Allow overrides so Windows users can point at full paths.
FFMPEG_BIN = os.environ.get("STEMTOK_FFMPEG", "ffmpeg")
FFPROBE_BIN = os.environ.get("STEMTOK_FFPROBE", "ffprobe")

# Demucs model name. htdemucs is the default 4-stem model.
DEMUCS_MODEL = os.environ.get("STEMTOK_DEMUCS_MODEL", "htdemucs")

# Allowed upload extensions (audio + video).
ALLOWED_AUDIO = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus"}
ALLOWED_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
ALLOWED_EXTENSIONS = ALLOWED_AUDIO | ALLOWED_VIDEO

MAX_UPLOAD_BYTES = int(os.environ.get("STEMTOK_MAX_UPLOAD_MB", "512")) * 1024 * 1024


def ensure_dirs() -> None:
    """Create the directories the app relies on if they do not exist yet."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def which(binary: str) -> str | None:
    """Return the resolved path of a binary on PATH, or None."""
    return shutil.which(binary)


def ffmpeg_available() -> bool:
    return which(FFMPEG_BIN) is not None or os.path.isfile(FFMPEG_BIN)


def demucs_available() -> bool:
    """Best-effort check that the demucs python module is importable."""
    try:
        import importlib.util

        return importlib.util.find_spec("demucs") is not None
    except Exception:
        return False
