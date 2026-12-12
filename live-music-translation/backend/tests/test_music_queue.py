import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from app.services import music_queue as queue_module


class MusicQueueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.directory = Path(__file__).parent / ".music_queue_testdata"
        shutil.rmtree(self.directory, ignore_errors=True)
        self.wav_data = b"RIFF\x04\x00\x00\x00WAVE"
        self.real_validate = queue_module._validate_audio
        self.validated = patch.object(
            queue_module, "_validate_audio", return_value=(".wav", 1.25)
        )
        self.validated.start()
        self.addCleanup(self.validated.stop)

    def tearDown(self) -> None:
        shutil.rmtree(self.directory, ignore_errors=True)

    async def test_persistence_order_and_stage_isolation(self) -> None:
        queue = queue_module.MusicQueue(self.directory)
        first = await queue.enqueue("main", "first.wav", self.wav_data)
        other_stage = await queue.enqueue("side", "side.wav", self.wav_data)
        second = await queue.enqueue("main", "second.wav", self.wav_data)

        reordered = await queue.reorder("main", [second["item_id"], first["item_id"]])
        self.assertEqual(
            [item["item_id"] for item in reordered],
            [second["item_id"], first["item_id"]],
        )
        self.assertEqual(
            [item["item_id"] for item in await queue.list_items("side")],
            [other_stage["item_id"]],
        )
        first_path, extension = await queue.get_audio_path(first["item_id"])
        self.assertTrue(first_path.is_file())
        self.assertEqual(extension, "wav")

        next(item for item in queue._items if item["item_id"] == second["item_id"])[
            "status"
        ] = "playing"
        queue._persist()
        restored = queue_module.MusicQueue(self.directory)
        await restored.initialize()
        self.assertEqual(
            [item["item_id"] for item in await restored.list_items("main")],
            [second["item_id"], first["item_id"]],
        )
        self.assertEqual(
            next(item for item in await restored.list_items("main")
                 if item["item_id"] == second["item_id"])["status"],
            "queued",
        )

    async def test_rejects_mismatched_content_and_oversized_upload(self) -> None:
        queue = queue_module.MusicQueue(self.directory)
        with patch.object(queue_module, "_validate_audio", self.real_validate):
            with self.assertRaisesRegex(ValueError, "content does not match"):
                await queue.enqueue("main", "fake.wav", b"not wave")

        with patch.object(queue_module, "MAX_UPLOAD_BYTES", 8):
            with self.assertRaisesRegex(ValueError, "250 MiB"):
                await queue.enqueue("main", "large.wav", self.wav_data)

    async def test_stop_skip_and_natural_completion_lifecycle(self) -> None:
        queue = queue_module.MusicQueue(self.directory)
        one = await queue.enqueue("main", "one.wav", self.wav_data)
        two = await queue.enqueue("main", "two.wav", self.wav_data)
        three = await queue.enqueue("main", "three.wav", self.wav_data)

        class FakeBoothManager:
            def __init__(self):
                self.active = False
                self.callbacks = []
                self.started_ids = []

            def get_stage(self, stage_id):
                return SimpleNamespace(is_playing=self.active)

            async def start_stage(self, stage_id, audio, sample_rate, filename, speed,
                                  file_bytes, on_complete=None):
                self.active = True
                self.started_ids.append(filename)
                self.callbacks.append(on_complete)

            async def stop_stage(self, stage_id):
                self.active = False
                return True

        fake_booth = FakeBoothManager()
        with (
            patch.object(queue_module, "booth_manager", fake_booth),
            patch.object(
                queue_module,
                "decode_audio_file",
                return_value=(np.zeros((1, 100), dtype=np.float32), 44_100),
            ),
        ):
            await queue.start("main")
            self.assertTrue(await queue.stop("main"))
            self.assertEqual((await queue.list_items("main"))[0]["status"], "queued")

            await queue.start("main")
            skipped = await queue.skip("main")
            self.assertEqual(skipped["skipped_item"]["item_id"], one["item_id"])
            self.assertEqual(skipped["next_item"]["item_id"], two["item_id"])
            self.assertEqual(fake_booth.started_ids, ["one.wav", "one.wav", "two.wav"])

            fake_booth.active = False
            await fake_booth.callbacks[-1]()
            self.assertEqual(fake_booth.started_ids[-1], "three.wav")
            self.assertEqual((await queue.list_items("main"))[1]["status"], "completed")

            fake_booth.active = False
            await fake_booth.callbacks[-1]()

        entries = await queue.list_items("main")
        self.assertEqual(
            [entry["status"] for entry in entries],
            ["completed", "completed", "completed"],
        )


if __name__ == "__main__":
    unittest.main()
