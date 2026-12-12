# Projects

Each project belongs in its own top-level directory:

- [`machine-vision/`](machine-vision/README.md) — Festival Crowd Intelligence.
- [`live-music-translation/`](live-music-translation/docs/ARCHITECTURE_AND_PLAN.md) — real-time live music lyrics, track identification, and English/Romanian translation.
- `webapp/` — Beach Please festival web application.

## Live Music Translation

The standalone booth service first looks for synced lyrics through LRCLIB. When no reliable match is available, it falls back to vocal separation and Whisper transcription, then translates any detected language through the local LLM with an Argos offline fallback.

To start it on Windows, install the backend dependencies and run [`start_all.bat`](live-music-translation/backend/start_all.bat). The temporary UI and API are then available on `http://localhost:8090`.
