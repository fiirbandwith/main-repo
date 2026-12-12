"""REST routes: POST /simulate, POST /stop, GET /state."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Form, HTTPException, UploadFile, File

from app.schemas import (
    BoothStateResponse,
    HealthStatus,
    SimulateResponse,
    StopRequest,
    StopResponse,
)
from app.services.booth_simulator import booth_manager, decode_audio_file
from app.services.transcriber import transcriber
from app.services.translator import translator
from app.services.vocal_separator import vocal_separator

log = logging.getLogger(__name__)

router = APIRouter(prefix="/booth", tags=["booth"])

ALLOWED_SUFFIXES = {".wav", ".mp3"}


@router.post("/simulate", response_model=SimulateResponse)
async def simulate(
    file: UploadFile = File(...),
    stage_id: str = Form("main-stage"),
    playback_speed: float = Form(1.0),
) -> SimulateResponse:
    """Upload a .wav/.mp3 and stream it as a live DJ booth feed."""
    suffix = ("." + file.filename.rsplit(".", 1)[-1].lower()) if file and file.filename else ""
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, f"Unsupported file type '{suffix}'. Use .wav or .mp3")

    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty upload")

    try:
        audio, sr = decode_audio_file(data, file.filename or "upload.wav")
    except Exception as exc:
        raise HTTPException(400, f"Could not decode audio: {exc}") from exc

    stage = await booth_manager.start_stage(
        stage_id, audio, sr, file.filename, playback_speed, data
    )
    log.info("Booth %s streaming %s @ %.2fx", stage_id, file.filename, playback_speed)

    return SimulateResponse(
        stage_id=stage_id,
        filename=file.filename or "upload",
        duration_sec=round(stage.duration_sec, 2),
        playback_speed=stage.playback_speed,
    )


@router.post("/stop", response_model=StopResponse)
async def stop(req: StopRequest) -> StopResponse:
    stopped = await booth_manager.stop_stage(req.stage_id)
    if not stopped:
        raise HTTPException(404, f"No active booth for stage '{req.stage_id}'")
    return StopResponse(stage_id=req.stage_id)


@router.get("/state", response_model=BoothStateResponse)
async def state(stage_id: str = "main-stage") -> BoothStateResponse:
    """Hydrate UI state when an attendee opens the page mid-song."""
    stage = booth_manager.get_stage(stage_id)

    llama_ok = await translator.check_llama()
    health = HealthStatus(
        llama_server="ok" if llama_ok else "down",
        whisper="ok" if transcriber.loaded else "loading",
        uvr="ok" if vocal_separator.loaded else "loading",
    )

    return BoothStateResponse(
        stage_id=stage_id,
        is_playing=bool(stage and stage.is_playing),
        current_track=stage.current_track if stage else None,
        recent_segments=list(stage.recent_segments) if stage else [],
        health=health,
    )