"""Pydantic models and shared enums used across the API."""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class ProjectStatus(str, Enum):
    created = "created"
    extracting = "extracting_audio"
    splitting = "splitting_stems"
    analyzing = "analyzing"
    analyzed = "analyzed"
    rendering = "rendering"
    rendered = "rendered"
    error = "error"


class VisualStyle(str, Enum):
    dark_neon = "dark_neon"
    clean_minimal = "clean_minimal"
    analyzer_grid = "analyzer_grid"


class AudioMode(str, Enum):
    original = "original"
    cycle_stems = "cycle_stems"


STEM_NAMES = ["vocals", "drums", "bass", "other"]


class ProjectCreateResponse(BaseModel):
    id: str
    name: str
    status: ProjectStatus
    source_filename: str


class ProjectSummary(BaseModel):
    id: str
    name: str
    status: ProjectStatus
    source_filename: str
    progress: int = 0
    message: str = ""
    created_at: str
    updated_at: str
    has_analysis: bool = False
    export_count: int = 0


class ProjectDetail(ProjectSummary):
    analysis: Optional[dict[str, Any]] = None
    exports: list[str] = Field(default_factory=list)
    error: Optional[str] = None


class CaptionCue(BaseModel):
    start: float
    end: float
    text: str


class RenderRequest(BaseModel):
    clip_length: int = Field(30, description="Clip length in seconds: 15, 30, or 60")
    start_time: float = Field(0.0, description="Where in the track to start the clip")
    style: VisualStyle = VisualStyle.dark_neon
    stems: list[str] = Field(default_factory=lambda: list(STEM_NAMES))
    audio_mode: AudioMode = AudioMode.original
    title: str = ""
    include_captions: bool = True
    show_progress_bar: bool = True
    show_beat_marker: bool = True
    show_spectrum: bool = False
    captions: Optional[list[CaptionCue]] = Field(
        None, description="Explicit caption cues (e.g. from the AI director). "
        "If omitted, captions are generated at render time.")


class AutoPlanRequest(BaseModel):
    clip_length: int = 30
    use_ai: bool = True


class EditPlan(BaseModel):
    engine: str
    style: VisualStyle
    clip_length: int
    start_time: float
    stems: list[str]
    audio_mode: AudioMode
    show_spectrum: bool
    show_beat_marker: bool = True
    show_progress_bar: bool = True
    include_captions: bool = True
    title: str = ""
    captions: list[CaptionCue] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    explanation: str = ""


class LookupRequest(BaseModel):
    title: Optional[str] = None
    artist: Optional[str] = None


class StatusResponse(BaseModel):
    id: str
    status: ProjectStatus
    progress: int
    message: str
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    ffmpeg: bool
    demucs: bool
    notes: list[str] = Field(default_factory=list)
