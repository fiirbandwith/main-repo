"""REST routes: POST /simulate, POST /stop, GET /state."""
from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.schemas import (
    BoothStateResponse,
    HealthStatus,
    MusicQueueListResponse,
    MusicQueueRemoveResponse,
    MusicQueueSkipResponse,
    MusicQueueStartResponse,
    MusicQueueStopResponse,
    MusicQueueUploadResponse,
    SimulateResponse,
    StopRequest,
    StopResponse,
)
from app.services.booth_simulator import booth_manager, decode_audio_file
from app.services.music_queue import (
    MAX_UPLOAD_BYTES,
    QueueConflict,
    QueueNotFound,
    music_queue,
    validate_stage_id,
)
from app.services.transcriber import transcriber
from app.services.translator import translator
from app.services.vocal_separator import vocal_separator

log = logging.getLogger(__name__)

router = APIRouter(prefix="/booth", tags=["booth"])

ALLOWED_SUFFIXES = {".wav", ".mp3"}


class QueueOrderRequest(BaseModel):
    stage_id: str = "main-stage"
    item_ids: list[str]


class QueueStartRequest(BaseModel):
    stage_id: str = "main-stage"
    item_id: str | None = None
    playback_speed: float = 1.0


class QueueRestartRequest(BaseModel):
    stage_id: str = "main-stage"
    playback_speed: float = 1.0


class QueueStageRequest(BaseModel):
    stage_id: str = "main-stage"


@router.post("/simulate", response_model=SimulateResponse)
async def simulate(
    file: UploadFile = File(...),
    stage_id: str = Form("main-stage"),
    playback_speed: float = Form(1.0),
) -> SimulateResponse:
    """Upload a .wav/.mp3 and stream it as a live DJ booth feed."""
    try:
        validate_stage_id(stage_id)
        if await music_queue.has_playing_item(stage_id):
            raise HTTPException(409, "A music queue item is already playing on this stage")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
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
    try:
        stopped = await music_queue.stop(req.stage_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not stopped:
        stopped = await booth_manager.stop_stage(req.stage_id)
    if not stopped:
        raise HTTPException(404, f"No active booth for stage '{req.stage_id}'")
    return StopResponse(stage_id=req.stage_id)


@router.get("/audio")
async def audio(stage_id: str = "main-stage") -> Response:
    """The file being streamed, for attendees who want to hear it with the lyrics."""
    stage = booth_manager.get_stage(stage_id)
    if not (stage and stage.is_playing and stage.file_bytes):
        raise HTTPException(404, f"Nothing playing on stage '{stage_id}'")
    wav = stage.filename.lower().endswith(".wav")
    return Response(stage.file_bytes, media_type="audio/wav" if wav else "audio/mpeg")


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
        position_sec=round(stage.position_sec, 3) if stage else 0.0,
        playback_speed=stage.playback_speed if stage else 1.0,
        current_track=stage.current_track if stage else None,
        recent_segments=list(stage.recent_segments) if stage else [],
        health=health,
    )


def _queue_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, QueueNotFound):
        return HTTPException(404, str(exc))
    if isinstance(exc, QueueConflict):
        return HTTPException(409, str(exc))
    return HTTPException(400, str(exc))


def _queue_item_response(item: dict) -> dict:
    item_id = item["item_id"]
    return {
        "id": item_id,
        "stage_id": item["stage_id"],
        "filename": item["filename"],
        "status": item["status"],
        "position": item["position"],
        "duration_sec": item["duration_sec"],
        "playback_speed": item["playback_speed"],
        "audio_url": f"/api/v1/booth/queue/{item_id}/audio",
        "created_at": item["created_at"],
    }


@router.get("/queue", response_model=MusicQueueListResponse)
async def list_queue(stage_id: str = "main-stage") -> dict:
    """Return ordered queue items for a stage; clients can poll this resource."""
    try:
        items = await music_queue.list_items(stage_id)
    except ValueError as exc:
        raise _queue_http_error(exc) from exc
    return {"stage_id": stage_id, "items": [_queue_item_response(item) for item in items]}


