"""Real time-synced lyrics from LRCLIB (https://lrclib.net) for identified tracks."""
from __future__ import annotations

import logging
import re

import httpx

log = logging.getLogger(__name__)

API = "https://lrclib.net/api"
# A bigger gap means the upload is a remix/edit and the timestamps will not fit.
MAX_DURATION_DIFF_SEC = 5.0
# Music-video uploads can include a longer outro than the catalog track.
MAX_TRAILING_AUDIO_SEC = 20.0

_STAMP = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


def parse_lrc(lrc: str, duration_sec: float) -> list[dict]:
    """LRC text -> [{"start", "end", "text"}]. Empty text marks an instrumental gap."""
    stamped = []
    for line in lrc.splitlines():
        stamps = _STAMP.findall(line)  # one line may carry several timestamps
        text = _STAMP.sub("", line).strip()
        stamped += [(int(m) * 60 + float(s), text) for m, s in stamps]
    stamped.sort(key=lambda item: item[0])
    ends = [start for start, _ in stamped[1:]] + [duration_sec]
    return [
        {"start": start, "end": max(start, min(end, duration_sec)), "text": text}
        for (start, text), end in zip(stamped, ends)
        if start < duration_sec
    ]


def _matches(item: dict, duration_sec: float) -> bool:
    track_duration = float(item.get("duration") or 0)
    duration_difference = duration_sec - track_duration
    return bool(item.get("syncedLyrics")) and track_duration > 0 and (
        -MAX_DURATION_DIFF_SEC <= duration_difference <= MAX_TRAILING_AUDIO_SEC
    )


async def fetch_synced_lyrics(title: str, artist: str, duration_sec: float) -> list[dict]:
    """Returns parsed synced lyrics, or [] when there is no trustworthy match."""
    # "(feat. X)" / "[Remastered]" suffixes hurt matching; duration guards against remixes.
    plain_title = re.sub(r"\s*[(\[].*?[)\]]", "", title).strip() or title
    params = {"track_name": plain_title, "artist_name": artist}
    try:
        async with httpx.AsyncClient(
            base_url=API, timeout=10.0, headers={"User-Agent": "booth-translator-service"}
        ) as client:
            resp = await client.get("/get", params={**params, "duration": int(round(duration_sec))})
            found = [resp.json()] if resp.status_code == 200 else []
            if not any(_matches(item, duration_sec) for item in found):
                resp = await client.get("/search", params=params)
                resp.raise_for_status()
                found = resp.json()
        for item in found:
            if _matches(item, duration_sec):
                return parse_lrc(item["syncedLyrics"], duration_sec)
        log.info("no synced lyrics for %s - %s (%.0fs)", artist, title, duration_sec)
    except Exception as exc:
        log.warning("LRCLIB lookup failed for %s - %s: %s", artist, title, exc)
    return []
