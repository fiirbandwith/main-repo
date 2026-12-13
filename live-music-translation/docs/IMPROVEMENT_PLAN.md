# Improvement Plan: clearer lyrics, working translation, audible playback

## Problems
- **Lyrics garbled or missing:** `whisper-base-en` is small and English-only, repeated choruses are
  deduplicated away, 6 s windows cut words, linear resampling muddies audio, default VAD drops singing.
- **No translation:** LLM failures fall back to Argos silently; non-English songs are never translated.
- **Can't hear the song:** the UI uploads the file but never plays it.

## Decisions
- Backend runs on the ASUS PC (models in `C:\AI_Portable`).
- Real synced lyrics (LRCLIB) when the song is known, upgraded Whisper as fallback.
- Songs in any language; output EN + RO.
- True live playback: Whisper lines lag the audio; LRCLIB lines appear on time.

## Phase 1: synced lyrics and song ID
- [x] Env-configurable settings (`config.py`), `lyrics_source` / `translation_source` fields (`schemas.py`).
- [x] New `services/lyrics_provider.py`: LRCLIB `/api/get` then `/api/search`, LRC parsing,
      reject matches whose duration differs by more than 5 s.
- [x] `song_identifier.py`: second Shazam attempt at 30 s; ID3 fallback reads the uploaded bytes.

## Phase 2: transcription and booth loop
- [x] Multilingual `large-v3-turbo` (fallback: local base model), sung-vocal VAD, hallucination filter,
      detected language.
- [x] 10 s windows / 2 s overlap, processed only once "played"; padded vocal separation;
      `resample_poly`.
- [x] Time-based overlap dedup so choruses repeat.
- [x] Emit LRC lines on their timestamps and skip UVR/Whisper for those tracks.

## Phase 3: translation
- [x] Any language -> EN + RO prompt, LLM thinking disabled, tolerant JSON parsing.
- [x] Whole-song translation in chunks for LRC lyrics, per-line fallback.
- [x] Argos only for English sources; every line says `llm`, `argos` or `none`.

## Phase 4: UI
- [x] Audio player synced to the stream, per-line timestamp, lag and source badges.
- [x] Replay a line's audio; highlight the current line.

## Phase 5: tests and docs
- [x] Unit tests for the new logic (`backend/tests/test_pipeline.py`).
- [x] Update `ARCHITECTURE_AND_PLAN.md`, `AGENTS.md`, `openapi.json`; drop the duplicate root plan.

## Addendum (2026-12): ASR latency
- [x] Look-ahead ASR pipeline: windows are processed up to `PROCESS_AHEAD_SEC` ahead of the
      playhead and lines are emitted on their timestamps (was ~10–15 s late).
- [x] One batch LLM translation per ASR window; missing lines retried concurrently.
- [x] Bounded identification wait (`ID_WAIT_SEC`): unmatched songs start the ASR path after 3 s
      instead of stalling up to ~30 s; a late synced-lyrics match before the first ASR line
      switches to LRC from the current playhead.
- See [`docs/plan.md`](../../docs/plan.md) for the full plan.

## End-to-end check (ASUS PC)
Run `backend\start_all.bat`, open http://localhost:8090 and try a well-known English song, a
non-English song and a remix/unknown track.
