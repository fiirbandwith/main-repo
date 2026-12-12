"""BoothSimulator: real-time PCM streamer + lyrics pipeline.

Simulates a live DJ booth feed from an uploaded .wav/.mp3 file. Audio is
decoded fully into memory, then a playhead advances at `playback_speed`
(1.0x = real time). The track is identified first, then either:

  * synced lyrics found (LRCLIB): each line is sent when the playhead reaches it
  * otherwise: once a CHUNK_SEC window has played it goes through
    UVR vocal separation -> resample 16k mono -> faster-whisper (VAD)

Both paths translate to EN/RO and broadcast over WebSocket.
"""
from __future__ import annotations

import asyncio
import difflib
import itertools
import logging
import math
import re
import time
from collections import deque
from pathlib import Path
from typing import Awaitable, Callable, Dict, Optional

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from app.config import (
    CHUNK_SEC,
    MAX_RECENT_SEGMENTS,
    SAMPLE_RATE,
    STRIDE_SEC,
    UVR_PAD_SEC,
    WHISPER_SAMPLE_RATE,
)
from app.schemas import (
    LyricSegment,
    LyricSegmentEvent,
    StageStatusEvent,
    TrackDetectedEvent,
    TrackInfo,
)
from app.services.lyrics_provider import fetch_synced_lyrics
from app.services.song_identifier import identify_track
from app.services.transcriber import transcriber
from app.services.translator import looks_english, translator
from app.services.vocal_separator import vocal_separator

log = logging.getLogger(__name__)

BATCH_LINES = 15  # synced-lyric lines translated per LLM call

BroadcastFn = Callable[[str, dict], Awaitable[None]]
CompletionFn = Callable[[], Awaitable[None]]


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------
def decode_audio_file(data: bytes, filename: str) -> tuple[np.ndarray, int]:
    """Decode uploaded .wav/.mp3 bytes to float32 numpy + sample rate."""
    import io

    suffix = Path(filename).suffix.lower() or ".wav"
    audio, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    # soundfile returns (frames, channels) -> transpose to (channels, frames)
    return audio.T.copy(), sr


def to_mono(audio: np.ndarray) -> np.ndarray:
    if audio.ndim > 1:
        return audio.mean(axis=0)
    return audio