@router.post("/queue", response_model=MusicQueueUploadResponse)
async def enqueue(
    file: UploadFile = File(...),
    stage_id: str = Form("main-stage"),
) -> dict:
    """Validate, persist and enqueue one MP3/WAV upload (maximum 250 MiB)."""
    try:
        validate_stage_id(stage_id)
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        item = await music_queue.enqueue(stage_id, file.filename or "", data)
    except ValueError as exc:
        raise _queue_http_error(exc) from exc
    finally:
        await file.close()
    return {"stage_id": stage_id, "item": _queue_item_response(item)}


@router.patch("/queue/order", response_model=MusicQueueListResponse)
async def reorder_queue(req: QueueOrderRequest) -> dict:
    try:
        items = await music_queue.reorder(req.stage_id, req.item_ids)
    except (ValueError, QueueNotFound, QueueConflict) as exc:
        raise _queue_http_error(exc) from exc
    return {"stage_id": req.stage_id, "items": [_queue_item_response(item) for item in items]}


@router.delete("/queue/{item_id}", response_model=MusicQueueRemoveResponse)
async def remove_queue_item(item_id: str, stage_id: str = Query("main-stage")) -> dict:
    try:
        await music_queue.remove(stage_id, item_id)
    except (ValueError, QueueNotFound, QueueConflict) as exc:
        raise _queue_http_error(exc) from exc
    return {"status": "removed", "stage_id": stage_id, "item_id": item_id}


@router.post("/queue/start", response_model=MusicQueueStartResponse)
async def start_queue(req: QueueStartRequest) -> dict:
    try:
        item = await music_queue.start(req.stage_id, req.item_id, req.playback_speed)
    except (ValueError, QueueNotFound, QueueConflict) as exc:
        raise _queue_http_error(exc) from exc
    return {"status": "playing", "stage_id": req.stage_id, "item": _queue_item_response(item)}


@router.post("/queue/{item_id}/restart", response_model=MusicQueueStartResponse)
async def restart_queue_item(item_id: str, req: QueueRestartRequest) -> dict:
    try:
        item = await music_queue.restart(req.stage_id, item_id, req.playback_speed)
    except (ValueError, QueueNotFound, QueueConflict) as exc:
        raise _queue_http_error(exc) from exc
    return {"status": "playing", "stage_id": req.stage_id, "item": _queue_item_response(item)}


@router.post("/queue/stop", response_model=MusicQueueStopResponse)
async def stop_queue(req: QueueStageRequest) -> dict:
    try:
        await music_queue.stop(req.stage_id)
    except ValueError as exc:
        raise _queue_http_error(exc) from exc
    return {"status": "stopped", "stage_id": req.stage_id}


@router.post("/queue/skip", response_model=MusicQueueSkipResponse)
async def skip_queue(req: QueueStageRequest) -> dict:
    try:
        result = await music_queue.skip(req.stage_id)
    except (ValueError, QueueNotFound, QueueConflict) as exc:
        raise _queue_http_error(exc) from exc
    next_item = result["next_item"]
    return {
        "status": "skipped",
        "stage_id": req.stage_id,
        "item": _queue_item_response(result["skipped_item"]),
        "next_item": _queue_item_response(next_item) if next_item else None,
    }


@router.get("/queue/{item_id}/audio")
async def queue_audio(item_id: str) -> FileResponse:
    """Serve only audio files indexed by queue item ID; paths are never caller-supplied."""
    try:
        path, audio_format = await music_queue.get_audio_path(item_id)
    except QueueNotFound as exc:
        raise _queue_http_error(exc) from exc
    media_type = "audio/mpeg" if audio_format == "mp3" else "audio/wav"
    return FileResponse(path, media_type=media_type)