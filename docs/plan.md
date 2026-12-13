# Plan: Feature #5 — Smart Line-up (favorites, overlap & delay)

> **Status (2026-12-13):** Phases 1–4 are implemented and Phase 5's self-check script is written. **Nothing has been run** (no lint, build, self-check or backend): that happens on another PC, see "Phase 5".

Source: `docs/MISSING_FEATURES.md` §5 (status 🔴, target `webapp/`), base commit `2995439` on `main`.

## Goal

1. Attendees star artists/moments and get a personal line-up.
2. The app detects overlaps between starred sets and proposes a split
   (e.g. "first 30 min at Main Stage, then Beach Stage").
3. Organizers announce a delay from `/ops` → every attendee who starred that set
   gets an instant notification, and all schedules show the new time.

## Branch (do NOT work on `main`)

- Create **`feat/smart-lineup`** from the updated `main` (`2995439`). Same naming
  as the earlier `feat/bounded-id-wait` and `feat/webapp-fci-crowd-map` branches.
- Use a separate worktree so the `main` checkout stays clean for `Update-Repositories.ps1`:
  ```powershell
  git -C C:\Users\stefa\main-repo worktree add C:\Users\stefa\Desktop\main-repo-feat-smart-lineup -b feat/smart-lineup main
  ```
- This plan lives in `docs/plan.md` (it replaces the finished live-music-translation plan, still in git history).
- One commit per phase below; open a PR `feat/smart-lineup → main` at the end. No direct pushes to `main`.

## What exists today (the gaps)

| Piece | File | Gap for #5 |
|---|---|---|
| Schedule model | `backend/app/models/schemas.py` `ScheduleItem`, `desktop-web/src/types/festival.ts`, `src/lib/types.ts` | No `id` (favorites need a stable key), no duration (overlap needs an end), no delay field |
| Organizer CMS | `components/windows/ProgramWindow.tsx`, `PUT /api/v1/cms` | Whole-document save only; no "announce delay" action |
| Realtime | `/ws/ops` + `ws/manager.py` | Ops-only channel that also streams CCTV ticks; the public site has no socket |
| Public schedule | `components/sections/ScheduleSection.tsx`, `GET /api/festival` | Read-only table, keyed by `time` (breaks when two sets share a time) |
| Storage | Supabase `festival_cms_state.schedule` is `jsonb` | None: new fields fit without a migration |

## Phases

### Phase 1: Data model (backward compatible) — DONE
- `ScheduleItem` (Pydantic + both TS types) gains:
  - `id: str`: auto-filled for old data (slug of `time+title`, or uuid4) by a validator; the repository persists the ids once on load.
  - `durationMin: int = 60` (5–600).
  - `delayMin: int = 0` (0–240).
- Update `DEFAULT_SEED` (repository.py) and `FESTIVAL_DATA` (lib/data/festival.ts) with ids and durations.
- Add a shared time helper: festival-night minutes, where times before 06:00 count as the next day (`01:45` → 25:45). `effectiveStart = time + delayMin`, `end = effectiveStart + durationMin`.

### Phase 2: Backend delay flow — DONE
- `POST /api/v1/cms/schedule/{item_id}/delay`, body `{ delayMin, note? }`: updates the item, saves, broadcasts `CMS_UPDATED` on `/ws/ops`, and sends a `SCHEDULE_DELAY` event `{ itemId, title, place, originalTime, newStart, delayMin, note, at }`.
- `PUT /api/v1/cms`: diff the old and new schedule and send `SCHEDULE_DELAY` for any item whose effective start changed, so editing the time field also notifies.
- New lightweight **`/ws/public`** (a second `ConnectionManager` instance) that only carries `SCHEDULE_DELAY` and `SCHEDULE_UPDATED` (the schedule only). Public clients never receive CCTV or AI data.
- Document the endpoint and events in `shared/contracts.json`.

