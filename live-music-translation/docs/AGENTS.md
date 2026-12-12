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
- `lyrics_source`: `lrc` (real synced lyrics, on time) or `asr` (speech-to-text; arrives up to
  about 10s plus processing after it was sung).
- `translation_source`: `llm`, `argos` or `none`. With `none`, `translations.en` / `ro` may be empty:
  show `raw_transcript`.
- `detected_language`: ISO 639-1 code, or `und` when unknown.

## 4. Track Transitions
When a `track_detected` event arrives with a new `payload.track_id`:
- Update the Now Playing header (title, artist, cover art, source badge).
- Insert a visual track divider in the lyric feed.

## 5. Instrumental States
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
| GET | `/healthz` | Liveness probe |

Full machine-readable contract: [`openapi.json`](./openapi.json).
Architecture rationale: [`ARCHITECTURE_AND_PLAN.md`](./ARCHITECTURE_AND_PLAN.md).