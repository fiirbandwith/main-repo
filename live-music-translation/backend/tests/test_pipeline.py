import asyncio
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import numpy as np

from app.services import (
    booth_simulator,
    lyrics_provider,
    song_identifier,
    transcriber,
    translator,
    vocal_separator,
)


class BoothProcessingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.messages = []
        self.stage = booth_simulator.BoothStage("test-stage", self.broadcast)
        self.audio = np.ones((2, 44_100), dtype=np.float32)

    async def broadcast(self, stage_id: str, message: dict) -> None:
        self.messages.append(message)

    async def test_transcribes_original_mix_if_vocal_separation_fails(self) -> None:
        with (
            patch.object(
                booth_simulator.vocal_separator,
                "separate",
                side_effect=RuntimeError("UVR unavailable"),
            ),
            patch.object(
                booth_simulator.transcriber,
                "transcribe",
                return_value=([{"start": 0, "end": 1, "text": "test lyric"}], "en"),
            ) as transcribe,
            patch.object(
                booth_simulator.translator,
                "translate_batch",
                new_callable=AsyncMock,
                return_value=(
                    None,
                    {0: {"en": "test lyric", "ro": "vers de test", "source": "llm"}},
                ),
            ) as translate_batch,
            patch.object(
                booth_simulator.translator,
                "translate_line",
                new_callable=AsyncMock,
                return_value={"en": "test lyric", "ro": "vers de test", "source": "llm"},
            ),
        ):
            await self.stage._process_window(0, 1, self.audio)

        transcribe.assert_called_once()
        # Resampling rings at the edges; the body must be the untouched mix.
        self.assertTrue(np.allclose(transcribe.call_args.args[0][100:-100], 1.0, atol=0.01))
        # The line is buffered for the playhead-paced consumer, not emitted here.
        self.assertEqual(self.messages, [])
        self.assertEqual(self.stage._pending[0]["kind"], "line")
        self.assertEqual(self.stage._pending[0]["text"], "test lyric")
        # A single window is translated with one batch call (no per-line calls
        # when the batch result is complete).
        translate_batch.assert_called_once()
        self.assertEqual(translate_batch.call_args.args[0], ["test lyric"])

    async def test_reports_transcription_failure_to_attendees(self) -> None:
        with (
            patch.object(
                booth_simulator.vocal_separator,
                "separate",
                return_value=np.ones(44_100, dtype=np.float32),
            ),
            patch.object(
                booth_simulator.transcriber,
                "transcribe",
                side_effect=RuntimeError("Whisper unavailable"),
            ),
        ):
            await self.stage._process_window(0, 1, self.audio)

        self.assertEqual(self.messages[0]["type"], "stage_status")
        self.assertEqual(self.messages[0]["payload"]["state"], "error")
        self.assertIn("Whisper unavailable", self.messages[0]["payload"]["message"])


