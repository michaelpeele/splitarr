# Backend Follow-ons Analysis

Date: 2026-11-20

Status: analysis complete. Runtime heuristic slice implemented locally in
`483f487`. Per-episode action APIs implemented locally in `fe23a6f`. UI action
wiring, scoped scan APIs, and scoped scan buttons are implemented locally.
Plex/Curatarr awaits a separate decision.

User sequence: proceed with backend follow-ons, document first if needed, ask
before implementation, then ask separately about promotion.

## Current state

- Local backend core metadata + scan: commit `b6bc5d5`.
- Local UI wiring to that backend: commit `8c38f05`.
- Local runtime double-episode heuristic: commit `483f487`.
- Prod `:8010` still serves the promoted placeholder-screen UI from `7b89c45`.
- Local backend, UI wiring, and runtime heuristic are not promoted.
- Scoped scan UI buttons are wired locally with an explicit `library_id`.
- `make test` passed 72 tests. `make verify-sandbox` passed on `:8011`/`:8012`.
- No push. Prod untouched by backend, UI wiring, runtime heuristic, or scoped
  scan work.

## Source of remaining scope

From `.project_documents/ROADMAP.md`:

- Episode list with runtime flags and per-episode `Approve as is`.
- Override action from the frame/thumbnail view.
- Scan buttons per episode/season/show.
- Potential double-episode flagging via runtime heuristic.

From `.project_documents/CHECKPOINT.md`:

- Runtime double-episode heuristic.
- Per-episode actions.
- Plex/Curatarr integration.

Plex/Curatarr integration is recorded but treated as a separate later design
slice. It needs its own decisions and must not be mixed into the first
follow-on implementation.

## Existing foundation

- `Series` has `approved`, `hidden`, `pending_hide`, `candidate_state`, and
  `synced_at`.
- `Episode.runtime_minutes` is parsed from TMDB raw JSON.
- `EpisodeFile` has `duration_seconds`, `last_probed_at`, `potential_double`,
  and stable `source_key` identity.
- `EpisodeFileSource` maps one file to one or more library roots.
- `ShowDetailOut` exposes seasons, episodes, runtime minutes, and files.
- Library metadata scan is include-only, one at a time, with polling, stop,
  heartbeat, and stale reclaim.
- Split scan stays separate. It can already probe duration when
  `probe_on_scan` is enabled.
- Queue APIs exist for `approve`, `reject`, `manual`, `cancel`, frames, and
  split jobs.
- UI already shows episode runtime/status and review actions. UI wiring must
  come after each backend follow-on lands.

## Follow-on 1 — runtime double-episode flagging

### Goal

Flag files whose probed duration is much longer than expected for one episode.

### Current gaps

- Library scan does not probe duration and does not set `potential_double`.
- Split scanner probe support is opt-in and belongs to the split flow.
- `EpisodeFile.potential_double` exists but has no library-side writer.
- `ShowDetailOut` does not expose an aggregated flag per episode.

### Proposed backend shape

- Add a pure helper, for example in `backend/services/runtime_heuristic.py`:
  - input: `duration_seconds`, `runtime_minutes`, multiplier, minimum delta.
  - output: flag plus reason.
- Default threshold: `> 1.5 × TMDB runtime`, from the current spec.
- Skip when TMDB runtime or probed duration is missing.
- Add a minimum delta guard, for example `>= 5 minutes`, to avoid flagging tiny
  runtime errors. Confirm this value before implementation.
- Reuse or extend the library scan so probing occurs only for selected scope.
- Store `duration_seconds`, `last_probed_at`, and `potential_double` on
  `EpisodeFile`.
- Expose file-level and episode-level flags in library show/detail schemas.

### Tests

- Pure heuristic tests: no runtime, no duration, below threshold, above
  threshold, equal threshold, tiny delta.
- Library scan test: mocked probe sets `potential_double` and
  `duration_seconds`.
- Detail API test: episode response reports aggregated flag.

