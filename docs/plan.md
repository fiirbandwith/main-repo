# Plan: Speed up live-music-translation (window lag + translation latency)

> **Status (2026-12-13):** Phases 1–4 are **implemented**; Phase 5 (manual end-to-end check) is pending.
> - **Phase 1** (look-ahead processing pipeline) shipped in commit `fe552ef` — `_play_transcribed` is a producer/consumer split bounded by `PROCESS_AHEAD_SEC`; covered by `LookaheadPipelineTests` in `backend/tests/test_pipeline.py`.
> - **Phase 2** (batch translation per window) is implemented on top: `_process_window` makes one `translator.translate_batch` call per window, retries lines missing from a partial result concurrently via `asyncio.gather`, and keeps Argos/`none` fallback semantics and `translation_source` reporting unchanged; covered by `BatchWindowTranslationTests`.
> - Full backend suite green: `python -m unittest discover tests` from `live-music-translation/backend` (23 tests, no GPU models needed).
> - **Phase 3** (bounded identification wait): `_run` waits for `_id_task` at most `ID_WAIT_SEC`; a late synced-lyrics match switches to `_play_synced(from_sec=playhead)` only if no ASR line was emitted yet (the consumer wakes early on `_lrc_ready`); covered by `BoundedIdentificationWaitTests`.
> - **Phase 4** (docs): `live-music-translation/docs/ARCHITECTURE_AND_PLAN.md` §3 diagram + config knobs table, `IMPROVEMENT_PLAN.md` addendum, `AGENTS.md` `asr` timing note.
> - Full backend suite: 26 tests green.
> - **Phase 5 is not yet done** (needs GPU models + llama-server on the target machine).

## Problem

For unknown tracks (ASR path — e.g. `test_audio/5GANG - FOCURI (Official Video).mp3` at 1.0x):

1. **~10–15 s lyric lag:** `_play_transcribed` in `backend/app/services/booth_simulator.py` only processed a 10 s window *after* the playhead had passed it ("a live feed can only be transcribed after it has been heard"), then added UVR + Whisper + sequential per-line LLM translation on top. Even though the audio is fully decoded in memory.
2. **Sequential translation:** every ASR line awaited its own `translator.translate_line` LLM call, one at a time, before the next was emitted.
3. **Startup block (related):** `_run` awaits the whole identification task (Shazam at 0 s, retry at 30 s, 15 s timeout each + LRCLIB) before streaming starts — for unmatched songs playback can stall ~30 s.

## Constraints (from user)

- **No model-quality trade-offs:** keep `beam_size=5`, `word_timestamps=True`, UVR separation, `large-v3-turbo`, llama-server LLM translation.
- Processing **ahead of the playhead is acceptable** (file-based demo, 1.0x speed).
- Target test track: `live-music-translation/test_audio/5GANG - FOCURI (Official Video).mp3`.

## Approach — execution phases

```mermaid
graph LR
  P1[Phase 1: Look-ahead pipeline] --> P2[Phase 2: Batch translation]
  P3[Phase 3: Bounded ID wait] --> P4[Phase 4: Docs]
  P2 --> P4
  P4 --> P5[Phase 5: Manual verification]
```

### Phase 1 — Look-ahead processing pipeline (main fix) — DONE

**Files:** `booth_simulator.py`, `config.py` · **Depends on:** nothing (foundation for Phase 2)

Split `_play_transcribed` into producer/consumer:

- **Producer task:** walks windows from t=0 as fast as UVR+Whisper allow, but never gets more than `PROCESS_AHEAD_SEC` (new config, default ~20 s) ahead of the playhead. Each processed window's deduped lines (with absolute timestamps) go into an ordered buffer.
- **Consumer (playhead) loop:** paced like `_play_synced` — emits each buffered line when the playhead reaches its `start_sec`. Lyrics therefore appear **on time**; pipeline latency is hidden behind the lead.
- **Graceful degradation:** if the GPU falls behind real time, the consumer simply waits for the next buffered line (current behavior, no worse).
- **Instrumental status:** emitted when the playhead passes a processed window that produced no lines (preserves current UX, just time-shifted).
- Dedup (`_is_duplicate`, `_last_end`, `_prev_lines`) stays as-is; windows are still processed in order.
- `latency_ms` keeps reporting true processing time per window.

**Implementation notes:** dedup state is updated at *production* time (`_record_line`) since windows are processed in order; processed items (lyric lines / instrumental markers) are buffered in `stage._pending` with absolute timestamps and drained by `_consume_transcribed` at `EMIT_POLL_SEC` cadence.

**Tests:** `backend/tests/test_pipeline.py` — `LookaheadPipelineTests` (producer bounded by `PROCESS_AHEAD_SEC`; lines emitted at timestamps; instrumental fires on empty processed window).

**Exit criteria:** unit tests above pass; `python -m unittest tests.test_music_queue tests.test_pipeline` green (no GPU models needed). ✅ met.

### Phase 2 — Batch translation per window — DONE

**Files:** `booth_simulator.py`, `translator.py` · **Depends on:** Phase 1 (replaces the per-line loop inside the refactored `_process_window`)

