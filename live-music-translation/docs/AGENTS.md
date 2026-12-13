# AGENTS.md — Integrating `booth-translator-service` into the Main Festival Webapp

Instructions for AI coding agents integrating this standalone microservice.

## 1. Decoupled Service Boundary
- **Never** bundle Python audio/ML dependencies into the main festival webapp.
- Interact strictly via environment-configured URLs:
  - REST: `NEXT_PUBLIC_LYRICS_API_URL` (default `http://localhost:8090`)
  - WebSocket: `NEXT_PUBLIC_LYRICS_WS_URL` (default `ws://localhost:8090`)

## 2. Hydrate Before Subscribing
When mounting the Stage Live Lyrics component:
1. Call `GET /api/v1/booth/state?stage_id=<id>` first so users immediately see
   the active song (`current_track`) and recent lines (`recent_segments`).
2. Then open `WS /ws/v1/live-lyrics?stage_id=<id>` for the live stream.

## 3. Deduplication & Reconnection
- Deduplicate incoming `lyric_segment` events by `payload.segment_id`
  (the 10s window / 2s overlap can produce near-duplicate transcripts).
- Reconnect WebSockets using exponential backoff: `1s -> 2s -> 4s -> max 10s`.
- Send `"ping"` text frames as a heartbeat; the server replies `"pong"`.

## Lyric Segment Fields
- `lyrics_source`: `lrc` (real synced lyrics, on time) or `asr` (speech-to-text; for uploaded
  files it is processed ahead and arrives near its sung timestamp, or as soon as it is ready if
  the GPU falls behind).
- `translation_source`: `llm`, `argos` or `none`. With `none`, `translations.en` / `ro` may be empty:
  show `raw_transcript`.
- `detected_language`: ISO 639-1 code, or `und` when unknown.

## Optional Music (in sync with the lyrics)
Off by default. When the attendee turns it on, and again on every `stage_status` `playing` event:
1. `GET /api/v1/booth/audio?stage_id=<id>` returns the file being streamed (404 if nothing plays).
2. Once it is loaded, read `position_sec` and `playback_speed` from `/state`, seek there and play.

Pause on `stopped`. A `playing` event is a new stream: clear the seen `segment_id`s.

## 4. Track Transitions
When a `track_detected` event arrives with a new `payload.track_id`:
- Update the Now Playing header (title, artist, cover art, source badge).
- Insert a visual track divider in the lyric feed.

## 5. Organizer Music Queue
The backend exposes a disk-persisted, stage-scoped queue at the REST base URL.
The attendee UI should poll `GET /api/v1/booth/queue?stage_id=<id>` to refresh
queue state; each item includes a stable `id`, `status` (`queued`, `playing`,
or `completed`), zero-based `position` and a safe `audio_url`. Completed entries and their
audio remain available until explicitly removed. An interrupted `playing`
entry is restored to `queued` after a service restart and must be started again.
Use `POST /api/v1/booth/queue/{item_id}/restart` to immediately replay a
completed item when the stage is idle.

**Security warning:** these queue upload and control routes have no
authentication. They are trusted-network-only and must not be exposed publicly.

| Method | Path | Request | Purpose |
| :--- | :--- | :--- | :--- |
| GET | `/api/v1/booth/queue?stage_id=` | — | Poll ordered items for one stage |
| POST | `/api/v1/booth/queue` | multipart `file`, `stage_id` | Validate and append MP3/WAV (max 250 MiB) |
| PATCH | `/api/v1/booth/queue/order` | JSON `{"stage_id":"main-stage","item_ids":["…"]}` | Reorder all queued IDs for that stage |
| DELETE | `/api/v1/booth/queue/{item_id}?stage_id=` | — | Remove entry and its stored audio |
| POST | `/api/v1/booth/queue/start` | JSON `{"stage_id":"…","item_id":"…","playback_speed":1.0}` | Start first queued item, or promote the optional queued item |
| POST | `/api/v1/booth/queue/{item_id}/restart` | JSON `{"stage_id":"…","playback_speed":1.0}` | Immediately replay a completed item when the stage is idle |
| POST | `/api/v1/booth/queue/stop` | JSON `{"stage_id":"…"}` | Stop and leave current item queued/replayable |
| POST | `/api/v1/booth/queue/skip` | JSON `{"stage_id":"…"}` | Complete current item and start the next |
| GET | `/api/v1/booth/queue/{item_id}/audio` | — | Stream stored audio by queue ID (not by path) |

Queue responses use `{"stage_id":"…","items":[...]}`; each item is shaped as
`{id, stage_id, filename, status, position, duration_sec, playback_speed,
audio_url, created_at}`. The order request's `item_ids` contains these `id`
values and must include each currently queued item exactly once;
playing/completed entries are retained in their existing slots. Start speed is limited to 0.25–4.0.
Queue data defaults to `backend/data/music_queue`; set `MUSIC_QUEUE_DIR` to
override it. The folder contains `queue.json` metadata and uploaded audio files
named by item ID. Completed statuses persist across service restarts; only an
interrupted `playing` status is recovered as `queued`. The audio URL is relative
to the service origin.

## 6. Instrumental States
When `stage_status` has `payload.state === "instrumental"`:
- Display an ambient audio pulse animation rather than freezing on old lyrics.
- Other states: `playing`, `stopped`, `error`.

## Event Envelope (all WS messages)
```json
{ "type": "track_detected | lyric_segment | stage_status",
  "stage_id": "main-stage",
  "timestamp_ms": 1797173040000,
  "payload": { } }
```

## REST Endpoints
| Method | Path | Purpose |
| :--- | :--- | :--- |
| POST | `/api/v1/booth/simulate` | Upload `.wav`/`.mp3` (multipart: `file`, `stage_id`, `playback_speed`) and start streaming |
| POST | `/api/v1/booth/stop` | Stop playback (`{"stage_id": "..."}`) |
| GET | `/api/v1/booth/state?stage_id=...` | Hydrate UI state + component health |
| GET | `/api/v1/booth/audio?stage_id=...` | Audio of the current stream |
| GET | `/healthz` | Liveness probe |

Full machine-readable contract: [`openapi.json`](./openapi.json).
Architecture rationale: [`ARCHITECTURE_AND_PLAN.md`](./ARCHITECTURE_AND_PLAN.md).