### Approved decisions (2026-11-20)

- First follow-on slice: runtime heuristic only.
- Slice scope: backend and API only. No show or season override UI in this slice.
- Flag rule: actual duration is more than `1.5 × TMDB runtime` and at least
  `5` minutes longer.
- Probe scope: probe only files linked to an episode with TMDB runtime. Skip
  files that cannot be compared.
- Global threshold lives in settings. Suggested keys: `runtime_multiplier` and
  `runtime_min_delta_minutes`.
- Per-show override lives on `Series` as nullable `runtime_multiplier` and
  `runtime_min_delta_minutes`.
- Per-season override lives on `Season` as nullable `runtime_multiplier` and
  `runtime_min_delta_minutes`.
- Each level may override both fields.
- Inheritance: season override wins; otherwise show override wins; otherwise
  global settings apply. Clearing an override returns to the parent value.
- Expose the effective threshold and `potential_double` in library show/detail
  API responses.
- Out of scope: per-episode actions, scoped scans, Plex/Curatarr, Phase 3,
  promotion, push.

## Follow-on 2 — per-episode actions

### Goal

Support `Approve as is` and override from the frame/thumbnail review view.

### Current gaps

- Show-level approval exists on `Series`.
- Queue approval starts a split. There is no `Approve as is` action.
- `manual` split accepts a timestamp but does not record an override reason or
  selected source.
- No episode-level reviewed/approved flag exists.

### Proposed backend shape

- Add minimal episode-level state, likely on `Episode`:
  - `approved_as_is: bool`
  - `override_point: float` or reference to selected split point
  - `reviewed_at: datetime`
- Add endpoints under a review-capable router:
  - `POST /api/v1/episodes/{id}/approve-as-is`
  - `POST /api/v1/episodes/{id}/override`
  - optional `POST /api/v1/episodes/{id}/clear-review`
- `Approve as is` must not create a split job.
- `Override` must require an episode with an eligible split job or file.
- Reuse queue `manual` / `approve` for the split execution path where
  possible. Add review metadata after success instead of duplicating splitter
  logic.
- Keep Phase 3 out: no confidence tracking, mark-as-wrong, re-split, or
  lineage.

### Tests

- `Approve as is` sets state and creates no split job.
- Override records selected point and starts split through existing path.
- Invalid episode ID, missing runtime, and wrong job state return clear errors.
- Review state appears in show detail API.

### Approved decisions (2026-11-20)

- Implement per-episode actions next, backend and API only.
- `Approve as is` means one episode, no split needed. Mark the episode reviewed,
  set `approved_as_is`, and clear `potential_double`. Do not create a split job.
- Override is allowed only from an existing split job in `awaiting_review`.
  Reuse the queue split path and record the selected point.
- Include a clear-review endpoint in this pass. Clear `approved_as_is`, the
  override point, and the reviewed timestamp.
- Keep scoped scans, Plex/Curatarr integration, Phase 3, promotion, and push out
  of scope.
- Wait for explicit go-ahead before implementation.

### Implementation status

- Complete for backend/API in local commit `fe23a6f`.
- Endpoints: `POST /api/v1/episodes/{episode_id}/approve-as-is`,
  `POST /api/v1/episodes/{episode_id}/override`, and
  `POST /api/v1/episodes/{episode_id}/clear-review`.
- Approve-as-is cancels linked `awaiting_review` jobs and creates no split job.
- Override reuses the shared atomic split claim path.
- `make test` passed 80 tests. `make verify-sandbox` passed on `:8011`/`:8012`.
- UI action wiring, scoped scans, Plex/Curatarr, Phase 3, promotion, and push
  remain out of scope.

## Follow-on 3 — scoped library scan buttons

### Goal

Support scan actions for one episode, one season, or one show.

### Current gaps

- `POST /api/v1/libraries/{id}/scan` scans every include-only root in a
  library.
- `ScanTask.scope` already describes `episode | season | show | folder`, and
  now also `library`. No scoped metadata scan uses those values.