### Phase 3: Organizer UI (`/ops` → Program Concerte) — DONE
- `ProgramWindow`: a "Durată (min)" field, quick delay buttons `+5 / +10 / +15 / +30 / Reset` that call the delay endpoint right away (no Publish needed), a badge showing the original and new time, HH:MM validation, `crypto.randomUUID()` ids for new rows, and React keys by `id`.
- Toast confirmation through the existing `showToast` in `ops/page.tsx`.

### Phase 4: Attendee UI (public site) — DONE
New module `desktop-web/src/components/features/smart-lineup/`:
- `lineup.ts`: pure functions `toFestivalMinutes`, `effectiveWindow`, `detectConflicts(favorites)`, `suggestSplit(a, b, walkMin)`.
  - Split rule: in the overlap `[max(startA,startB), min(endA,endB)]`, stay at A until the overlap midpoint, walk (5 min default), then catch the rest of B. If one set fully contains the other, watch the shorter one fully and the rest of the longer one. Same stage plus overlap is a data error: flag it and don't suggest.
  - For 3+ overlapping favorites: sweep in start order and apply the pairwise rule to each adjacent pair.
- `useFavorites.ts`: favorite ids in `localStorage` (try/catch; works without it). No accounts.
- `usePublicSchedule.ts`: starts from the server props, subscribes to `/ws/public` with the same reconnect pattern as `useOpsSocket`, and applies delays live.
- `MyLineupSection.tsx`: the personal timeline, conflict cards with the suggested split, and delay badges.
- Notifications: on `SCHEDULE_DELAY`, notify **only if the id is in the user's favorites**. Use an in-page toast always, plus the browser `Notification` API if the user opted in. This meets "notify everyone who has the artist in their list" without storing favorites on the server.
- `ScheduleSection`: a star toggle per row, rows keyed by `id`, and delay badges. Becomes live through the hook.
- `page.tsx` + `navigation.ts`: add a "Line-up-ul meu" section and a nav item. These are shared files, so this branch is their only owner while it is open.

### Phase 5: Verification & handoff — SCRIPT WRITTEN, CHECKS NOT RUN

**READY_FOR_MANUAL_TEST.** On the PC with the backend, from `webapp/beach-please-ops/`:

```powershell
cd backend; pip install -r requirements.txt; python run.py
```
```powershell
cd desktop-web; npm install; npm run lint; npm run build; npm run dev
```
```powershell
cd desktop-web; node --experimental-strip-types src/components/features/smart-lineup/lineup.check.mjs
```

No new environment variables: `/ws/public` is derived from `NEXT_PUBLIC_WS_URL` (default `ws://localhost:8000/ws/ops`).
Note: browser tabs share `localStorage`, so the "tab without the favorite" below must be a private window or another browser.
The delay endpoint, like the existing `PUT /api/v1/cms`, has no authentication.

Checks:

- `npm run lint` and `npm run build` in `desktop-web`.
- Small self-check script for `lineup.ts` (overlap, containment, after-midnight, same stage, 3-way). The repo has no test runner, so don't add a framework just for this.
- Run the main backend locally if its deps install: `GET /api/festival` returns ids and durations; the delay endpoint sends `SCHEDULE_DELAY` on `/ws/public`. Two browser tabs: star a set in tab A, announce a delay in `/ops`, and tab A gets the toast while a tab without the favorite gets nothing.
- Report `READY_FOR_MANUAL_TEST` per `docs/REPO_MAP_AND_INTEGRATION.md`, then open the PR.

## Out of scope (note in PR)
- Push notifications while the site is closed (needs a service worker, VAPID keys and server-side subscriptions).
- Mobile app (`mobile-app/`) favorites. It can later subscribe to `/ws/public` the same way.
- Organizer view of how many users starred a set (would need server-side favorites).
- #7 Social Line-up Sharing. It builds on this module's favorites; do it as a separate branch after this merges.
