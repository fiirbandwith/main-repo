# Festival Live DJ Booth Lyrics & Translation Service — Architecture & Implementation Plan

## 1. Executive Summary
This document defines the architecture, API contracts, local AI hardware mapping, and implementation plan for a standalone **Live DJ Booth Lyrics & Translation Microservice** (`booth-translator-service`). 

Designed for a festival hackathon, the service simulates a live DJ booth audio feed using `.wav` or `.mp3` files, isolates vocals in real time, identifies the playing track and artist, transcribes lyrics, and translates them into **English (`en`)** and **Romanian (`ro`)**. It ships with a lightweight temporary UI for immediate testing while exposing a clean, documented REST + WebSocket contract so AI coding agents can seamlessly integrate it into the main festival web application.

---

## 2. Local AI Stack Mapping (`C:\AI_Portable`)

The backend runs 100% locally on Windows CUDA hardware using the existing assets in `C:\AI_Portable`.

### Hardware & VRAM Allocation Strategy
To avoid CUDA Out-Of-Memory (OOM) errors when running vocal separation, speech-to-text, and LLM inference simultaneously on a single GPU, we pair a fast quantized 2B–3B LLM with `faster-whisper` and ONNX vocal separation.

| Pipeline Stage | Local Asset (`C:\AI_Portable`) | Runtime / Python Library | Est. VRAM | Target Latency |
| :--- | :--- | :--- | :--- | :--- |
| **1. DJ Stream Simulation** | Uploaded `.wav` / `.mp3` files | `soundfile` / `pydub` / `ffmpeg` | 0 MB | Real-time (1.0x) |
| **2. Song & Artist ID** | Raw mixed audio (12s snippet) | `shazamio` + `mutagen` (ID3 fallback) | 0 MB | ~1.2 s (once/track) |
| **2b. Synced lyrics** | [LRCLIB](https://lrclib.net) by title, artist and duration (±5 s) | `httpx` | 0 MB | ~1 s (once/track) |
| **3. Vocal Isolation** | `models\UVR-MDX-NET-Voc_FT.onnx` | `audio-separator` (`onnxruntime-gpu`) | ~1.2 GB | ~0.6 s / 6s chunk |
| **4. Speech-to-Text** (only without synced lyrics) | `large-v3-turbo` (multilingual; falls back to `models\models\whisper-base-en\`) | `faster-whisper` (`float16` CUDA) | ~1.6 GB | ~1 s / 10s window |
| **5. Lyric Cleanup & EN/RO MT** | `models\gemma-4-E2B-it-Q4_K_M.gguf` *(or `Hy-MT3-1.8B-Q4_K_M.gguf`)* | `engine\llama-server.exe` (`--port 8080`) | ~2.2–3.4 GB | ~0.25 s / line |
| **6. Offline Translation Fallback** | `models\en_ro.argosmodel` | `argostranslate` (CPU) | 0 MB | ~0.05 s / line |

### Critical Asset Notes
1. **Whisper model:** set `WHISPER_MODEL` to a CTranslate2 folder or a faster-whisper model name (`large-v3-turbo` is downloaded on first run). `WHISPER_DEVICE` defaults to `cuda`. `LLM_MODEL_PATH`, `LLAMA_SERVER_URL` and `LLAMA_API_KEY` override the LLM settings (`LLAMA_API_KEY` is required when llama-server runs with `--api-key`, otherwise translation falls back to offline mode and the UI shows "Traducere indisponibilă").
2. **Recommended `llama-server.exe` Launch Command:**
   ```bat
   C:\AI_Portable\engine\llama-server.exe ^
     -m C:\AI_Portable\models\gemma-4-E2B-it-Q4_K_M.gguf ^
     --n-gpu-layers 99 -c 8192 --port 8080 --parallel 2
   ```

---

## 3. Real-Time Streaming Architecture

```text
[DJ Booth Simulator (.wav/.mp3)]  ── playhead at 1.0x
       │
       ▼
[TrackIdentifier]  shazamio (0s, then 30s) -> ID3 tags -> filename
       │           emits `track_detected`; playback waits at most ID_WAIT_SEC (3s)
       │           for it, identification keeps running in the background
       ▼
[LyricsProvider]   LRCLIB synced lyrics, duration within 5s
       │
       ├── found ──► send each line when the playhead reaches it
       │             (whole song translated ahead, 15 lines per LLM call)
       │
       └── not found / not yet ──► 10s window / 2s overlap, look-ahead producer
                         processes windows up to PROCESS_AHEAD_SEC (20s) ahead of the playhead:
                         UVR vocals -> resample 16k mono -> faster-whisper (any language)
                         hallucination filter + overlap dedup
                         -> one batch LLM translation per window (missing lines retried concurrently)
                         consumer emits each line when the playhead reaches its timestamp
                         late synced-lyrics match before the first ASR line -> switch to LRC
                         from the current playhead (lines that already ended are skipped)
       ▼
[Translator]       llama-server -> EN + RO; Argos (English sources only) as fallback
       ▼
[WebSocket Hub]    ws://localhost:8090/ws/v1/live-lyrics?stage_id=main-stage
```

Latency knobs (`backend/app/config.py`, env-overridable):

| Variable | Default | Effect |
| :--- | :--- | :--- |
| `ID_WAIT_SEC` | `3.0` | Longest playback waits for Shazam/LRCLIB before starting the ASR path. |
| `PROCESS_AHEAD_SEC` | `20.0` | How far ahead of the playhead UVR + Whisper may run. Lower it on slower GPUs; if the GPU falls behind, lines are emitted as soon as they are ready. |
| `CHUNK_SEC` | `10.0` | ASR window length (`STRIDE_SEC = CHUNK_SEC - OVERLAP_SEC`). |

---

## 4. Repository Structure

```text
festival-live-lyrics/
├── backend/                          # Standalone FastAPI microservice
│   ├── app/
│   │   ├── main.py                   # App entrypoint, CORS, startup/shutdown hooks
│   │   ├── config.py                 # C:\AI_Portable paths, ports, chunk settings
│   │   ├── schemas.py                # Pydantic v2 REST & WebSocket payload models
│   │   ├── api/
│   │   │   ├── routes_booth.py       # POST /simulate, POST /stop, GET /state
│   │   │   └── ws_lyrics.py          # WS /ws/v1/live-lyrics connection manager
│   │   └── services/
│   │       ├── booth_simulator.py    # 1.0x real-time PCM streamer & sliding window
│   │       ├── song_identifier.py    # shazamio + mutagen fallback
│   │       ├── vocal_separator.py    # UVR-MDX-NET-Voc_FT.onnx wrapper
│   │       ├── transcriber.py        # faster-whisper wrapper
│   │       └── translator.py         # OpenAI-compatible llama-server client + Argos
│   ├── requirements.txt
│   └── start_all.bat                 # Launches llama-server (8080) + FastAPI (8090)
├── temp-ui/                          # Disposable single-page hackathon UI
│   ├── index.html                    # DJ Booth Simulator + Live Attendee Preview
│   └── app.js                        # Fetch + WebSocket client
└── docs/                             # Integration docs for main festival webapp
    ├── ARCHITECTURE_AND_PLAN.md      # This file
    ├── AGENTS.md                     # Instructions for AI coding agents
    └── openapi.json                  # Exported FastAPI OpenAPI schema
```

---

## 5. Canonical API & WebSocket Specification

Base HTTP URL: `http://localhost:8090`  
Base WebSocket URL: `ws://localhost:8090`

**Trusted-network-only:** The organizer queue upload and control routes are
unauthenticated. Do not expose this service or these endpoints to the public
internet. Persisted metadata and uploaded audio default to
`backend/data/music_queue` (`backend/data/` is gitignored); set `MUSIC_QUEUE_DIR`
to use another directory. Keep an override outside the repository or add its
path to the relevant ignore rules.

### 5.1 REST Endpoints

#### Persistent organizer music queue
The queue is scoped and ordered per `stage_id`. Poll
`GET /api/v1/booth/queue?stage_id=main-stage` for state; the response is
`{"stage_id":"main-stage","items":[...]}`. Each item has the exact shape
`{id, stage_id, filename, status, position, duration_sec, playback_speed,
audio_url, created_at}`. `id` is a stable UUID hex string; `position` is
zero-based in that stage's returned list. The audio URL is
`/api/v1/booth/queue/{item_id}/audio`; it resolves an item ID from queue
metadata and never accepts a caller-supplied filesystem path.

| Method | Path | Request |
| :--- | :--- | :--- |
| `GET` | `/api/v1/booth/queue?stage_id=<id>` | No body; returns ordered items |
| `POST` | `/api/v1/booth/queue` | Multipart `file`, `stage_id` (default `main-stage`) |
| `PATCH` | `/api/v1/booth/queue/order` | JSON `{"stage_id":"main-stage","item_ids":["<id>","<id>"]}` (IDs from item `id`) |
| `DELETE` | `/api/v1/booth/queue/{item_id}?stage_id=<id>` | No body |
| `POST` | `/api/v1/booth/queue/start` | JSON `{"stage_id":"main-stage","item_id":"<optional id>","playback_speed":1.0}` |
| `POST` | `/api/v1/booth/queue/{item_id}/restart` | JSON `{"stage_id":"main-stage","playback_speed":1.0}`; immediately restarts a completed item if the stage is idle |
| `POST` | `/api/v1/booth/queue/stop` | JSON `{"stage_id":"main-stage"}` |
| `POST` | `/api/v1/booth/queue/skip` | JSON `{"stage_id":"main-stage"}` |
| `GET` | `/api/v1/booth/queue/{item_id}/audio` | No body; streams stored MP3/WAV |

Uploads accept MP3/WAV only, validate file signature and decode, and are limited
to 250 MiB. The reorder body must contain every currently queued `item_id`
exactly once; playing/completed entries are not reorderable. Starting with an
`item_id` promotes that queued item to the next position. Speed is 0.25–4.0.
Only one item may play per stage. Natural completion marks it completed and
starts the next queued item. Stop leaves it queued; skip marks it completed and
starts the next. Completed items/files remain until explicitly removed. After
a process restart, an interrupted playing entry returns to queued for manual
restart; completed entries remain completed. Queue metadata is persisted in
`queue.json` and atomically replaced on updates, while audio files are stored
under the configured queue directory with generated UUID filenames. Use the
item's **Repornește** control (or the restart endpoint above) to play a completed
item again without re-uploading it.

#### `POST /api/v1/booth/simulate`
Uploads a `.wav` or `.mp3` file and starts streaming it at `playback_speed` as if coming live from the DJ booth mixer.
- **Content-Type:** `multipart/form-data`
- **Form Fields:**
  - `file`: Audio file (`.wav` or `.mp3`, required)
  - `stage_id`: String (default: `"main-stage"`)
  - `playback_speed`: Float (default: `1.0`; set `2.0` for fast hackathon demos)
- **Response (`200 OK`):**
  ```json
  {
    "status": "streaming",
    "stage_id": "main-stage",
    "filename": "avicii_levels.mp3",
    "duration_sec": 198.4,
    "playback_speed": 1.0
  }
  ```

#### `POST /api/v1/booth/stop`
Stops active playback simulation for a stage and flushes buffers.
- **Body (`application/json`):** `{"stage_id": "main-stage"}`
- **Response (`200 OK`):** `{"status": "stopped", "stage_id": "main-stage"}`

#### `GET /api/v1/booth/audio?stage_id=main-stage`
Returns the file being streamed (`audio/mpeg` or `audio/wav`) so attendees can optionally hear it in
sync with the lyrics; `404` when nothing is playing. Seek to `position_sec` from `/state` and play at
`playback_speed`.

#### `GET /api/v1/booth/state?stage_id=main-stage`
Hydrates initial UI state when a festival attendee opens the live lyrics page mid-song.
- **Response (`200 OK`):**
  ```json
  {
    "stage_id": "main-stage",
    "is_playing": true,
    "position_sec": 51.3,
    "playback_speed": 1.0,
    "current_track": {
      "track_id": "shz_9841231",
      "title": "Levels",
      "artist": "Avicii",
      "cover_art_url": "https://...",
      "source": "shazamio",
      "confidence": 0.96
    },
    "recent_segments": [
      {
        "segment_id": "seg_0014",
        "track_id": "shz_9841231",
        "start_sec": 42.0,
        "end_sec": 48.0,
        "detected_language": "en",
        "raw_transcript": "oh sometimes i get a good feeling",
        "translations": {
          "en": "Oh, sometimes I get a good feeling",
          "ro": "Oh, uneori am un sentiment bun"
        },
        "latency_ms": 1140
      }
    ],
    "health": {
      "llama_server": "ok",
      "whisper": "ok",
      "uvr": "ok"
    }
  }
  ```

### 5.2 WebSocket Stream (`WS /ws/v1/live-lyrics?stage_id=main-stage`)

All server-to-client messages follow a strict discriminated union envelope keyed by `"type"`.

#### Event 1: `track_detected`
```json
{
  "type": "track_detected",
  "stage_id": "main-stage",
  "timestamp_ms": 1797173040000,
  "payload": {
    "track_id": "shz_9841231",
    "title": "Levels",
    "artist": "Avicii",
    "cover_art_url": "https://...",
    "source": "shazamio",
    "confidence": 0.96
  }
}
```

#### Event 2: `lyric_segment`
```json
{
  "type": "lyric_segment",
  "stage_id": "main-stage",
  "timestamp_ms": 1797173046200,
  "payload": {
    "segment_id": "seg_0014",
    "track_id": "shz_9841231",
    "start_sec": 42.0,
    "end_sec": 48.0,
    "detected_language": "en",
    "raw_transcript": "oh sometimes i get a good feeling",
    "translations": {
      "en": "Oh, sometimes I get a good feeling",
      "ro": "Oh, uneori am un sentiment bun"
    },
    "latency_ms": 1140,
    "lyrics_source": "lrc",
    "translation_source": "llm"
  }
}
```

#### Event 3: `stage_status`
```json
{
  "type": "stage_status",
  "stage_id": "main-stage",
  "timestamp_ms": 1797173052000,
  "payload": {
    "state": "instrumental",
    "message": "Instrumental break / DJ drop"
  }
}
```

---

## 6. LLM Translation Prompt & JSON Schema (`translator.py`)

When `TranslatorWorker` calls `http://localhost:8080/v1/chat/completions`, use the following system prompt and JSON mode to guarantee deterministic, low-latency bilingual output:

- **System Prompt:**
  > See `SYSTEM_PROMPT` in `backend/app/services/translator.py`: any source language to EN and RO, JSON only. Reasoning is disabled per request (`enable_thinking: false`).

---

## 7. Temporary Hackathon UI (`temp-ui/`)

Served directly by FastAPI at `GET /` with zero frontend build step:
- **Left Column — DJ Booth Control:** File dropzone (`.wav`, `.mp3`), stage dropdown (`Main Stage`, `Techno Tent`), playback speed selector (`1.0x Real-Time`, `2.0x Fast Demo`), Stop button, and live stage latency telemetry (`UVR ms`, `Whisper ms`, `LLM ms`).
- **Right Column — Festival Attendee Live Screen:** Mobile viewport card showing **Now Playing** (album art, song title, artist, detection badge), language display switch (`Bilingual EN + RO`, `Romanian Only`, `English Only`), and an auto-scrolling lyric teleprompter.

---

## 8. Agent Integration Guide (`docs/AGENTS.md`)

Include the following rules in `docs/AGENTS.md` so AI coding agents can integrate this service into the main festival webapp cleanly:

1. **Decoupled Service Boundary:** Never bundle Python audio/ML dependencies into the main festival webapp. Interact strictly via `NEXT_PUBLIC_LYRICS_API_URL` (`http://localhost:8090`) and `NEXT_PUBLIC_LYRICS_WS_URL` (`ws://localhost:8090`).
2. **Hydrate Before Subscribing:** When mounting the Stage Live Lyrics component, call `GET /api/v1/booth/state?stage_id=<id>` first so users immediately see the active song and recent lines, then open `WS /ws/v1/live-lyrics?stage_id=<id>`.
3. **Deduplication & Reconnection:** Deduplicate incoming `lyric_segment` events by `payload.segment_id`. Reconnect WebSockets using exponential backoff (`1s -> 2s -> 4s -> max 10s`).
4. **Track Transitions:** When `track_detected` arrives with a new `payload.track_id`, update the Now Playing header and insert a visual track divider in the lyric feed.
5. **Instrumental States:** When `stage_status` has `payload.state === "instrumental"`, display an ambient audio pulse animation rather than freezing on old lyrics.

---

## 9. Hackathon Execution Checklist

- [x] **Phase 1 — Environment & Smoke Test:** Create Python 3.11 venv, install `fastapi`, `uvicorn[standard]`, `faster-whisper`, `audio-separator[gpu]`, `shazamio`, `mutagen`, `soundfile`, `httpx`, `argostranslate`. Verify `llama-server.exe` responds on port `8080`.
- [x] **Phase 2 — Core AI Workers:** Implement `song_identifier.py`, `vocal_separator.py`, `transcriber.py`, and `translator.py` in `backend/app/services/` and verify end-to-end processing on a 15-second `.mp3` sample.
- [x] **Phase 3 — Real-Time Chunker & WebSocket Hub:** Implement `booth_simulator.py` (10s window / 2s overlap at 1.0x speed) and connect it to `routes_booth.py` and `ws_lyrics.py`.
- [x] **Phase 4 — Temp UI & Docs Export:** Build `temp-ui/index.html` + `temp-ui/app.js`, export `docs/openapi.json` from FastAPI, and commit `docs/AGENTS.md` for main webapp integration.