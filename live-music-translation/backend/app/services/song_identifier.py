"""TrackIdentifierWorker: shazamio recognition with ID3-tag fallback."""
from __future__ import annotations

import asyncio
import io
import logging
import os
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from app.config import TRACK_SNIPPET_SEC

log = logging.getLogger(__name__)


def _snippet_to_temp_wav(audio: np.ndarray, sr: int, offset_sec: float) -> str:
    """Write TRACK_SNIPPET_SEC of the mix, from offset_sec, to a temp wav for shazam."""
    i0 = int(offset_sec * sr)
    snippet = audio[..., i0 : i0 + int(TRACK_SNIPPET_SEC * sr)]
    frame_major = snippet.T if snippet.ndim > 1 else snippet
    fd, path = tempfile.mkstemp(suffix=".wav", prefix="booth_id_")
    os.close(fd)
    sf.write(path, frame_major, sr)
    return path


async def _shazam(audio: np.ndarray, sr: int, filename: str, offset: float) -> dict | None:
    tmp_path: str | None = None
    shazam = None
    try:
        tmp_path = _snippet_to_temp_wav(audio, sr, offset)
        from shazamio import Shazam

        shazam = Shazam()
        result = await asyncio.wait_for(shazam.recognize(tmp_path), timeout=15)
        track = (result or {}).get("track")
        if not track:
            log.info("shazamio returned no match for %s at %.0fs", filename, offset)
            return None
        meta = track.get("metadata") or {}
        images = track.get("images") or meta.get("images") or {}
        title = track.get("title") or meta.get("title")
        artist = track.get("subtitle") or meta.get("subtitle")
        log.info("shazamio matched: %s - %s", title, artist)
        return {
            "track_id": f"shz_{track.get('shazam_id') or track.get('key') or 'unknown'}",
            "title": title or "Unknown Title",
            "artist": artist or "Unknown Artist",
            "cover_art_url": images.get("coverart") or images.get("coverartthumb"),
            "source": "shazamio",
            "confidence": 0.95,
        }
    except Exception as exc:  # network off, timeout, etc.
        log.warning("shazamio identification failed (%s): %s", filename, exc)
        return None
    finally:
        if shazam is not None:
            try:
                await shazam.close()
            except Exception as exc:
                log.warning("shazamio cleanup failed (%s): %s", filename, exc)
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


async def identify_track(
    audio: np.ndarray, sr: int, filename: str, file_bytes: bytes | None = None
) -> dict:
    """Identify the playing track. Returns a TrackInfo-compatible dict."""
    # 1) Shazam on the intro; if unmatched (quiet/DJ intros), try again at 30s.
    offsets = [0.0, 30.0] if audio.shape[-1] / sr > 30 + TRACK_SNIPPET_SEC else [0.0]
    for offset in offsets:
        match = await _shazam(audio, sr, filename, offset)
        if match:
            return match

    # 2) ID3 tag fallback ---------------------------------------------------
    try:
        from mutagen import File as MutagenFile

        source = filename
        if file_bytes:
            source = io.BytesIO(file_bytes)
            source.name = filename
        meta = MutagenFile(source)
        if meta is not None:
            title = meta.get("TIT2") or meta.get("\u00a9nam")
            artist = meta.get("TPE1") or meta.get("\u00a9ART")
            if title or artist:
                return {
                    "track_id": f"id3_{abs(hash((str(title), str(artist)))) % 10**8}",
                    "title": str(title) if title else Path(filename).stem,
                    "artist": str(artist) if artist else "Unknown Artist",
                    "cover_art_url": None,
                    "source": "id3",
                    "confidence": 0.5,
                }
    except Exception as exc:
        log.warning("ID3 fallback failed (%s): %s", filename, exc)

    # 3) Last resort: filename ---------------------------------------------
    return {
        "track_id": f"local_{abs(hash(filename)) % 10**8}",
        "title": Path(filename).stem,
        "artist": "Unknown Artist",
        "cover_art_url": None,
        "source": "unknown",
        "confidence": 0.0,
    }