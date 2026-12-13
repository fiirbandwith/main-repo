"""Pydantic v2 models for REST payloads and WebSocket events."""
from __future__ import annotations

import time
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Shared domain models
# ---------------------------------------------------------------------------
class TrackInfo(BaseModel):
    track_id: str
    title: str
    artist: str
    cover_art_url: Optional[str] = None
    source: Literal["shazamio", "id3", "unknown"] = "unknown"
    confidence: float = 0.0


class Translations(BaseModel):
    en: str = ""
    ro: str = ""


class LyricSegment(BaseModel):
    segment_id: str
    track_id: Optional[str] = None
    start_sec: float
    end_sec: float
    detected_language: str = "en"
    raw_transcript: str
    translations: Translations
    latency_ms: int = 0
    lyrics_source: Optional[Literal["lrc", "asr"]] = None
    translation_source: Optional[Literal["llm", "argos", "none"]] = None


class HealthStatus(BaseModel):
    llama_server: str = "unknown"
    whisper: str = "unknown"
    uvr: str = "unknown"


# ---------------------------------------------------------------------------
# REST models
# ---------------------------------------------------------------------------
class SimulateResponse(BaseModel):
    status: Literal["streaming"] = "streaming"
    stage_id: str
    filename: str
    duration_sec: float
    playback_speed: float


class StopRequest(BaseModel):
    stage_id: str = "main-stage"


class StopResponse(BaseModel):
    status: Literal["stopped"] = "stopped"
    stage_id: str


class BoothStateResponse(BaseModel):
    stage_id: str
    is_playing: bool
    position_sec: float = 0.0
    playback_speed: float = 1.0
    current_track: Optional[TrackInfo] = None
    recent_segments: List[LyricSegment] = Field(default_factory=list)
    health: HealthStatus = Field(default_factory=HealthStatus)


class MusicQueueItemResponse(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    stage_id: str
    filename: str
    status: Literal["queued", "playing", "completed"]
    position: int = Field(ge=0)
    duration_sec: float
    playback_speed: float
    audio_url: str
    created_at: str


class MusicQueueListResponse(BaseModel):
    stage_id: str
    items: List[MusicQueueItemResponse]


class MusicQueueUploadResponse(BaseModel):
    stage_id: str
    item: MusicQueueItemResponse


class MusicQueueStartResponse(BaseModel):
    status: Literal["playing"]
    stage_id: str
    item: MusicQueueItemResponse


class MusicQueueStopResponse(BaseModel):
    status: Literal["stopped"]
    stage_id: str


class MusicQueueSkipResponse(BaseModel):
    status: Literal["skipped"]
    stage_id: str
    item: MusicQueueItemResponse
    next_item: Optional[MusicQueueItemResponse] = None


class MusicQueueRemoveResponse(BaseModel):
    status: Literal["removed"]
    stage_id: str
    item_id: str


# ---------------------------------------------------------------------------
# WebSocket event envelope (discriminated union keyed by "type")
# ---------------------------------------------------------------------------
class TrackDetectedEvent(BaseModel):
    type: Literal["track_detected"] = "track_detected"
    stage_id: str
    timestamp_ms: int = Field(default_factory=lambda: int(time.time() * 1000))
    payload: TrackInfo


class LyricSegmentEvent(BaseModel):
    type: Literal["lyric_segment"] = "lyric_segment"
    stage_id: str
    timestamp_ms: int = Field(default_factory=lambda: int(time.time() * 1000))
    payload: LyricSegment


class StageStatusPayload(BaseModel):
    state: Literal["instrumental", "playing", "stopped", "error"]
    message: str = ""


class StageStatusEvent(BaseModel):
    type: Literal["stage_status"] = "stage_status"
    stage_id: str
    timestamp_ms: int = Field(default_factory=lambda: int(time.time() * 1000))
    payload: StageStatusPayload


WsEvent = TrackDetectedEvent | LyricSegmentEvent | StageStatusEvent