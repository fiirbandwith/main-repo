import sys
import tempfile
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
                "translate_line",
                new_callable=AsyncMock,
                return_value={"en": "test lyric", "ro": "vers de test", "source": "llm"},
            ),
        ):
            await self.stage._process_window(0, 1, self.audio)

        transcribe.assert_called_once()
        # Resampling rings at the edges; the body must be the untouched mix.
        self.assertTrue(np.allclose(transcribe.call_args.args[0][100:-100], 1.0, atol=0.01))
        self.assertEqual(self.messages[0]["type"], "lyric_segment")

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
        translation = {"en": "a", "ro": "b", "source": "llm"}
        await stage._emit_line(6.0, 9.0, "Un sentiment bun", "ro", translation, "asr", 0.0)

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
