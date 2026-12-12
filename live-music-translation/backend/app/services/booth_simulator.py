"""BoothSimulator: real-time PCM streamer + sliding-window AI pipeline.

Simulates a live DJ booth feed from an uploaded .wav/.mp3 file. Audio is
decoded fully into memory, then a playhead advances at `playback_speed`
(1.0x = real time). Every STRIDE_SEC (4.5s) a CHUNK_SEC (6.0s) window with
1.5s overlap is pushed through:

    UVR vocal separation -> resample 16k mono -> faster-whisper (VAD)
    -> llama-server EN/RO translation -> WebSocket broadcast
"""
from __future__ import annotations

import asyncio
import itertools
import logging
import re
import time
from collections import deque
from pathlib import Path
from typing import Awaitable, Callable, Dict, Optional

import numpy as np
import soundfile as sf

from app.config import (
    CHUNK_SEC,
    MAX_RECENT_SEGMENTS,
    SAMPLE_RATE,
    STRIDE_SEC,
    WHISPER_SAMPLE_RATE,
)
from app.schemas import LyricSegment, TrackInfo
from app.services.song_identifier import identify_track
from app.services.transcriber import transcriber
from app.services.translator import translator
from app.services.vocal_separator import vocal_separator

log = logging.getLogger(__name__)

BroadcastFn = Callable[[str, dict], Awaitable[None]]


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------
def decode_audio_file(data: bytes, filename: str) -> tuple[np.ndarray, int]:
    """Decode uploaded .wav/.mp3 bytes to float32 numpy + sample rate."""
    import io
    import tempfile
    import os

    suffix = Path(filename).suffix.lower() or ".wav"
    fd, path = tempfile.mkstemp(suffix=suffix, prefix="booth_upload_")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(data)
        audio, sr = sf.read(path, dtype="float32", always_2d=True)
        # soundfile returns (frames, channels) -> transpose to (channels, frames)
        return audio.T.copy(), sr
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def to_mono(audio: np.ndarray) -> np.ndarray:
    if audio.ndim > 1:
        return audio.mean(axis=0)
    return audio


