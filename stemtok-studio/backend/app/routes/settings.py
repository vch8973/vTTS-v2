"""Settings routes, including the intentionally-stubbed TikTok upload page.

We do NOT implement TikTok uploading. This endpoint returns an explanation of
what a future, compliant integration would require (official Content Posting
API + OAuth) so the UI can render an honest placeholder.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.services import captions as captions_svc

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/tiktok")
def tiktok_settings() -> dict:
    return {
        "implemented": False,
        "title": "TikTok Upload (coming later)",
        "summary": (
            "Direct posting to TikTok is intentionally not implemented in this "
            "MVP. When added, it will use TikTok's official Content Posting API "
            "with OAuth 2.0 — never your username/password and never browser "
            "automation or scraping."
        ),
        "planned_steps": [
            "Register a TikTok developer app and request Content Posting API access.",
            "Implement OAuth 2.0 so you authorize the app from your own account.",
            "Store only the short-lived access/refresh tokens locally.",
            "Upload the exported MP4 via the official video publish endpoint.",
        ],
        "for_now": "Export the MP4 locally and upload it through the TikTok app yourself.",
    }


@router.get("/ai")
def ai_settings() -> dict:
    """Report whether local Gemma/Ollama AI captions are available."""
    return {
        "mode": "local_ollama" ,
        "enabled": captions_svc.ai_available(),
        "model": captions_svc.OLLAMA_MODEL,
        "ollama_url": captions_svc.OLLAMA_URL,
        "note": (
            "AI captions are optional and run a small local Gemma model via "
            "Ollama — fully offline and free. If disabled or unavailable, "
            "captions are generated from templates. Enable by setting "
            "STEMTOK_USE_AI=1 and running `ollama pull gemma2:2b`."
        ),
    }