- One-active-scan guard is library-wide. Scoped scans must not bypass it.

### Proposed backend shape

- Add scoped endpoints:
  - `POST /api/v1/shows/{id}/scan`
  - `POST /api/v1/seasons/{id}/scan`
  - `POST /api/v1/episodes/{id}/scan`
- Resolve each scope to source keys already stored in `EpisodeFileSource`.
- Reuse library scan progress, stop, heartbeat, and stale reclaim.
- Keep `ScanTask.scope='library'` for all metadata scans. Record the requested
  target in `ScanTask.target_scope`/`target_id` and the library in `library_id`.
- Keep completed items on stop, matching the settled stop semantics.
- Resolve library from the selected source association. If a show spans more
  than one library, require a library id or apply to all active libraries.
  Confirm before implementation.

### Tests

- Show scan visits only files under that show.
- Season scan visits only that season.
- Episode scan visits only that episode.
- Scoped scans respect one-active-scan guard and stop behavior.
- Ambiguous multi-library scope returns a clear error.

### Approved decisions (2026-11-20)

- Scope for that backend slice: backend and API only. UI buttons were added in
  a later local UI pass with the same explicit-`library_id` rule.
- Require an explicit `library_id` on every scoped scan request. A missing or
  invalid library id returns a clear error. No inference from source
  association.
- Keep the existing one-global-active-scan guard. Any active scan blocks all
  other scans, scoped or library-wide.
- Scoped scans reuse `GET /api/v1/library-scans/{id}` for progress and the
  existing stop, heartbeat, and stale reclaim paths.
- Keep completed items on stop, matching settled stop semantics.
- Keep split scan and queue behavior intact. TV only. No Plex/Curatarr,
  Phase 3, promotion, or push.
- Implementation approved by user on 2026-11-20. Explicit scoped-scan constraint
  override recorded in `PROGRESS.md` Step 28.

## Follow-on 4 — Plex/Curatarr integration

### Goal

Decide later whether Splitarr should exchange metadata or library state with
Plex and Curatarr.

### Status

Record only. Do not start in the first follow-on implementation.

### Why separate

- Plex OAuth backend is still out of scope.
- Curatarr backend wiring is still out of scope.
- Curatarr has no dedicated show/season/episode entities; its model differs.
- Path mapping, permissions, and metadata ownership need explicit decisions.
- This topic can change prod integrations and needs its own Safety Gate.

### Decisions needed later

1. Plex OAuth: local token, SSO, or manual token entry?
2. Curatarr exchange: read-only metadata, library state sync, or bidirectional?
3. Which system owns show identity and hidden/candidate state?
4. Does Splitarr need path mappings for Plex-visible paths?

## Recommended implementation order

1. Runtime double-episode flagging.
2. Per-episode actions.
3. Scoped library scans.
4. Plex/Curatarr integration, only after a separate design pass.

Reasons:

- Runtime flag feeds the episode review queue and is mostly local to metadata.
- Per-episode actions depend on the flag and existing review UI.
- Scoped scans depend on stable source keys, which already exist.
- Plex/Curatarr integration has the most external risk.

## Acceptance for any follow-on implementation

- Document decisions before code when a decision is not already settled.
- Keep TV only. No movies, anime, Phase 3 learning, auto-split, confidence,
  mark-as-wrong, re-split, or lineage.
- Keep existing split scan and queue behavior intact.
- Keep prod `:8010` untouched unless a separate promotion is explicitly
  approved after a new Pre-Promotion Safety Gate.
- Run `make test` and `make verify-sandbox` on `:8011`/`:8012`.
- Sync `.project_documents/PROGRESS.md`, `ROADMAP.md`, `CHECKPOINT.md`, and
  root `README.md` as needed.
- Commit locally only. No push.

## Approval required before code

Implementation starts only after explicit user go-ahead. The first slice
requested should name which follow-ons to implement and confirm the decisions
listed above.
