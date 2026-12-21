"""Development-only FastAPI router for Speaking V1 live voice prototype."""

from __future__ import annotations

import base64
from functools import lru_cache
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.modules.speaking.engine import SpeakingEngine, SpeakingSessionError, TTSMode
from app.modules.speaking.providers import (
    LUA_VOICE_PRESETS,
    VOICE_PRESET_MAP,
    ProviderError,
    SpeakingProviders,
)

router = APIRouter(prefix="/speaking", tags=["speaking-v1-lab"])


def require_local_dev(settings: Settings = Depends(get_settings)) -> Settings:
    if settings.environment not in {"local", "development"}:
        raise HTTPException(status_code=404, detail="Not found")
    return settings


@lru_cache
def get_speaking_engine() -> SpeakingEngine:
    settings = get_settings()
    providers = SpeakingProviders(
        groq_api_key=settings.groq_api_key,
        groq_stt_model=settings.groq_stt_model,
        gemini_api_key=settings.gemini_api_key,
        gemini_model=settings.gemini_speaking_model,
        google_tts_api_key=settings.google_tts_api_key,
        google_tts_use_adc=settings.google_tts_use_adc,
        tts_cache_dir=settings.speaking_tts_cache_dir,
    )
    return SpeakingEngine(
        providers=providers,
        session_ttl_seconds=settings.speaking_session_ttl_seconds,
        max_turns=settings.speaking_max_turns,
        max_audio_bytes=settings.speaking_max_audio_bytes,
        default_voice=settings.speaking_tts_voice,
    )


class StartSessionRequest(BaseModel):
    voice_name: str | None = Field(default=None)
    tts_mode: TTSMode = Field(default="cached_question")


class VoicePreviewRequest(BaseModel):
    voice_name: str = Field(default="en-GB-Chirp3-HD-Aoede")
    text: str = Field(
        default=(
            "Hi there, I'm Lua! It's really nice to meet you — "
            "how has your day been going so far?"
        ),
        max_length=300,
    )


@router.get("/voices")
async def list_voices(
    settings: Settings = Depends(require_local_dev),
) -> dict[str, Any]:
    return {
        "default_voice": settings.speaking_tts_voice,
        "voices": [
            {
                "name": v.name,
                "language_code": v.language_code,
                "label": v.label,
                "tier": v.tier,
                "notes": v.notes,
            }
            for v in LUA_VOICE_PRESETS
        ],
        "credentials_configured": {
            "groq_stt": bool((settings.groq_api_key or "").strip()),
            "gemini_reasoning": bool((settings.gemini_api_key or "").strip()),
            "google_tts_api_key": bool((settings.google_tts_api_key or "").strip()),
            "google_tts_adc_enabled": settings.google_tts_use_adc,
        },
    }


@router.post("/voices/preview")
async def preview_voice(
    body: VoicePreviewRequest,
    _: Settings = Depends(require_local_dev),
    engine: SpeakingEngine = Depends(get_speaking_engine),
) -> dict[str, Any]:
    if body.voice_name not in VOICE_PRESET_MAP:
        raise HTTPException(status_code=400, detail="Unknown voice preset.")
    try:
        res = await engine.providers.synthesize_speech(
            body.text, voice_name=body.voice_name, allow_cache=True
        )
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=f"{exc.code}: {exc.message}") from exc
    return {
        "voice_name": res.voice_name,
        "audio_base64": base64.b64encode(res.audio_bytes).decode("ascii"),
        "audio_mime_type": res.mime_type,
        "tts_latency_ms": res.latency_ms,
        "tts_cache_hit": res.cache_hit,
        "cost_usd": res.cost_usd,
    }


@router.post("/sessions")
async def create_session(
    body: StartSessionRequest | None = None,
    _: Settings = Depends(require_local_dev),
    engine: SpeakingEngine = Depends(get_speaking_engine),
) -> dict[str, Any]:
    req = body or StartSessionRequest()
    if req.voice_name and req.voice_name not in VOICE_PRESET_MAP:
        raise HTTPException(status_code=400, detail="Unknown voice preset.")
    return await engine.start_session(voice_name=req.voice_name, tts_mode=req.tts_mode)


class SubmitTurnRequest(BaseModel):
    audio_base64: str = Field(..., min_length=1)
    audio_mime_type: str | None = Field(default=None)
    filename: str | None = Field(default=None)
    turn_number: int | None = Field(default=None)
    tts_mode: TTSMode | None = Field(default=None)
    voice_name: str | None = Field(default=None)


@router.post("/sessions/{session_id}/turn")
async def submit_turn(
    session_id: str,
    body: SubmitTurnRequest,
    _: Settings = Depends(require_local_dev),
    engine: SpeakingEngine = Depends(get_speaking_engine),
) -> dict[str, Any]:
    if body.voice_name and body.voice_name not in VOICE_PRESET_MAP:
        raise HTTPException(status_code=400, detail="Unknown voice preset.")
    try:
        audio_bytes = base64.b64decode(body.audio_base64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid audio_base64 payload.") from exc
    try:
        return await engine.process_turn(
            session_id,
            audio_bytes=audio_bytes,
            mime_type=body.audio_mime_type,
            filename=body.filename,
            expected_turn_number=body.turn_number,
            tts_mode=body.tts_mode,
            voice_name=body.voice_name,
        )
    except SpeakingSessionError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc


@router.post("/sessions/{session_id}/finish")
async def finish_session(
    session_id: str,
    _: Settings = Depends(require_local_dev),
    engine: SpeakingEngine = Depends(get_speaking_engine),
) -> dict[str, Any]:
    try:
        return engine.finish_session(session_id)
    except SpeakingSessionError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