class LookaheadPipelineTests(unittest.IsolatedAsyncioTestCase):
    """Phase 1: the ASR producer runs ahead of the playhead and the consumer
    emits lines at their timestamps instead of after the window was heard."""

    async def test_producer_runs_ahead_but_stays_within_process_ahead_bound(self) -> None:
        stage = booth_simulator.BoothStage("test-stage", AsyncMock())
        stage.audio = np.zeros((1, 44_100 * 20), dtype=np.float32)
        stage.sr = 44_100
        stage._wall_start = time.monotonic()  # playhead frozen at ~0

        with (
            patch.object(booth_simulator, "CHUNK_SEC", 4.0),
            patch.object(booth_simulator, "STRIDE_SEC", 4.0),
            patch.object(booth_simulator, "PROCESS_AHEAD_SEC", 4.0),
            patch.object(
                booth_simulator.vocal_separator, "separate", side_effect=lambda a, sr: a
            ),
            patch.object(
                booth_simulator.transcriber, "transcribe", return_value=([], "en")
            ) as transcribe,
        ):
            task = asyncio.create_task(stage._produce_windows())
            await asyncio.sleep(0.3)
            # Windows [0,4] and [4,8] pass the bound (targets -4 and 0);
            # [8,12] must wait until the playhead reaches 4 s.
            self.assertEqual(transcribe.call_count, 2)
            stage._stop_event.set()
            await task
        self.assertEqual(transcribe.call_count, 2)

    async def test_lines_emitted_at_timestamps_and_instrumental_on_empty_window(self) -> None:
        messages = []  # (wall_time, message)

        async def broadcast(stage_id: str, message: dict) -> None:
            messages.append((time.monotonic(), message))

        stage = booth_simulator.BoothStage("test-stage", broadcast)
        audio = np.zeros((1, 44_100 * 10), dtype=np.float32)
        calls = []

        def fake_transcribe(mono, prompt=""):
            calls.append(time.monotonic())
            n = len(calls)
            if n == 1:
                return ([{"start": 0.5, "end": 1.5, "text": "hola"}], "es")
            if n == 2:
                return ([], "es")  # instrumental window
            return ([{"start": 0.5, "end": 1.5, "text": "adios"}], "es")

        track = {"track_id": "t1", "title": "T", "artist": "A", "source": "unknown"}

        # Batch succeeds for window 1's line; window 3's line is missing from
        # the result and must be retried per line.
        async def fake_translate_batch(texts, title, artist):
            return (
                "es",
                {0: {"en": "x", "ro": "y", "source": "llm"}} if texts == ["hola"] else {},
            )

        with (
            patch.object(booth_simulator, "CHUNK_SEC", 4.0),
            patch.object(booth_simulator, "STRIDE_SEC", 4.0),
            patch.object(booth_simulator.vocal_separator, "separate", side_effect=lambda a, sr: a),
            patch.object(booth_simulator.transcriber, "transcribe", side_effect=fake_transcribe),
            # Batch succeeds for window 1's line; window 3's line is missing
            # from the result and must be retried per line.
            patch.object(
                booth_simulator.translator,
                "translate_batch",
                AsyncMock(side_effect=fake_translate_batch),
            ) as translate_batch,
            patch.object(
                booth_simulator.translator,
                "translate_line",
                AsyncMock(return_value={"en": "x", "ro": "y", "source": "llm"}),
            ) as translate_line,
            patch.object(booth_simulator, "identify_track", AsyncMock(return_value=track)),
        ):
            # 4x playback: the whole 10 s track runs in ~2.5 s of wall time.
            await stage.start(audio, 44_100, "t.mp3", 4.0)
            await stage._task

        start_wall = messages[0][0]  # "playing" status, ~playhead 0
        elapsed = lambda entry: entry[0] - start_wall

        lines = [entry for entry in messages if entry[1]["type"] == "lyric_segment"]
        self.assertEqual([ln[1]["payload"]["start_sec"] for ln in lines], [0.5, 8.5])
        # Line 1 (start 0.5 s) must be emitted long before window [0,4] has
        # finished playing (>= 1.0 s wall at 4x): look-ahead emission.
        self.assertLess(elapsed(lines[0]), 0.75)
        # The instrumental status fires when the playhead passes the empty
        # window [4,8], i.e. at ~2.0 s wall — after the first line, before the
        # track ends, and without waiting for the last window to be processed.
        instrumentals = [
            entry
            for entry in messages
            if entry[1]["type"] == "stage_status" and entry[1]["payload"]["state"] == "instrumental"
        ]
        self.assertEqual(len(instrumentals), 1)
        self.assertGreaterEqual(elapsed(instrumentals[0]), 1.9)
        # latency_ms reports true processing time, not the deliberate wait
        # until the timestamp (line 2 is processed ~1.1 s before it is emitted).
        self.assertLess(lines[1][1]["payload"]["latency_ms"], 500)
        # All three windows were processed (two lines + one empty window).
        self.assertEqual(len(calls), 3)
        self.assertEqual(messages[-1][1]["payload"]["state"], "stopped")
        # Each non-empty window used exactly one batch call (the empty window
        # has no lines to translate); per-line translation only happens for
        # lines missing from the batch result (window 3's line here).
        self.assertEqual(translate_batch.call_count, 2)
        self.assertEqual(translate_line.call_count, 1)


