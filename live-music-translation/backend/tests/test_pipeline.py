import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import numpy as np

from app.services import booth_simulator, song_identifier, transcriber, vocal_separator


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
                return_value=[{"start": 0, "end": 1, "text": "test lyric"}],
            ) as transcribe,
            patch.object(
                booth_simulator.translator,
                "translate_line",
                new_callable=AsyncMock,
                return_value={"en": "test lyric", "ro": "vers de test"},
            ),
        ):
            await self.stage._process_window(0, 1, self.audio)

        transcribe.assert_called_once()
        self.assertTrue(np.allclose(transcribe.call_args.args[0], 1.0))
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
            async def recognize(self, data):
                return {
                    "track": {
                        "key": "123",
                        "title": "Millions",
                        "subtitle": "Young Thug",
                        "images": {"coverart": "https://example.test/cover.jpg"},
                    }
                }

        shazam_module.Shazam = FakeShazam
        with patch.dict(sys.modules, {"shazamio": shazam_module}):
            track = await song_identifier.identify_track(
                np.zeros((1, 44_100), dtype=np.float32),
                44_100,
                "Millions.mp3",
            )

        self.assertEqual(track["title"], "Millions")
        self.assertEqual(track["artist"], "Young Thug")
        self.assertEqual(track["cover_art_url"], "https://example.test/cover.jpg")


class TranscriberTests(unittest.TestCase):
    def test_retries_on_cpu_when_cuda_inference_cannot_load_cublas(self) -> None:
        class CudaModel:
            def transcribe(self, path, vad_filter):
                raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")

        class CpuModel:
            def transcribe(self, path, vad_filter):
                return [SimpleNamespace(start=0.0, end=1.0, text="hello")], None

        cpu_model = CpuModel()
        factory_calls = []

        def whisper_model(*args, **kwargs):
            factory_calls.append(kwargs)
            return cpu_model

        module = types.ModuleType("faster_whisper")
        module.WhisperModel = whisper_model
        worker = transcriber.Transcriber()
        worker._model = CudaModel()
        worker._device = "cuda"

        with patch.dict(sys.modules, {"faster_whisper": module}):
            result = worker.transcribe(np.ones(16_000, dtype=np.float32))

        self.assertEqual(result, [{"start": 0.0, "end": 1.0, "text": "hello"}])
        self.assertEqual(factory_calls[0]["device"], "cpu")
        self.assertEqual(worker._device, "cpu")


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
