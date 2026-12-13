"""Persistent, stage-scoped organizer music queue."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.config import MUSIC_QUEUE_DIR
from app.services.booth_simulator import booth_manager, decode_audio_file

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 250 * 1024 * 1024
_STAGE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_AUDIO_NAME = re.compile(r"^[0-9a-f]{32}\.(?:wav|mp3)$")


class QueueConflict(Exception):
    pass


class QueueNotFound(Exception):
    pass


def validate_stage_id(stage_id: str) -> str:
    if not _STAGE_ID.fullmatch(stage_id or ""):
        raise ValueError("stage_id must be 1-64 letters, numbers, dots, underscores or hyphens")
    return stage_id


def _validate_audio(data: bytes, filename: str) -> tuple[str, float]:
    suffix = Path(filename.replace("\\", "/")).suffix.lower()
    if suffix not in {".mp3", ".wav"}:
        raise ValueError("Only .mp3 and .wav files are supported")
    if not data:
        raise ValueError("Empty upload")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Audio files must be at most 250 MiB")

    if suffix == ".wav":
        if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            raise ValueError("File content does not match the .wav extension")
    else:
        has_id3 = data.startswith(b"ID3")
        has_mpeg_frame = any(
            data[index] == 0xFF and data[index + 1] & 0xE0 == 0xE0
            for index in range(min(len(data) - 1, 4096))
        )
        if not (has_id3 or has_mpeg_frame):
            raise ValueError("File content does not match the .mp3 extension")

    try:
        audio, sample_rate = decode_audio_file(data, filename)
    except Exception as exc:
        raise ValueError(f"Could not decode audio: {exc}") from exc
    if audio.size == 0 or sample_rate <= 0:
        raise ValueError("Audio contains no playable samples")
    return suffix, audio.shape[-1] / sample_rate


class MusicQueue:
    def __init__(self, directory: Path = MUSIC_QUEUE_DIR) -> None:
        self.directory = Path(directory)
        self.metadata_path = self.directory / "queue.json"
        self._items: list[dict] = []
        self._lock = asyncio.Lock()
        self._initialized = False

    async def initialize(self) -> None:
        async with self._lock:
            if self._initialized:
                return
            self.directory.mkdir(parents=True, exist_ok=True)
            if self.metadata_path.exists():
                try:
                    data = json.loads(self.metadata_path.read_text(encoding="utf-8"))
                    self._items = [item for item in data if self._valid_record(item)]
                except (OSError, ValueError, TypeError) as exc:
                    raise RuntimeError(f"Could not load music queue metadata: {exc}") from exc
            recovered = False
            for item in self._items:
                if item["status"] == "playing":
                    item["status"] = "queued"
                    recovered = True
            self._initialized = True
            if recovered:
                self._persist()

    @staticmethod
    def _valid_record(item: object) -> bool:
        return (
            isinstance(item, dict)
            and isinstance(item.get("item_id"), str)
            and bool(re.fullmatch(r"[0-9a-f]{32}", item["item_id"]))
            and isinstance(item.get("stage_id"), str)
            and bool(_STAGE_ID.fullmatch(item["stage_id"]))
            and isinstance(item.get("audio_filename"), str)
            and bool(_AUDIO_NAME.fullmatch(item["audio_filename"]))
            and item.get("status") in {"queued", "playing", "completed"}
        )

    def _persist(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        temp_path = self.directory / f".queue-{uuid.uuid4().hex}.tmp"
        try:
            with temp_path.open("w", encoding="utf-8") as handle:
                json.dump(self._items, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.metadata_path)
        finally:
            if temp_path.exists():
                temp_path.unlink()

    def _audio_path(self, item: dict) -> Path:
        if not _AUDIO_NAME.fullmatch(item["audio_filename"]):
            raise QueueNotFound("Audio file not found")
        return self.directory / item["audio_filename"]

    def _find(self, item_id: str, stage_id: Optional[str] = None) -> dict:
        for item in self._items:
            if item["item_id"] == item_id and (
                stage_id is None or item["stage_id"] == stage_id
            ):
                return item
        raise QueueNotFound("Queue item not found")

    def _positioned(self, stage_id: str) -> list[dict]:
        positioned = []
        for position, item in enumerate(
            row for row in self._items if row["stage_id"] == stage_id
        ):
            result = dict(item)
            result["position"] = position
            positioned.append(result)
        return positioned

    def _positioned_item(self, item: dict) -> dict:
        for row in self._positioned(item["stage_id"]):
            if row["item_id"] == item["item_id"]:
                return row
        return dict(item)

    async def list_items(self, stage_id: str) -> list[dict]:
        validate_stage_id(stage_id)
        await self.initialize()
        async with self._lock:
            return self._positioned(stage_id)

    async def get_audio_path(self, item_id: str) -> tuple[Path, str]:
        await self.initialize()
        async with self._lock:
            item = self._find(item_id)
            path = self._audio_path(item)
            if not path.is_file():
                raise QueueNotFound("Audio file not found")
            return path, item["audio_filename"].rsplit(".", 1)[-1]

    async def enqueue(self, stage_id: str, filename: str, data: bytes) -> dict:
        validate_stage_id(stage_id)
        await self.initialize()
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError("Audio files must be at most 250 MiB")
        suffix, duration = await asyncio.to_thread(_validate_audio, data, filename)
        item_id = uuid.uuid4().hex
        audio_filename = f"{item_id}{suffix}"
        safe_filename = Path(filename.replace("\\", "/")).name or f"upload{suffix}"
        item = {
            "item_id": item_id,
            "stage_id": stage_id,
            "filename": safe_filename,
            "audio_filename": audio_filename,
            "size_bytes": len(data),
            "duration_sec": round(duration, 3),
            "status": "queued",
            "playback_speed": 1.0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        async with self._lock:
            target = self.directory / audio_filename
            temp_path = self.directory / f".audio-{uuid.uuid4().hex}.tmp"
            try:
                temp_path.write_bytes(data)
                os.replace(temp_path, target)
                self._items.append(item)
                self._persist()
            except Exception:
                self._items = [row for row in self._items if row["item_id"] != item_id]
                target.unlink(missing_ok=True)
                raise
            finally:
                temp_path.unlink(missing_ok=True)
            return self._positioned_item(item)

    async def reorder(self, stage_id: str, ordered_item_ids: list[str]) -> list[dict]:
        validate_stage_id(stage_id)
        await self.initialize()
        async with self._lock:
            stage_items = [item for item in self._items if item["stage_id"] == stage_id]
            queued = [item for item in stage_items if item["status"] == "queued"]
            if len(ordered_item_ids) != len(queued) or set(ordered_item_ids) != {
                item["item_id"] for item in queued
            }:
                raise ValueError("ordered item_ids must contain every queued item exactly once")
            by_id = {item["item_id"]: item for item in queued}
            ordered = iter(by_id[item_id] for item_id in ordered_item_ids)
            rebuilt = []
            for item in self._items:
                if item["stage_id"] == stage_id and item["status"] == "queued":
                    rebuilt.append(next(ordered))
                else:
                    rebuilt.append(item)
            self._items = rebuilt
            self._persist()
            return self._positioned(stage_id)

    async def start(self, stage_id: str, item_id: Optional[str] = None, playback_speed: float = 1.0) -> dict:
        validate_stage_id(stage_id)
        await self.initialize()
        if not 0.25 <= playback_speed <= 4.0:
            raise ValueError("playback_speed must be between 0.25 and 4.0")
        async with self._lock:
            return await self._start_locked(stage_id, item_id, playback_speed)

    async def restart(self, stage_id: str, item_id: str, playback_speed: float = 1.0) -> dict:
        validate_stage_id(stage_id)
        await self.initialize()
        if not 0.25 <= playback_speed <= 4.0:
            raise ValueError("playback_speed must be between 0.25 and 4.0")
        async with self._lock:
            item = self._find(item_id, stage_id)
            if item["status"] != "completed":
                raise QueueConflict("Only completed items can be restarted")
            original_items = [dict(row) for row in self._items]
            item["status"] = "queued"
            try:
                return await self._start_locked(stage_id, item_id, playback_speed)
            except Exception:
                self._items = original_items
                self._persist()
                raise

    async def _start_locked(
        self, stage_id: str, item_id: Optional[str] = None, playback_speed: float = 1.0
    ) -> dict:
        if any(item["stage_id"] == stage_id and item["status"] == "playing" for item in self._items):
            raise QueueConflict("A queue item is already playing on this stage")
        stage = booth_manager.get_stage(stage_id)
        if stage and stage.is_playing:
            raise QueueConflict("The booth simulator is already playing on this stage")
        queued = [
            item for item in self._items
            if item["stage_id"] == stage_id and item["status"] == "queued"
        ]
        if item_id is not None:
            selected = self._find(item_id, stage_id)
            if selected["status"] != "queued":
                raise QueueConflict("Only queued items can be started")
            queued.remove(selected)
            queued.insert(0, selected)
            queued_order = iter(queued)
            self._items = [
                next(queued_order)
                if item["stage_id"] == stage_id and item["status"] == "queued"
                else item
                for item in self._items
            ]
        if not queued:
            raise QueueNotFound("No queued items on this stage")
        selected = queued[0]
        path = self._audio_path(selected)
        try:
            data = await asyncio.to_thread(path.read_bytes)
            audio, sample_rate = await asyncio.to_thread(
                decode_audio_file, data, selected["filename"]
            )
        except Exception as exc:
            raise ValueError(f"Stored audio could not be decoded: {exc}") from exc
        selected["status"] = "playing"
        selected["playback_speed"] = playback_speed
        self._persist()
        try:
            await booth_manager.start_stage(
                stage_id,
                audio,
                sample_rate,
                selected["filename"],
                playback_speed,
                data,
                on_complete=lambda: self._on_complete(stage_id, selected["item_id"]),
            )
        except Exception:
            selected["status"] = "queued"
            self._persist()
            raise
        return self._positioned_item(selected)

    async def _on_complete(self, stage_id: str, item_id: str) -> None:
        async with self._lock:
            try:
                item = self._find(item_id, stage_id)
            except QueueNotFound:
                return
            if item["status"] != "playing":
                return
            item["status"] = "completed"
            self._persist()
            try:
                await self._start_locked(stage_id, playback_speed=item["playback_speed"])
            except QueueNotFound:
                pass
            except Exception:
                log.exception("Could not start next queue item for stage %s", stage_id)

    async def stop(self, stage_id: str) -> bool:
        validate_stage_id(stage_id)
        await self.initialize()
        async with self._lock:
            playing = next(
                (item for item in self._items
                 if item["stage_id"] == stage_id and item["status"] == "playing"),
                None,
            )
            if playing is None:
                return False
            await booth_manager.stop_stage(stage_id)
            playing["status"] = "queued"
            self._persist()
            return True

    async def skip(self, stage_id: str) -> dict:
        validate_stage_id(stage_id)
        await self.initialize()
        async with self._lock:
            playing = next(
                (item for item in self._items
                 if item["stage_id"] == stage_id and item["status"] == "playing"),
                None,
            )
            if playing is None:
                raise QueueNotFound("No queue item is playing on this stage")
            await booth_manager.stop_stage(stage_id)
            playing["status"] = "completed"
            self._persist()
            try:
                next_item = await self._start_locked(
                    stage_id, playback_speed=playing["playback_speed"]
                )
            except QueueNotFound:
                next_item = None
            return {
                "skipped_item": self._positioned_item(playing),
                "next_item": self._positioned_item(next_item) if next_item else None,
            }

    async def remove(self, stage_id: str, item_id: str) -> None:
        validate_stage_id(stage_id)
        await self.initialize()
        async with self._lock:
            item = self._find(item_id, stage_id)
            was_playing = item["status"] == "playing"
            if was_playing:
                await booth_manager.stop_stage(stage_id)
            self._items.remove(item)
            self._persist()
            audio_path = self._audio_path(item)
            if audio_path.exists():
                audio_path.unlink()
            if was_playing:
                try:
                    await self._start_locked(stage_id, playback_speed=item["playback_speed"])
                except QueueNotFound:
                    pass

    async def has_playing_item(self, stage_id: str) -> bool:
        await self.initialize()
        async with self._lock:
            return any(
                item["stage_id"] == stage_id and item["status"] == "playing"
                for item in self._items
            )


music_queue = MusicQueue()