class BatchWindowTranslationTests(unittest.IsolatedAsyncioTestCase):
    """Phase 2: a window's lines are translated with one batch call; lines
    missing from a partial result are retried concurrently."""

    async def _process(self, lines, batch_result, line_translation=None):
        stage = booth_simulator.BoothStage("test-stage", AsyncMock())
        stage.audio = np.zeros((2, 44_100), dtype=np.float32)
        stage.sr = 44_100
        track = {"track_id": "t1", "title": "T", "artist": "A", "source": "unknown"}
        stage.current_track = booth_simulator.TrackInfo(**track)
        # Track whether both per-line retries are in flight at the same time,
        # which only happens with asyncio.gather (concurrent), not sequentially.
        inflight = 0
        concurrent = False

        async def fake_translate_line(*args, **kwargs):
            nonlocal inflight, concurrent
            inflight += 1
            if inflight == 2:
                concurrent = True
            await asyncio.sleep(0)
            inflight -= 1
            return line_translation or {"en": "fallback", "ro": "fallback", "source": "llm"}

        with (
            patch.object(
                booth_simulator.vocal_separator, "separate", side_effect=lambda a, sr: a
            ),
            patch.object(
                booth_simulator.transcriber, "transcribe", return_value=(lines, "es")
            ),
            patch.object(
                booth_simulator.translator,
                "translate_batch",
                AsyncMock(return_value=batch_result),
            ) as translate_batch,
            patch.object(
                booth_simulator.translator,
                "translate_line",
                AsyncMock(side_effect=fake_translate_line),
            ) as translate_line,
        ):
            await stage._process_window(0, 10, stage.audio[:, : 44_100 * 10])
        translate_line.concurrent = concurrent
        return stage, translate_batch, translate_line

    async def test_batch_used_once_and_missing_lines_retried_concurrently(self) -> None:
        lines = [
            {"start": 0.5, "end": 1.5, "text": "uno"},
            {"start": 2.0, "end": 3.0, "text": "dos"},
            {"start": 4.0, "end": 5.0, "text": "tres"},
        ]
        # Batch returns only line 1; lines 0 and 2 must be retried per line.
        batch_done = {1: {"en": "two", "ro": "dos", "source": "llm"}}
        stage, translate_batch, translate_line = await self._process(
            lines, ("es", batch_done)
        )

        translate_batch.assert_called_once()
        self.assertEqual(translate_batch.call_args.args[0], ["uno", "dos", "tres"])
        # Both missing lines retried, no sequential per-line calls for the rest.
        self.assertEqual(translate_line.call_count, 2)
        self.assertEqual(
            sorted(c.args[0] for c in translate_line.call_args_list), ["tres", "uno"]
        )
        # The batch language code wins over the ASR one.
        self.assertEqual([item["language"] for item in stage._pending], ["es", "es", "es"])
        translations = [item["translation"] for item in stage._pending]
        self.assertEqual(translations[1], {"en": "two", "ro": "dos", "source": "llm"})
        # Retried lines keep their own fallback result and source reporting.
        self.assertEqual(translations[0]["source"], "llm")
        self.assertEqual(translations[0]["en"], "fallback")
        # Missing lines are retried concurrently, not one after another:
        # both calls were in flight before either resolved.
        self.assertEqual(translate_line.await_count, 2)
        self.assertTrue(translate_line.concurrent)

    async def test_full_llm_failure_falls_back_per_line(self) -> None:
        lines = [
            {"start": 0.5, "end": 1.5, "text": "uno"},
            {"start": 2.0, "end": 3.0, "text": "dos"},
        ]
        # Batch failed entirely (no language, no lines) -> every line retried.
        stage, translate_batch, translate_line = await self._process(
            lines,
            (None, {}),
            line_translation={"en": "", "ro": "", "source": "none"},
        )

        translate_batch.assert_called_once()
        self.assertEqual(translate_line.call_count, 2)
        # Fallback semantics preserved: no language invented, "none" source kept.
        self.assertEqual([item["language"] for item in stage._pending], ["es", "es"])
        self.assertEqual(
            [item["translation"]["source"] for item in stage._pending], ["none", "none"]
        )


