# PLAN — Phase 3: Learning, Automation & Repair

> Context for the `Backend` and `Frontend` Phase 3 sprint tasks in `plan.md`.
> Source of truth: `ROADMAP.md` Phase 3, `CHECKPOINT.md`, `TECHNICAL.md`,
> `DATABASE_ENTITIES.md`, `backend/models.py`.

## Goal

Make Splitarr self-correcting: remember approved split points per show, learn a
per-show/per-season default, and offer automatic mode once confidence is high
enough. TV only. No movies, no anime review yet.

## Existing foundation (already in `backend/models.py`)

- `ShowProfile` (`series_id`, `auto_split_enabled` -1/0/1, `preference`,
  `median_fraction`, `fraction_count`).
- `SplitPointHistory` (`show_profile_id`, `split_job_id`, `selected_time`,
  `total_duration`, `fraction`, `method`, `was_correct`).
- `Series`/`Season` nullable `runtime_multiplier` / `runtime_min_delta_minutes`
  overrides (used by the runtime double-episode heuristic).
- `Episode.approved_as_is`, `override_point`, `reviewed_at`.
- Global settings store (`settings` table) via `services/settings_store.py`.

## Backend tasks

### 1. Show profiles and split-point history
- File map: `backend/services/profiles.py` (new), `backend/routers/profiles.py`
  (new), `backend/models.py` (already has tables), `backend/schemas.py`.
- Steps: create/get a `ShowProfile` per `Series`; append a `SplitPointHistory`
  row on every approve/override/mark-wrong; expose `GET /api/v1/shows/{id}/profile`.
- Tests: profile auto-created; history appended on approve and override; fractions
  computed as `selected_time / total_duration`.

### 2. Per-show auto-split toggles
- File map: `backend/routers/profiles.py`, `backend/services/settings_store.py`.
- Steps: `PUT /api/v1/shows/{id}/profile` sets `auto_split_enabled`
  (-1 never / 0 global / 1 always) and `preference`. Scanner consults the profile
  before the global `auto_split` gate.
- Tests: `always` splits without review; `never` forces review; `global` defers to
  the global toggle.

### 3. Confidence tracking from approvals and overrides
- File map: `backend/services/profiles.py`, `backend/schemas.py`.
- Steps: recompute `median_fraction` and `fraction_count` from history where
  `was_correct = true`; expose a `confidence` score (e.g. `fraction_count`).
- Tests: median updates after N approvals; overrides with `was_correct=false` are
  excluded; empty history yields null median.

### 4. Automatic mode by season after threshold (depends: 3)
- File map: `backend/services/profiles.py`, `backend/services/scanner.py`.
- Steps: when a season's accepted-selection count crosses the configured
  threshold, mark the season auto-eligible; scanner splits without review.
- Tests: below threshold stays review; at/above threshold auto-splits; threshold
  read from settings with a sane default.

### 5. Automatic mode by show after threshold (depends: 3)
- File map: same as #4, show-level aggregation.
- Steps: aggregate confidence across the show's seasons; enable show-level auto.
- Tests: show-level threshold crossing enables auto; per-season override still
  wins.

### 6. Mark-as-wrong feedback
- File map: `backend/routers/profiles.py`, `backend/services/profiles.py`.
- Steps: `POST /api/v1/episodes/{id}/mark-wrong` records `was_correct=false` and
  recomputes confidence; does not delete history.
- Tests: history row written with `was_correct=false`; confidence drops.

### 7. Re-split with concat reconstruction
- File map: `backend/services/splitter.py`, `backend/routers/queue.py`.
- Steps: `POST /api/v1/queue/{id}/resplit` with a new `selected_point`; reconstruct
  the two parts by concatenating the appropriate halves of the prior outputs
  (lossless where possible), record a child job via `parent_job_id`.
- Tests: child job created; outputs reflect the new boundary; original outputs
  preserved until the child succeeds.

### 8. Profile reset
- File map: `backend/routers/profiles.py`.
- Steps: `DELETE /api/v1/shows/{id}/profile` clears profile + history and returns
  the show to global behavior.
- Tests: history removed; auto mode reverts to global.

### Validation (Backend)
- `(validation: Backend)` sprint task runs `make check` in the sprint worktree.

## Frontend tasks

### 1. "Use Show Default" in review UI
- File map: `frontend/src/...` review modal/organisms.
- Steps: button that applies the show's learned default split point to the job.
- Tests: `tsc` build clean; button disabled when no profile default exists.

### 2. Lineage view in episode history
- Status: done. The plan item is checked.
- File map: `backend/routers/episodes.py` (`GET /api/v1/episodes/{id}/history`),
  `frontend/src/api/client.ts` (`getEpisodeHistory`), and the Split lineage
  block in `frontend/src/pages/EpisodeReview.tsx`.
- Steps: the endpoint returns every job for the episode's files oldest first
  with `parent_job_id`, so the review page lists the initial split and each
  re-split child and marks the job being viewed.
- Tests: `backend/tests/test_episode_history_api.py` (chain order and parent
  link, empty history, jobs for other files excluded, 404); frontend build
  clean.

### 3. Confidence and auto-mode indicators in review UI
- File map: show/episode review components.
- Steps: badge for auto-eligible and a confidence meter from the profile API.
- Tests: build clean; badge reflects profile state.

### 4. Re-split control in review UI (draft)
- Status: done. `POST /api/v1/queue/{id}/resplit` (task-10) is wired into
  `EpisodeReview.tsx` as a **Re-split** action; the plan item is checked.
- File map: `frontend/src/pages/EpisodeReview.tsx` (actions/confirm panel),
  `frontend/src/api.ts` (resplit call), `frontend/src/pages/EpisodeReview.tsx`
  history/lineage list for the child job.
- Steps: on a completed dual-episode job, offer a **Re-split** action with an
  editable split point pre-filled from the job's current `selected_point`; POST
  the edited `selected_point`; show the child job (`parent_job_id`) and refresh
  the queue/history when it completes.
- Guards: keep the action disabled while the job is not `completed`, while it
  already has a child, and for single-episode files (server returns 400/409; show
  the message, do not hide it).
- Tests: `tsc` build clean; resplit posts the edited point; failed resplit shows
  the server error and leaves the parent job intact.
- Implementation note: the child renders through the same review shell as any
  split job, so no new page is needed — lineage display is task 2 above.

## Acceptance

- TV only. Existing split scan/queue behavior intact.
- `make check` (89+ tests + frontend build) and `make verify-sandbox` pass.
- Local commit only; no push. Prod untouched unless a separate Safety Gate is run.

## Risks

- Re-split concat can desync A/V at the new boundary; keep `-c copy` and verify
  durations.
- Confidence thresholds are heuristic; keep them in settings and reversible.