- In `_process_window`, replace the per-line `translate_line` loop with **one `translate_batch` call** for all lines of the window (the method already existed for the LRC path).
- For lines missing from a partial batch result, retry them **concurrently** via `asyncio.gather` of `translate_line` (bounded), then emit.
- Keep the Argos/`none` fallback semantics and `translation_source` reporting unchanged.
- With look-ahead, batch latency is hidden; batching alone still cuts per-window translation from N sequential calls to ~1.

**Implementation notes:** the batch result's language code takes precedence over the ASR one; empty windows skip translation entirely; `latency_ms` is captured once per window at production time. No changes were needed in `translator.py` (`translate_batch` was reused as-is).

**Tests:** `backend/tests/test_pipeline.py` — `BatchWindowTranslationTests` (batch used once per window; missing lines retried concurrently — verified both calls in flight; full-LLM-failure still falls back per line with `"source": "none"` preserved).

**Exit criteria:** batch-translation tests pass alongside Phase 1 tests. ✅ met.

### Phase 3 — Bounded identification wait (startup) — DONE

**Files:** `booth_simulator.py`, `config.py` · **Depends on:** nothing (independent of Phases 1–2, but lands after them to avoid conflicts in `_run`)

- `_run` waits for `_id_task` only up to `ID_WAIT_SEC` (config key already present in `config.py`, default ~3 s).
- If identification finishes later and no lyric line has been emitted yet, switch to the synced-lyrics path (`_play_synced`) from that point; otherwise the ASR path continues uninterrupted.
- Keeps Shazam/LRCLIB benefits when they resolve fast, removes the 30 s stall for unmatched songs.

**Tests:** extend `backend/tests/test_pipeline.py`:

- Identification timeout starts ASR path and late LRC match switches over before first emission.

**Implementation notes:** `_identify` sets `_lrc_ready` once synced lyrics are found; until the first ASR line is shown, the consumer's wait wakes on it and `_play_transcribed` returns `True` (producer cancelled) so `_run` calls `_play_synced(from_sec=playhead)`, skipping LRC lines that already ended. Instrumental markers do not count as an emitted line.

**Tests:** `BoundedIdentificationWaitTests` — ID timeout starts ASR and a late LRC match switches before the first line; unmatched song does not stall playback; late match after the first ASR line keeps ASR.

**Exit criteria:** ID-wait tests pass; full suite still green. ✅ met.

### Phase 4 — Docs — DONE

**Files:** `docs/ARCHITECTURE_AND_PLAN.md`, `IMPROVEMENT_PLAN.md` (both under `live-music-translation/`) · **Depends on:** Phases 1–3 (documents final behavior)

- Update `live-music-translation/docs/ARCHITECTURE_AND_PLAN.md` §3 pipeline diagram + new config knobs (`PROCESS_AHEAD_SEC`, `ID_WAIT_SEC`).
- Note in `IMPROVEMENT_PLAN.md` history section (short addendum).

**Exit criteria:** docs reflect the shipped pipeline and config surface. ✅ met.

### Phase 5 — Manual verification (end-to-end) — TODO

**Depends on:** Phases 1–4

- Start backend, play `5GANG - FOCURI` at 1.0x via the queue/UI; confirm lyrics appear near their sung timestamps and `latency_ms` stays well under the lead window.

**Exit criteria:** target track plays with lyrics near their sung timestamps; no startup stall for unmatched songs.

## Live-feed mode (truly live input, no file)

The look-ahead optimization only works because the uploaded file is fully decoded in memory. With a genuinely live source (DJ line-in, stream ingest), audio arrives in real time:

- **Latency floor:** `window fill (10 s) + UVR + Whisper + batch translation` ≈ 11–12 s behind the music with current 10 s windows; ~6 s with a 5 s window config at some context-quality cost. Make `CHUNK_SEC`/`STRIDE_SEC` env-configurable so this is tunable per venue. (`CHUNK_SEC` and `PROCESS_AHEAD_SEC` are already env-configurable; `STRIDE_SEC` is derived from `CHUNK_SEC - OVERLAP_SEC`.)
- **Same producer/consumer split, different clock:** the abstraction stays — file mode paces the consumer to the playhead; live mode fills a rolling buffer from the capture and the consumer emits lines *as soon as they are ready* (no timestamp pacing possible). "Consumer waits for the buffer" (the graceful-degradation path) is exactly live behavior.
- **LRC fast path matters more live:** once identified, synced lyrics display on time regardless of source; ASR is only the unknown-track fallback. The bounded ID wait (item 3) must not gate a live feed — identification runs concurrently from the first captured seconds.
- **Backpressure policy:** if the GPU falls behind real time, the rolling buffer must not grow unbounded — drop the oldest unprocessed window and emit a `stage_status` warning (new, small).
- **Scope decision (resolved): structure-only.** This pass stays file-only, but the producer/consumer refactor keeps the audio source behind a clean boundary so a live capture (sounddevice line-in or chunk ingest) can be plugged in later without rework. No new dependencies in this pass.

## Notes / rejected options

- Rejected for quality policy (user said keep quality): `beam_size=1`, skipping UVR, smaller Whisper model, Argos-first translation.
- Throughput check: docs budget UVR ≈0.6 s and Whisper ≈1 s per 10 s window ⇒ pipeline sustains >5x real time, so a 20 s lead should hold even on slower GPUs; if it doesn't, behavior degrades gracefully to today's lag.
- Out of scope: temp-file I/O in UVR wrapper, model warm-up changes, UI changes.