class BoundedIdentificationWaitTests(unittest.IsolatedAsyncioTestCase):
    """Phase 3: playback waits at most ID_WAIT_SEC for identification; a late
    synced-lyrics match takes over only before the first ASR line."""

    async def _run_stage(self, id_delay, asr_line_start, lrc):
        messages = []

        async def broadcast(stage_id: str, message: dict) -> None:
            messages.append(message)

        stage = booth_simulator.BoothStage("test-stage", broadcast)
        track = {"track_id": "shz_1", "title": "T", "artist": "A", "source": "shazamio"}

        async def slow_identify(*args, **kwargs):
            await asyncio.sleep(id_delay)
            return track

        transcribe_calls = []

        def fake_transcribe(mono, prompt=""):
            transcribe_calls.append(prompt)
            if len(transcribe_calls) == 1:
                return (
                    [{"start": asr_line_start, "end": asr_line_start + 0.5, "text": "asr line"}],
                    "ro",
                )
            return ([], "ro")

        ok = {"en": "x", "ro": "y", "source": "llm"}
        with (
            patch.object(booth_simulator, "ID_WAIT_SEC", 0.05),
            patch.object(booth_simulator, "CHUNK_SEC", 4.0),
            patch.object(booth_simulator, "STRIDE_SEC", 4.0),
            patch.object(booth_simulator, "identify_track", AsyncMock(side_effect=slow_identify)),
            patch.object(booth_simulator, "fetch_synced_lyrics", AsyncMock(return_value=lrc)),
            patch.object(booth_simulator.vocal_separator, "separate", side_effect=lambda a, sr: a),
            patch.object(booth_simulator.transcriber, "transcribe", side_effect=fake_transcribe),
            patch.object(
                booth_simulator.translator,
                "translate_batch",
                AsyncMock(side_effect=lambda texts, *a: ("ro", {i: ok for i in range(len(texts))})),
            ),
            patch.object(booth_simulator.translator, "translate_line", AsyncMock(return_value=ok)),
        ):
            # 4x playback: the 10 s track runs in ~2.5 s of wall time.
            started = time.monotonic()
            await stage.start(np.zeros((1, 44_100 * 10), dtype=np.float32), 44_100, "t.mp3", 4.0)
            await stage._task
        segments = [m["payload"] for m in messages if m["type"] == "lyric_segment"]
        return messages, segments, transcribe_calls, started

    async def test_id_timeout_starts_asr_and_late_lrc_match_switches_before_first_line(self) -> None:
        # Identification resolves at ~0.2 s wall (~0.8 s playhead), after the
        # 0.05 s bound but before the first ASR line (2.0 s playhead).
        lrc = [
            {"start": 0.0, "end": 0.5, "text": "already past"},
            {"start": 1.0, "end": 9.0, "text": "salut"},
        ]
        messages, segments, transcribe_calls, _ = await self._run_stage(
            id_delay=0.2, asr_line_start=2.0, lrc=lrc
        )

        # The ID wait timed out, so the ASR path had started.
        self.assertGreaterEqual(len(transcribe_calls), 1)
        # The late match took over: only synced lines from the playhead onward
        # are sent, the line that already ended is skipped, no ASR line shown.
        self.assertEqual(
            [(s["lyrics_source"], s["raw_transcript"]) for s in segments], [("lrc", "salut")]
        )
        self.assertEqual(messages[-1]["payload"]["state"], "stopped")

    async def test_unmatched_song_does_not_stall_playback(self) -> None:
        # Identification would take far longer than the track itself.
        _, segments, transcribe_calls, started = await self._run_stage(
            id_delay=60.0, asr_line_start=0.5, lrc=[]
        )

        self.assertGreaterEqual(len(transcribe_calls), 1)
        self.assertEqual([s["lyrics_source"] for s in segments], ["asr"])
        # The 10 s track at 4x finishes in ~2.5 s, not after identification.
        self.assertLess(time.monotonic() - started, 5.0)

    async def test_late_lrc_match_after_first_asr_line_keeps_asr(self) -> None:
        # First ASR line at 0.5 s playhead (~0.125 s wall); the match lands at
        # ~0.5 s wall, after that line was shown, so ASR continues.
        lrc = [{"start": 3.0, "end": 9.0, "text": "salut"}]
        _, segments, _, _ = await self._run_stage(id_delay=0.5, asr_line_start=0.5, lrc=lrc)

        self.assertEqual(
            [(s["lyrics_source"], s["raw_transcript"]) for s in segments], [("asr", "asr line")]
        )


class SongIdentifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_title_and_artist_from_shazam_track_fields(self) -> None:
        shazam_module = types.ModuleType("shazamio")

        class FakeShazam:
            def __init__(self):
                self.closed = False

            async def recognize(self, data):
                return {
                    "track": {
                        "key": "123",
                        "title": "Millions",
                        "subtitle": "Young Thug",
                        "images": {"coverart": "https://example.test/cover.jpg"},
                    }
                }

            async def close(self):
                self.closed = True

        shazam = FakeShazam()
        shazam_module.Shazam = lambda: shazam
        with patch.dict(sys.modules, {"shazamio": shazam_module}):
            track = await song_identifier.identify_track(
                np.zeros((1, 44_100), dtype=np.float32),
                44_100,
                "Millions.mp3",
            )

        self.assertEqual(track["title"], "Millions")
        self.assertEqual(track["artist"], "Young Thug")
        self.assertEqual(track["cover_art_url"], "https://example.test/cover.jpg")
        self.assertTrue(shazam.closed)