def resample(audio: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out or len(audio) == 0:
        return audio
    g = math.gcd(sr_in, sr_out)
    # Polyphase filtering includes the anti-aliasing low-pass.
    return resample_poly(audio, sr_out // g, sr_in // g).astype(np.float32)


def _normalize(text: str) -> str:
    # \w keeps letters of every alphabet, not only a-z.
    return re.sub(r"[^\w\s]", "", text.lower()).strip()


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
        self._prev_lines: list[str] = []
        self._last_end = 0.0
        self._file_bytes: Optional[bytes] = None
        self._lrc: list[dict] = []
        self._lrc_translations: dict[int, dict] = {}
        self._lrc_language = "und"
        self._batch_task: Optional[asyncio.Task] = None
        self._instrumental_active = False
        self._on_complete: Optional[CompletionFn] = None

    # ------------------------------------------------------------------
    @property
    def duration_sec(self) -> float:
        if self.audio is None:
            return 0.0
        frame_count = self.audio.shape[-1]
        return frame_count / self.sr

    # ------------------------------------------------------------------
    async def start(
        self,
        audio: np.ndarray,
        sr: int,
        filename: str,
        playback_speed: float,
        file_bytes: Optional[bytes] = None,
        on_complete: Optional[CompletionFn] = None,
    ) -> None:
        await self.stop()
        self.audio = audio
        self.sr = sr
        self.filename = filename
        self.playback_speed = max(0.25, min(playback_speed, 4.0))
        self.is_playing = True
        self.current_track = None
        self.recent_segments.clear()
        self._prev_lines.clear()
        self._last_end = 0.0
        self._file_bytes = file_bytes
        self._on_complete = on_complete
        self._lrc = []
        self._lrc_translations = {}
        self._lrc_language = "und"
        self._instrumental_active = False
        self._seg_counter = itertools.count(1)
        self._stop_event = asyncio.Event()

        # Song identification runs once; _run waits for it to pick the lyrics source.
        self._id_task = asyncio.create_task(self._identify(), name=f"id-{self.stage_id}")
        self._task = asyncio.create_task(self._run(), name=f"booth-{self.stage_id}")

    async def stop(self) -> None:
        self.is_playing = False
        self._stop_event.set()
        for task in (self._task, self._id_task, self._batch_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        self._task = None
        self._id_task = None
        self._batch_task = None

    # ------------------------------------------------------------------
    async def _identify(self) -> None:
        assert self.audio is not None
        try:
            info = await identify_track(self.audio, self.sr, self.filename, self._file_bytes)
            if self._stop_event.is_set():
                return
            self.current_track = TrackInfo(**info)
            event = TrackDetectedEvent(stage_id=self.stage_id, payload=self.current_track)
            await self._broadcast(self.stage_id, event.model_dump())
            log.info("[%s] track detected: %s", self.stage_id, info)

            if self.current_track.source == "unknown":
                return
            self._lrc = await fetch_synced_lyrics(
                self.current_track.title, self.current_track.artist, self.duration_sec
            )
            if self._lrc:
                log.info("[%s] using synced lyrics (%d lines)", self.stage_id, len(self._lrc))
                if looks_english(" ".join(ln["text"] for ln in self._lrc)):
                    self._lrc_language = "en"
                self._batch_task = asyncio.create_task(self._translate_song())
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.error("[%s] identification error: %s", self.stage_id, exc)

    async def _translate_song(self) -> None:
        """Translate the synced lyrics ahead of the playhead, a chunk at a time."""
        track = self.current_track
        texts = [(i, ln["text"]) for i, ln in enumerate(self._lrc) if ln["text"]]
        for start in range(0, len(texts), BATCH_LINES):
            chunk = texts[start : start + BATCH_LINES]
            language, done = await translator.translate_batch(
                [text for _, text in chunk], track.title, track.artist
            )
            if language:
                self._lrc_language = language
            for pos, translation in done.items():
                self._lrc_translations[chunk[pos][0]] = translation

    # ------------------------------------------------------------------
    async def _status(self, state: str, message: str) -> None:
        event = StageStatusEvent(
            stage_id=self.stage_id, payload={"state": state, "message": message}
        )
        await self._broadcast(self.stage_id, event.model_dump())

    async def _wait_until(self, position_sec: float) -> bool:
        """Sleep until the playhead reaches position_sec. False if stopped."""
        delay = self._wall_start + position_sec / self.playback_speed - time.monotonic()
        if delay > 0:
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
        return not self._stop_event.is_set()

    async def _run(self) -> None:
        """Paced loop over the decoded mix."""
        assert self.audio is not None
        total = self.duration_sec
        completed_naturally = False
        log.info(
            "[%s] streaming %s (%.1fs @ %.2fx)",
            self.stage_id, self.filename, total, self.playback_speed,
        )
        await self._status("playing", f"Now streaming {self.filename}")
        self._wall_start = time.monotonic()
        try:
            if self._id_task:
                await self._id_task
            if self._lrc:
                await self._play_synced()
            else:
                await self._play_transcribed()
            completed_naturally = await self._wait_until(total)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("[%s] stream error: %s", self.stage_id, exc)
            await self._status("error", str(exc))
        finally:
            if not self._stop_event.is_set():
                self.is_playing = False
                await self._status("stopped", "End of track")
                if completed_naturally and self._on_complete is not None:
                    asyncio.create_task(
                        self._on_complete(), name=f"queue-complete-{self.stage_id}"
                    )

    async def _play_synced(self) -> None:
        for index, ln in enumerate(self._lrc):
            if not await self._wait_until(ln["start"]):
                return
            if not ln["text"]:
                await self._emit_instrumental()
                continue
            self._instrumental_active = False
            t0 = time.monotonic()
            translation = self._lrc_translations.get(index) or await translator.translate_line(
                ln["text"],
                self.current_track.title,
                self.current_track.artist,
                self._prev_lines,
                self._lrc_language,
            )
            await self._emit_line(
                ln["start"], ln["end"], ln["text"], self._lrc_language, translation, "lrc", t0
            )

    async def _play_transcribed(self) -> None:
        total = self.duration_sec
        window_start = 0.0
        while window_start < total:
            window_end = min(window_start + CHUNK_SEC, total)
            # A live feed can only be transcribed after it has been heard.
            if not await self._wait_until(window_end):
                return
            i0 = int(window_start * self.sr)
            i1 = int(window_end * self.sr)
            if i1 > i0:
                await self._process_window(window_start, window_end, self.audio[:, i0:i1])
            if window_end >= total:
                return
            window_start += STRIDE_SEC

    # ------------------------------------------------------------------
    async def _process_window(
        self, w_start: float, w_end: float, window: np.ndarray
    ) -> None:
        t0 = time.monotonic()
        try:
            # 1) Vocal isolation (UVR, blocking -> thread), with padding so the
            #    model's edge artefacts fall outside the window.
            try:
                pad = int(UVR_PAD_SEC * self.sr)
                i0 = int(w_start * self.sr)
                left = min(pad, i0)
                padded = (
                    self.audio[:, i0 - left : i0 + window.shape[-1] + pad]
                    if self.audio is not None
                    else window
                )
                vocals = await asyncio.to_thread(vocal_separator.separate, padded, self.sr)
                if self.audio is not None:
                    vocals = vocals[..., left : left + window.shape[-1]]
            except Exception as exc:
                log.warning(
                    "[%s] vocal separation failed; transcribing the mix: %s",
                    self.stage_id,
                    exc,
                )
                vocals = window
            # 2) Resample to 16kHz mono and transcribe (blocking -> thread)
            mono16 = resample(to_mono(vocals), self.sr, WHISPER_SAMPLE_RATE)
            title = self.current_track.title if self.current_track else "Unknown"
            artist = self.current_track.artist if self.current_track else "Unknown Artist"
            prompt = f"{title} by {artist}. " if self.current_track else ""
            prompt += " ".join(self._prev_lines[-2:])
            lines, language = await asyncio.to_thread(transcriber.transcribe, mono16, prompt)

            if not lines:
                await self._emit_instrumental()
                return
            self._instrumental_active = False

            # 3) Dedup the overlap + translate + broadcast each line
            for ln in lines:
                start, end = w_start + ln["start"], w_start + ln["end"]
                text = ln["text"]
                if not _normalize(text) or self._is_duplicate(start, end, text):
                    continue
                translation = await translator.translate_line(
                    text, title, artist, self._prev_lines, language
                )
                await self._emit_line(start, end, text, language, translation, "asr", t0)
        except Exception as exc:
            log.exception("[%s] window processing failed: %s", self.stage_id, exc)
            await self._status("error", f"Audio processing failed: {exc}")

    def _is_duplicate(self, start: float, end: float, text: str) -> bool:
        """True only for repeats caused by window overlap; choruses pass."""
        if end <= self._last_end + 0.3:
            return True
        if start >= self._last_end:
            return False
        norm = _normalize(text)
        return any(
            difflib.SequenceMatcher(None, norm, _normalize(prev)).ratio() > 0.8
            for prev in self._prev_lines[-2:]
        )

    async def _emit_line(
        self,
        start: float,
        end: float,
        text: str,
        language: str,
        translation: dict,
        lyrics_source: str,
        t0: float,
    ) -> None:
        seg = LyricSegment(
            segment_id=f"seg_{next(self._seg_counter):04d}",
            track_id=self.current_track.track_id if self.current_track else None,
            start_sec=round(start, 2),
            end_sec=round(end, 2),
            detected_language=language,
            raw_transcript=text,
            translations={"en": translation["en"], "ro": translation["ro"]},
            latency_ms=int((time.monotonic() - t0) * 1000),
            lyrics_source=lyrics_source,
            translation_source=translation.get("source"),
        )
        self._last_end = max(self._last_end, end)
        self._prev_lines = (self._prev_lines + [text])[-5:]
        self.recent_segments.append(seg)
        event = LyricSegmentEvent(stage_id=self.stage_id, payload=seg)
        await self._broadcast(self.stage_id, event.model_dump())

    # ------------------------------------------------------------------
    async def _emit_instrumental(self) -> None:
        if self._instrumental_active:
            return
        self._instrumental_active = True
        await self._status("instrumental", "Instrumental break / DJ drop")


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
        self,
        stage_id: str,
        audio: np.ndarray,
        sr: int,
        filename: str,
        speed: float,
        file_bytes: Optional[bytes] = None,
        on_complete: Optional[CompletionFn] = None,
    ) -> BoothStage:
        stage = self._get_or_create(stage_id)
        await stage.start(audio, sr, filename, speed, file_bytes, on_complete)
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