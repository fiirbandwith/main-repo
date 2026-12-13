"""BoothSimulator: real-time PCM streamer + lyrics pipeline.

Simulates a live DJ booth feed from an uploaded .wav/.mp3 file. Audio is
decoded fully into memory, then a playhead advances at `playback_speed`
(1.0x = real time). Playback waits at most ID_WAIT_SEC for the track to be
identified, then either:

  * synced lyrics found (LRCLIB): each line is sent when the playhead reaches it
  * otherwise: a producer task walks CHUNK_SEC windows through UVR vocal
    separation -> resample 16k mono -> faster-whisper (VAD) ahead of the
    playhead (bounded by PROCESS_AHEAD_SEC), and a playhead-paced consumer
    emits each processed line at its timestamp instead of after it was heard

If identification finishes after ID_WAIT_SEC with synced lyrics and no
transcribed line has been emitted yet, the stage switches to synced lyrics
from the current playhead; otherwise the ASR path continues uninterrupted.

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
    ID_WAIT_SEC,
    MAX_RECENT_SEGMENTS,
    PROCESS_AHEAD_SEC,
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
EMIT_POLL_SEC = 0.05  # consumer poll interval while waiting for the producer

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
        self._producer_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        # Processed ASR items (lyric lines / instrumental markers) waiting for
        # the playhead-paced consumer; produced in time order, consumed in order.
        self._pending: deque = deque()
        self._producer_done = asyncio.Event()
        # Set when synced lyrics arrive; wakes the ASR consumer so a late match
        # can take over before the first transcribed line is emitted.
        self._lrc_ready = asyncio.Event()
        self._asr_line_emitted = False

        self.audio: Optional[np.ndarray] = None
        self.sr = SAMPLE_RATE
        self.filename = ""
        self.playback_speed = 1.0
        self.is_playing = False
        self._wall_start = 0.0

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

    @property
    def position_sec(self) -> float:
        """Where the live playhead is now, so listeners can join in sync."""
        if not self.is_playing:
            return 0.0
        elapsed = (time.monotonic() - self._wall_start) * self.playback_speed
        return min(elapsed, self.duration_sec)

    @property
    def file_bytes(self) -> Optional[bytes]:
        return self._file_bytes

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
        self._wall_start = time.monotonic()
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
        self._pending.clear()
        self._producer_done = asyncio.Event()
        self._lrc_ready = asyncio.Event()
        self._asr_line_emitted = False

        # Song identification runs once; _run waits up to ID_WAIT_SEC for it to
        # pick the lyrics source, and a late synced-lyrics match can still switch.
        self._id_task = asyncio.create_task(self._identify(), name=f"id-{self.stage_id}")
        self._task = asyncio.create_task(self._run(), name=f"booth-{self.stage_id}")

    async def stop(self) -> None:
        self.is_playing = False
        self._stop_event.set()
        for task in (self._task, self._id_task, self._batch_task, self._producer_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        self._task = None
        self._id_task = None
        self._batch_task = None
        self._producer_task = None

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
                self._lrc_ready.set()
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

    def _playhead(self) -> float:
        """Current playhead position in seconds of audio."""
        return (time.monotonic() - self._wall_start) * self.playback_speed

    async def _wait_until(
        self, position_sec: float, wake: Optional[asyncio.Event] = None
    ) -> bool:
        """Sleep until the playhead reaches position_sec. False if stopped.

        If `wake` is given, the wait also ends early when that event is set.
        """
        delay = self._wall_start + position_sec / self.playback_speed - time.monotonic()
        if delay > 0:
            if wake is None:
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
            else:
                waiters = [
                    asyncio.ensure_future(self._stop_event.wait()),
                    asyncio.ensure_future(wake.wait()),
                ]
                try:
                    await asyncio.wait(
                        waiters, timeout=delay, return_when=asyncio.FIRST_COMPLETED
                    )
                finally:
                    for waiter in waiters:
                        waiter.cancel()
        return not self._stop_event.is_set()

    def _should_switch_to_lrc(self) -> bool:
        """A late synced-lyrics match takes over only before any ASR line was shown."""
        return bool(self._lrc) and not self._asr_line_emitted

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
        try:
            if self._id_task:
                # Bounded wait: unmatched songs must not stall playback while
                # Shazam retries. Identification keeps running in the background.
                await asyncio.wait({self._id_task}, timeout=ID_WAIT_SEC)
            if self._lrc:
                await self._play_synced()
            elif await self._play_transcribed():
                log.info(
                    "[%s] late synced-lyrics match; switching from ASR at %.1fs",
                    self.stage_id, self._playhead(),
                )
                await self._play_synced(from_sec=self._playhead())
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

    async def _play_synced(self, from_sec: float = 0.0) -> None:
        """Send each synced line when the playhead reaches it.

        Lines that already ended before `from_sec` are skipped (used when a late
        match takes over mid-song, so stale lines are not burst out at once).
        """
        for index, ln in enumerate(self._lrc):
            if ln["end"] <= from_sec:
                continue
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

    async def _play_transcribed(self) -> bool:
        """Look-ahead producer/consumer split. True if a late synced-lyrics
        match should take over (no ASR line was emitted yet).

        The producer walks windows from t=0 as fast as UVR+Whisper allow but
        never more than PROCESS_AHEAD_SEC ahead of the playhead; the consumer
        emits each buffered line when the playhead reaches its timestamp, so
        lyrics appear on time instead of after they were heard. If the GPU
        falls behind real time, the consumer simply waits for the next
        processed window (emit-as-soon-as-ready) — no worse than before.
        """
        self._pending.clear()
        self._producer_done = asyncio.Event()
        self._producer_task = asyncio.create_task(
            self._produce_windows(), name=f"asr-producer-{self.stage_id}"
        )
        try:
            return await self._consume_transcribed()
        finally:
            producer, self._producer_task = self._producer_task, None
            if producer is not None and not producer.done():
                producer.cancel()
            elif producer is not None and not producer.cancelled():
                producer.exception()  # retrieve to avoid "never retrieved" warnings

    async def _produce_windows(self) -> None:
        """Process windows ahead of the playhead, bounded by PROCESS_AHEAD_SEC."""
        total = self.duration_sec
        window_start = 0.0
        try:
            while window_start < total:
                window_end = min(window_start + CHUNK_SEC, total)
                # Never run further than PROCESS_AHEAD_SEC ahead of the playhead.
                if not await self._wait_until(window_start - PROCESS_AHEAD_SEC):
                    return
                i0 = int(window_start * self.sr)
                i1 = int(window_end * self.sr)
                if i1 > i0:
                    await self._process_window(window_start, window_end, self.audio[:, i0:i1])
                window_start += STRIDE_SEC
        finally:
            self._producer_done.set()

    async def _consume_transcribed(self) -> bool:
        """Emit processed lines when the playhead reaches their timestamps.

        Returns True as soon as late synced lyrics should take over (only
        possible before the first ASR line), False when done or stopped.
        """
        while not self._stop_event.is_set():
            if self._should_switch_to_lrc():
                return True
            if self._pending:
                item = self._pending[0]
                # Until a line is shown, wake early if synced lyrics arrive.
                wake = None if self._asr_line_emitted else self._lrc_ready
                if not await self._wait_until(item["at"], wake=wake):
                    return False
                # _lrc_ready only ends the wait early when a switch is due.
                if self._should_switch_to_lrc():
                    return True
                self._pending.popleft()
                if item["kind"] == "instrumental":
                    await self._emit_instrumental()
                else:
                    await self._emit_line(
                        item["start"],
                        item["end"],
                        item["text"],
                        item["language"],
                        item["translation"],
                        "asr",
                        latency_ms=item["latency_ms"],
                    )
                    self._asr_line_emitted = True
            elif self._producer_done.is_set():
                return False
            else:
                # GPU behind real time: wait for the next processed window.
                await asyncio.sleep(EMIT_POLL_SEC)
        return False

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
                # The consumer fires the instrumental status when the playhead
                # passes this (processed, empty) window.
                self._pending.append({"kind": "instrumental", "at": w_end})
                return
            self._instrumental_active = False

            # 3) Dedup the overlap, then translate the whole window in one
            #    batch LLM call; lines are buffered with their absolute
            #    timestamps and emitted by the playhead-paced consumer.
            kept: list[tuple[float, float, str]] = []
            for ln in lines:
                start, end = w_start + ln["start"], w_start + ln["end"]
                text = ln["text"]
                if not _normalize(text) or self._is_duplicate(start, end, text):
                    continue
                kept.append((start, end, text))
            if not kept:
                return

            # One batch call replaces N sequential per-line calls; the batch
            # result also carries the language code for these lines.
            batch_lang, done = await translator.translate_batch(
                [text for _, _, text in kept], title, artist
            )
            language = batch_lang or language

            # Lines missing from a partial batch result are retried
            # concurrently (bounded) instead of sequentially.
            missing = [pos for pos in range(len(kept)) if pos not in done]
            retries = await asyncio.gather(
                *(
                    translator.translate_line(
                        kept[pos][2], title, artist, self._prev_lines, language
                    )
                    for pos in missing
                )
            )
            done.update(zip(missing, retries))

            latency_ms = int((time.monotonic() - t0) * 1000)
            for pos, (start, end, text) in enumerate(kept):
                self._record_line(start, end, text)
                self._pending.append(
                    {
                        "kind": "line",
                        "at": start,
                        "start": start,
                        "end": end,
                        "text": text,
                        "language": language,
                        "translation": done[pos],
                        # True processing time, captured at production — not at
                        # emission, which is deliberately delayed to the timestamp.
                        "latency_ms": latency_ms,
                    }
                )
        except Exception as exc:
            log.exception("[%s] window processing failed: %s", self.stage_id, exc)
            await self._status("error", f"Audio processing failed: {exc}")

    def _record_line(self, start: float, end: float, text: str) -> None:
        """Update dedup state. Done at production time (windows are processed
        in order), not at emission time, so overlap dedup works look-ahead."""
        self._last_end = max(self._last_end, end)
        self._prev_lines = (self._prev_lines + [text])[-5:]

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
        t0: Optional[float] = None,
        latency_ms: Optional[int] = None,
    ) -> None:
        if latency_ms is None:
            latency_ms = int((time.monotonic() - (t0 or time.monotonic())) * 1000)
        seg = LyricSegment(
            segment_id=f"seg_{next(self._seg_counter):04d}",
            track_id=self.current_track.track_id if self.current_track else None,
            start_sec=round(start, 2),
            end_sec=round(end, 2),
            detected_language=language,
            raw_transcript=text,
            translations={"en": translation["en"], "ro": translation["ro"]},
            latency_ms=latency_ms,
            lyrics_source=lyrics_source,
            translation_source=translation.get("source"),
        )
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
        # A manual stop cancels the run loop, so listeners are told here.
        await stage._status("stopped", "Stream stopped")
        return True

    def get_stage(self, stage_id: str) -> Optional[BoothStage]:
        return self._stages.get(stage_id)


# Process-wide singleton.
booth_manager = BoothManager()