class TranscriberTests(unittest.TestCase):
    def test_retries_on_cpu_when_cuda_inference_cannot_load_cublas(self) -> None:
        class CudaModel:
            def transcribe(self, audio, **kwargs):
                raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")

        class CpuModel:
            def transcribe(self, audio, **kwargs):
                return (
                    [SimpleNamespace(start=0.0, end=1.0, text="hello")],
                    SimpleNamespace(language="en"),
                )

        factory_calls = []

        def whisper_model(*args, **kwargs):
            factory_calls.append(kwargs)
            return CpuModel()

        module = types.ModuleType("faster_whisper")
        module.WhisperModel = whisper_model
        worker = transcriber.Transcriber()
        worker._model = CudaModel()
        worker._device = "cuda"

        with patch.dict(sys.modules, {"faster_whisper": module}):
            result = worker.transcribe(np.ones(16_000, dtype=np.float32))

        self.assertEqual(result, ([{"start": 0.0, "end": 1.0, "text": "hello"}], "en"))
        self.assertEqual(factory_calls[0]["device"], "cpu")
        self.assertEqual(worker._device, "cpu")

    def test_drops_hallucinations(self) -> None:
        def seg(text, logprob=-0.2, ratio=1.2):
            return SimpleNamespace(text=text, avg_logprob=logprob, compression_ratio=ratio)

        self.assertFalse(transcriber.is_hallucination(seg("I got a good feeling")))
        self.assertTrue(transcriber.is_hallucination(seg("Thanks for watching!")))
        self.assertTrue(transcriber.is_hallucination(seg("oh oh oh oh")))
        self.assertTrue(transcriber.is_hallucination(seg("mumble", logprob=-1.5)))
        self.assertTrue(transcriber.is_hallucination(seg("loop", ratio=3.0)))


class DedupTests(unittest.IsolatedAsyncioTestCase):
    async def test_overlap_repeat_is_dropped_but_a_later_chorus_is_kept(self) -> None:
        stage = booth_simulator.BoothStage("test-stage", AsyncMock())
        # Dedup state is recorded at production time, not at emission.
        stage._record_line(6.0, 9.0, "Un sentiment bun")

        self.assertTrue(stage._is_duplicate(8.0, 9.5, "un sentiment bun!"))
        self.assertTrue(stage._is_duplicate(7.0, 9.0, "bun"))
        self.assertFalse(stage._is_duplicate(30.0, 33.0, "Un sentiment bun"))

    def test_normalize_keeps_non_latin_text(self) -> None:
        self.assertEqual(booth_simulator._normalize("Привет, мир!"), "привет мир")


class SyncedLyricsTests(unittest.IsolatedAsyncioTestCase):
    def test_parses_lrc_with_gaps_and_repeated_stamps(self) -> None:
        lines = lyrics_provider.parse_lrc(
            "[ar:x]\n[00:10.00][00:30.00] chorus\n[00:20.50]\n[09:00.00] past the end", 40.0
        )
        self.assertEqual(
            [(ln["start"], ln["end"], ln["text"]) for ln in lines],
            [(10.0, 20.5, "chorus"), (20.5, 30.0, ""), (30.0, 40.0, "chorus")],
        )

    async def test_rejects_lyrics_of_a_different_length(self) -> None:
        item = {"duration": 200, "syncedLyrics": "[00:01.00] hi"}

        def handler(request):
            is_search = request.url.path.endswith("/search")
            return httpx.Response(200, json=[item] if is_search else item)

        real = httpx.AsyncClient
        fake = lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
        with patch.object(lyrics_provider.httpx, "AsyncClient", fake):
            self.assertEqual(await lyrics_provider.fetch_synced_lyrics("T", "A", 260.0), [])
            self.assertEqual(
                (await lyrics_provider.fetch_synced_lyrics("T", "A", 202.0))[0]["text"], "hi"
            )

    async def test_accepts_synced_lyrics_when_video_has_trailing_audio(self) -> None:
        item = {
            "duration": 234,
            "syncedLyrics": "[00:04.61] first\n[03:45.43] last",
        }

        def handler(request):
            is_search = request.url.path.endswith("/search")
            return httpx.Response(200, json=[item] if is_search else item)

        real = httpx.AsyncClient
        fake = lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
        with patch.object(lyrics_provider.httpx, "AsyncClient", fake):
            lines = await lyrics_provider.fetch_synced_lyrics("Focuri", "5Gang", 249.48)
            shortened = await lyrics_provider.fetch_synced_lyrics("Focuri", "5Gang", 218.0)

        self.assertEqual([line["text"] for line in lines], ["first", "last"])
        self.assertEqual(shortened, [])

    async def test_sends_synced_lines_without_running_whisper(self) -> None:
        messages = []

        async def broadcast(stage_id, message):
            messages.append(message)

        stage = booth_simulator.BoothStage("test-stage", broadcast)
        track = {"track_id": "shz_1", "title": "T", "artist": "A", "source": "shazamio"}
        lrc = [{"start": 0.0, "end": 0.05, "text": "salut"}]
        with (
            patch.object(booth_simulator, "identify_track", AsyncMock(return_value=track)),
            patch.object(booth_simulator, "fetch_synced_lyrics", AsyncMock(return_value=lrc)),
            patch.object(
                booth_simulator.translator,
                "translate_batch",
                AsyncMock(return_value=("ro", {0: {"en": "hi", "ro": "salut", "source": "llm"}})),
            ),
            patch.object(
                booth_simulator.translator,
                "translate_line",
                AsyncMock(return_value={"en": "hi", "ro": "salut", "source": "llm"}),
            ),
            patch.object(booth_simulator.transcriber, "transcribe") as transcribe,
        ):
            await stage.start(np.zeros((1, 4410), dtype=np.float32), 44_100, "t.mp3", 1.0)
            await stage._task

        transcribe.assert_not_called()
        line = next(m for m in messages if m["type"] == "lyric_segment")["payload"]
        self.assertEqual((line["lyrics_source"], line["translations"]["en"]), ("lrc", "hi"))
        self.assertEqual(messages[-1]["payload"]["state"], "stopped")