def resample(audio: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out or len(audio) == 0:
        return audio
    n = int(round(len(audio) * sr_out / sr_in))
    x_old = np.linspace(0.0, 1.0, len(audio), endpoint=False)
    x_new = np.linspace(0.0, 1.0, n, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower()).strip()


# ---------------------------------------------------------------------------
# Per-stage simulator
# ---------------------------------------------------------------------------
class BoothStage:
    def __init__(self, stage_id: str, broadcast: BroadcastFn) -> None:
        self.stage_id = stage_id
        self._broadcast = broadcast
        self._seg_counter = itertools.count(1)
        self._task: Optional[asyncio.Task] = None
        self._id_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

        self.audio: Optional[np.ndarray] = None
        self.sr = SAMPLE_RATE
        self.filename = ""
        self.playback_speed = 1.0
        self.is_playing = False

        self.current_track: Optional[TrackInfo] = None
        self.recent_segments: deque = deque(maxlen=MAX_RECENT_SEGMENTS)
        self._emitted_norm: set[str] = set()
        self._prev_lines: list[str] = []
        self._instrumental_active = False

    # ------------------------------------------------------------------
    @property
    def duration_sec(self) -> float:
        if self.audio is None:
            return 0.0
        frame_count = self.audio.shape[-1]
        return frame_count / self.sr

    # ------------------------------------------------------------------
    async def start(
        self, audio: np.ndarray, sr: int, filename: str, playback_speed: float
    ) -> None:
        await self.stop()
        self.audio = audio
        self.sr = sr
        self.filename = filename
        self.playback_speed = max(0.25, min(playback_speed, 4.0))
        self.is_playing = True
        self.current_track = None
        self.recent_segments.clear()
        self._emitted_norm.clear()
        self._prev_lines.clear()
        self._instrumental_active = False
        self._seg_counter = itertools.count(1)
        self._stop_event = asyncio.Event()

        self._task = asyncio.create_task(self._run(), name=f"booth-{self.stage_id}")
        # Song identification runs once, in parallel, on the first 12s.
        self._id_task = asyncio.create_task(self._identify(), name=f"id-{self.stage_id}")

    async def stop(self) -> None:
        self.is_playing = False
        self._stop_event.set()
        for task in (self._task, self._id_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        self._task = None
        self._id_task = None

    # ------------------------------------------------------------------
    async def _identify(self) -> None:
        assert self.audio is not None
        try:
            info = await identify_track(self.audio, self.sr, self.filename)
            if self._stop_event.is_set():
                return
            self.current_track = TrackInfo(**info)
            from app.schemas import TrackDetectedEvent

            event = TrackDetectedEvent(stage_id=self.stage_id, payload=self.current_track)
            await self._broadcast(self.stage_id, event.model_dump())
            log.info("[%s] track detected: %s", self.stage_id, info)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.error("[%s] identification error: %s", self.stage_id, exc)

    # ------------------------------------------------------------------
    async def _run(self) -> None:
        """Paced sliding-window loop over the decoded mix."""
        assert self.audio is not None
        total = self.duration_sec
        log.info(
            "[%s] streaming %s (%.1fs @ %.2fx)",
            self.stage_id, self.filename, total, self.playback_speed,
        )
        from app.schemas import StageStatusEvent

        await self._broadcast(
            self.stage_id,
            StageStatusEvent(
                stage_id=self.stage_id,
                payload={"state": "playing", "message": f"Now streaming {self.filename}"},
            ).model_dump(),
        )

        wall_start = time.monotonic()
        window_start = 0.0
        try:
            while not self._stop_event.is_set() and window_start < total:
                t_proc = time.monotonic()
                window_end = min(window_start + CHUNK_SEC, total)
                i0 = int(window_start * self.sr)
                i1 = int(window_end * self.sr)
                window = self.audio[:, i0:i1]
                if window.shape[1] > 0:
                    await self._process_window(window_start, window_end, window)

                window_start += STRIDE_SEC
                # Pace the playhead at playback_speed.
                target = wall_start + window_start / self.playback_speed
                delay = target - time.monotonic()
                if delay > 0 and not self._stop_event.is_set():
                    try:
                        await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
                    except asyncio.TimeoutError:
                        pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("[%s] stream error: %s", self.stage_id, exc)
            from app.schemas import StageStatusEvent

            await self._broadcast(
                self.stage_id,
                StageStatusEvent(
                    stage_id=self.stage_id,
                    payload={"state": "error", "message": str(exc)},
                ).model_dump(),
            )
        finally:
            if not self._stop_event.is_set():
                self.is_playing = False
                from app.schemas import StageStatusEvent

                await self._broadcast(
                    self.stage_id,
                    StageStatusEvent(
                        stage_id=self.stage_id,
                        payload={"state": "stopped", "message": "End of track"},
                    ).model_dump(),
                )

    # ------------------------------------------------------------------
    async def _process_window(
        self, w_start: float, w_end: float, window: np.ndarray
    ) -> None:
        t0 = time.monotonic()
        try:
            # 1) Vocal isolation (UVR, blocking -> thread)
            try:
                vocals = await asyncio.to_thread(
                    vocal_separator.separate, window, self.sr
                )
            except Exception as exc:
                log.warning(
                    "[%s] vocal separation failed; transcribing the mix: %s",
                    self.stage_id,
                    exc,
                )
                vocals = window
            # 2) Resample to 16kHz mono and transcribe (blocking -> thread)
            mono16 = resample(to_mono(vocals), self.sr, WHISPER_SAMPLE_RATE)
            lines = await asyncio.to_thread(transcriber.transcribe, mono16)

            if not lines:
                await self._emit_instrumental()
                return
            self._instrumental_active = False

            title = self.current_track.title if self.current_track else "Unknown"
            artist = self.current_track.artist if self.current_track else "Unknown Artist"
            track_id = self.current_track.track_id if self.current_track else None

            # 3) Translate + dedup + broadcast each line
            for ln in lines:
                text = ln["text"]
                norm = _normalize(text)
                if not norm or norm in self._emitted_norm:
                    continue
                # Skip lines fully contained in already-emitted overlap text.
                if any(norm in prev for prev in self._prev_lines[-2:]):
                    continue

                translations = await translator.translate_line(
                    text, title, artist, self._prev_lines
                )
                seg = LyricSegment(
                    segment_id=f"seg_{next(self._seg_counter):04d}",
                    track_id=track_id,
                    start_sec=round(w_start + ln["start"], 2),
                    end_sec=round(w_start + ln["end"], 2),
                    detected_language="en",
                    raw_transcript=text,
                    translations=translations,
                    latency_ms=int((time.monotonic() - t0) * 1000),
                )
                self._emitted_norm.add(norm)
                self._prev_lines.append(norm)
                self._prev_lines = self._prev_lines[-5:]
                self.recent_segments.append(seg)

                from app.schemas import LyricSegmentEvent

                event = LyricSegmentEvent(
                    stage_id=self.stage_id, payload=seg
                )
                await self._broadcast(self.stage_id, event.model_dump())
        except Exception as exc:
            log.exception("[%s] window processing failed: %s", self.stage_id, exc)
            from app.schemas import StageStatusEvent

            await self._broadcast(
                self.stage_id,
                StageStatusEvent(
                    stage_id=self.stage_id,
                    payload={
                        "state": "error",
                        "message": f"Audio processing failed: {exc}",
                    },
                ).model_dump(),
            )

    # ------------------------------------------------------------------
    async def _emit_instrumental(self) -> None:
        if self._instrumental_active:
            return
        self._instrumental_active = True
        from app.schemas import StageStatusEvent

        await self._broadcast(
            self.stage_id,
            StageStatusEvent(
                stage_id=self.stage_id,
                payload={
                    "state": "instrumental",
                    "message": "Instrumental break / DJ drop",
                },
            ).model_dump(),
        )


# ---------------------------------------------------------------------------
# Multi-stage manager
# ---------------------------------------------------------------------------
class BoothManager:
    def __init__(self) -> None:
        self._stages: Dict[str, BoothStage] = {}
        self._broadcast: Optional[BroadcastFn] = None

    def set_broadcast_fn(self, fn: BroadcastFn) -> None:
        self._broadcast = fn

    def _get_or_create(self, stage_id: str) -> BoothStage:
        if stage_id not in self._stages:
            assert self._broadcast is not None, "broadcast fn not wired"
            self._stages[stage_id] = BoothStage(stage_id, self._broadcast)
        return self._stages[stage_id]

    async def start_stage(
        self, stage_id: str, audio: np.ndarray, sr: int, filename: str, speed: float
    ) -> BoothStage:
        stage = self._get_or_create(stage_id)
        await stage.start(audio, sr, filename, speed)
        return stage

    async def stop_stage(self, stage_id: str) -> bool:
        stage = self._stages.get(stage_id)
        if stage is None:
            return False
        await stage.stop()
        return True

    def get_stage(self, stage_id: str) -> Optional[BoothStage]:
        return self._stages.get(stage_id)


# Process-wide singleton.
booth_manager = BoothManager()