"""Project API routes.

The analyze and render steps run in FastAPI ``BackgroundTasks`` so the HTTP
request returns immediately and the UI can poll status. Progress states are
persisted in SQLite so the UI shows "extracting audio", "splitting stems", etc.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File
from fastapi.responses import FileResponse

from app import config
from app.models.schemas import (
    AutoPlanRequest,
    EditPlan,
    HealthResponse,
    LookupRequest,
    ProjectCreateResponse,
    ProjectDetail,
    ProjectStatus,
    ProjectSummary,
    RenderRequest,
    StatusResponse,
)
from app.services import ai_director
from app.services import analyze as analyze_svc
from app.services import captions as captions_svc
from app.services import audio_extract, project_store, render_video, stem_split, web_lookup

router = APIRouter(prefix="/api", tags=["projects"])


def _project_dir(project_id: str) -> Path:
    d = config.PROJECTS_DIR / project_id
    d.mkdir(parents=True, exist_ok=True)
    return d


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    notes: list[str] = []
    ff = config.ffmpeg_available()
    dem = config.demucs_available()
    if not ff:
        notes.append("FFmpeg not found on PATH. Install it (see README) — required.")
    if not dem:
        notes.append(
            "Demucs not installed. Stem separation will use a rough band-split "
            "fallback. Install demucs for real separation."
        )
    return HealthResponse(status="ok" if ff else "degraded", ffmpeg=ff, demucs=dem, notes=notes)


@router.post("/projects", response_model=ProjectCreateResponse)
async def create_project(file: UploadFile = File(...)) -> ProjectCreateResponse:
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: "
            + ", ".join(sorted(config.ALLOWED_EXTENSIONS)),
        )

    name = Path(filename).stem
    project = project_store.create_project(name, filename, Path(""))
    pdir = _project_dir(project["id"])
    source_path = pdir / f"source{ext}"

    size = 0
    try:
        with source_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > config.MAX_UPLOAD_BYTES:
                    out.close()
                    source_path.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail="File too large.")
                out.write(chunk)
    finally:
        await file.close()

    # Persist the real source path.
    import sqlite3  # local import to keep store module surface small

    with sqlite3.connect(config.DB_PATH) as conn:
        conn.execute(
            "UPDATE projects SET source_path=? WHERE id=?",
            (str(source_path), project["id"]),
        )

    return ProjectCreateResponse(
        id=project["id"],
        name=name,
        status=ProjectStatus.created,
        source_filename=filename,
    )


def _run_analysis(project_id: str) -> None:
    """Background pipeline: extract → split → analyze, updating status as it goes."""
    project = project_store.get_project(project_id)
    if not project:
        return
    pdir = _project_dir(project_id)
    source = Path(project["source_path"])
    try:
        # 1. Extract audio.
        project_store.update_status(project_id, ProjectStatus.extracting.value, 10, "Extracting audio")
        wav = pdir / "audio.wav"
        audio_extract.extract_audio(source, wav)

        # 2. Split stems.
        project_store.update_status(project_id, ProjectStatus.splitting.value, 35, "Splitting stems")
        stems, used_demucs = stem_split.separate(wav, pdir / "stems")

        # 3. Analyze.
        project_store.update_status(project_id, ProjectStatus.analyzing.value, 75, "Analyzing audio")
        result = analyze_svc.analyze(wav)
        result["stem_files"] = {k: str(v) for k, v in stems.items()}
        result["used_demucs"] = used_demucs

        # Best-effort web lookup of public info about the track (tags → MusicBrainz
        # / Wikipedia). Never fatal — a failure just leaves track_info sparse.
        try:
            result["track_info"] = web_lookup.lookup_track(source)
        except Exception:
            result["track_info"] = {"queried": False, "sources": []}

        project_store.save_analysis(project_id, result)

        project_store.update_status(
            project_id, ProjectStatus.analyzed.value, 100, "Analysis complete"
        )
    except Exception as exc:  # noqa: BLE001 — surface any failure to the UI
        project_store.set_error(project_id, str(exc))


@router.post("/projects/{project_id}/analyze", response_model=StatusResponse)
def analyze_project(project_id: str, background: BackgroundTasks) -> StatusResponse:
    project = project_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project_store.update_status(project_id, ProjectStatus.extracting.value, 5, "Queued")
    background.add_task(_run_analysis, project_id)
    return StatusResponse(
        id=project_id, status=ProjectStatus.extracting, progress=5, message="Queued"
    )


def _run_render(project_id: str, req: RenderRequest) -> None:
    project = project_store.get_project(project_id)
    if not project or not project.get("analysis"):
        return
    pdir = _project_dir(project_id)
    analysis = project["analysis"]
    try:
        project_store.update_status(project_id, ProjectStatus.rendering.value, 20, "Rendering video")
        stem_files = {k: Path(v) for k, v in (analysis.get("stem_files") or {}).items()}
        out = render_video.render(
            pdir,
            config.EXPORTS_DIR,
            project_id,
            pdir / "audio.wav",
            stem_files,
            analysis,
            clip_length=req.clip_length,
            start_time=req.start_time,
            style_name=req.style.value,
            stems=req.stems,
            audio_mode=req.audio_mode.value,
            title=req.title or project["name"],
            include_captions=req.include_captions,
            show_progress_bar=req.show_progress_bar,
            show_beat_marker=req.show_beat_marker,
            show_spectrum=req.show_spectrum,
            captions=[c.model_dump() for c in req.captions] if req.captions else None,
        )
        project_store.add_export(project_id, str(out))
        project_store.update_status(
            project_id, ProjectStatus.rendered.value, 100, f"Rendered {out.name}"
        )
    except Exception as exc:  # noqa: BLE001
        project_store.set_error(project_id, str(exc))


@router.post("/projects/{project_id}/render", response_model=StatusResponse)
def render_project(
    project_id: str, req: RenderRequest, background: BackgroundTasks
) -> StatusResponse:
    project = project_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.get("analysis"):
        raise HTTPException(status_code=400, detail="Run analysis before rendering.")
    if req.clip_length not in (15, 30, 60):
        raise HTTPException(status_code=400, detail="clip_length must be 15, 30 or 60.")
    project_store.update_status(project_id, ProjectStatus.rendering.value, 5, "Queued render")
    background.add_task(_run_render, project_id, req)
    return StatusResponse(
        id=project_id, status=ProjectStatus.rendering, progress=5, message="Queued render"
    )


@router.post("/projects/{project_id}/autoplan", response_model=EditPlan)
def autoplan(project_id: str, req: AutoPlanRequest) -> EditPlan:
    """AI director: produce a full edit plan from the analysis.

    Uses a local Gemma model (via Ollama) when available and requested, with a
    deterministic heuristic fallback so it always works offline and free. The
    plan is returned for review and can be tweaked before rendering.
    """
    project = project_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    analysis = project.get("analysis")
    if not analysis:
        raise HTTPException(status_code=400, detail="Run analysis first.")
    plan = ai_director.build_plan(
        analysis,
        analysis.get("track_info"),
        clip_length=req.clip_length,
        use_ai=req.use_ai,
    )
    if not plan.get("title"):
        plan["title"] = project["name"]
    return EditPlan(**plan)


@router.get("/ai/status")
def ai_status() -> dict:
    return {"available": captions_svc.ai_available(), "model": captions_svc.OLLAMA_MODEL}


@router.post("/projects/{project_id}/lookup")
def lookup_track(project_id: str, req: LookupRequest) -> dict:
    """Manually (re)run the web lookup, optionally overriding title/artist.

    Useful when the file has no tags — the user types the song name and artist
    and we fetch public info about it. Merges the result into the analysis.
    """
    project = project_store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.get("analysis"):
        raise HTTPException(status_code=400, detail="Run analysis first.")
    source = Path(project["source_path"])
    info = web_lookup.lookup_track(source, title=req.title, artist=req.artist)
    analysis = project["analysis"]
    analysis["track_info"] = info
    project_store.save_analysis(project_id, analysis)
    return info


@router.get("/projects", response_model=list[ProjectSummary])
def list_projects() -> list[ProjectSummary]:
    return [ProjectSummary(**_summary_fields(p)) for p in project_store.list_projects()]


@router.get("/projects/{project_id}", response_model=ProjectDetail)
def get_project(project_id: str) -> ProjectDetail:
    p = project_store.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectDetail(**_summary_fields(p), analysis=p.get("analysis"),
                         exports=[Path(e).name for e in p.get("exports", [])],
                         error=p.get("error"))


@router.get("/projects/{project_id}/status", response_model=StatusResponse)
def project_status(project_id: str) -> StatusResponse:
    p = project_store.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return StatusResponse(
        id=project_id,
        status=ProjectStatus(p["status"]),
        progress=p["progress"],
        message=p["message"],
        error=p.get("error"),
    )


@router.get("/projects/{project_id}/exports")
def list_exports(project_id: str) -> dict:
    p = project_store.get_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"exports": [Path(e).name for e in p.get("exports", [])]}


@router.get("/exports/{filename}")
def download_export(filename: str):
    # Prevent path traversal: only serve plain filenames from the exports dir.
    safe = Path(filename).name
    path = config.EXPORTS_DIR / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="Export not found")
    return FileResponse(path, media_type="video/mp4", filename=safe)


def _summary_fields(p: dict) -> dict:
    return {
        "id": p["id"],
        "name": p["name"],
        "status": ProjectStatus(p["status"]),
        "source_filename": p["source_filename"],
        "progress": p["progress"],
        "message": p["message"],
        "created_at": p["created_at"],
        "updated_at": p["updated_at"],
        "has_analysis": p["has_analysis"],
        "export_count": p["export_count"],
    }