class TranslatorTests(unittest.IsolatedAsyncioTestCase):
    def test_parses_fenced_json(self) -> None:
        reply = 'Sure!\n```json\n{"en": "a", "ro": "b"}\n``` done'
        self.assertEqual(translator.parse_json(reply), {"en": "a", "ro": "b"})

    async def test_batch_maps_lines_and_skips_incomplete_ones(self) -> None:
        worker = translator.Translator()
        reply = {
            "language": "ES",
            "lines": [{"i": 0, "en": "a", "ro": "b"}, {"i": 1, "en": "c"}, {"i": 9, "en": "x", "ro": "y"}],
        }
        with patch.object(worker, "_chat", AsyncMock(return_value=reply)):
            language, done = await worker.translate_batch(["uno", "dos"], "T", "A")

        self.assertEqual(language, "es")
        self.assertEqual(done, {0: {"en": "a", "ro": "b", "source": "llm"}})

    async def test_llm_down_never_fakes_a_translation(self) -> None:
        worker = translator.Translator()
        with (
            patch.object(worker, "_chat", AsyncMock(side_effect=httpx.ConnectError("down"))),
            patch.object(worker, "_ensure_argos") as argos,
        ):
            result = await worker.translate_line("hola", "T", "A", language="es")

        argos.assert_not_called()
        self.assertEqual(result, {"en": "", "ro": "", "source": "none"})


class VocalSeparatorTests(unittest.TestCase):
    def test_writes_channel_first_audio_as_frame_major(self) -> None:
        class FakeSeparator:
            def separate(self, path):
                return np.ones(10, dtype=np.float32), 44_100

        worker = vocal_separator.VocalSeparator()
        with (
            patch.object(worker, "_ensure_loaded", return_value=FakeSeparator()),
            patch.object(vocal_separator.sf, "write") as write,
        ):
            worker.separate(np.ones((2, 10), dtype=np.float32), 44_100)

        self.assertEqual(write.call_args.args[1].shape, (10, 2))

    def test_resolves_relative_stem_paths_under_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as output_dir:
            class FakeSeparator:
                def __init__(self):
                    self.output_dir = output_dir

                def separate(self, path):
                    return ["stem.wav"]

            worker = vocal_separator.VocalSeparator()
            with (
                patch.object(worker, "_ensure_loaded", return_value=FakeSeparator()),
                patch.object(
                    vocal_separator.sf,
                    "read",
                    return_value=(np.ones(10, dtype=np.float32), 44_100),
                ) as read,
            ):
                worker.separate(np.ones((2, 10), dtype=np.float32), 44_100)

            self.assertEqual(
                read.call_args.args[0],
                str(Path(output_dir) / "stem.wav"),
            )


if __name__ == "__main__":
    unittest.main()
