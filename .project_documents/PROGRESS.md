# Splitarr — Implementation Progress Snapshot

> Point-in-time snapshot of the codebase. **Last updated: 2026-11-20, pre-alpha
> promotion verified.** Derived from the current source; refresh after each
> meaningful change.

## Phase 2 — UI-first pass (2026-11-20)

Scope: UI only, placeholder data. TV shows only. Curatarr initial format as
visual guide. No backend, TMDB client, Plex OAuth backend, Curatarr backend,
Phase 3 learning, auto-split, confidence, mark-as-wrong, re-split, or lineage.
Work stays local. No push.

- Step 1 (docs): complete. Read `AGENTS.md`, `workflow.md`, `ROADMAP.md`,
  `PROJECT_PLAN.md`, `USER_FLOWS.md`, `CHECKPOINT.md`, `PROGRESS.md`. Phase 1
  complete. Last commit `61b8805`.
- Step 2 (structure + Curatarr reference audit): complete. Splitarr frontend is
  flat: `components/` and `pages/`; `api/client.ts` exists; no `hooks/`,
  `theme/`, icon library, CSS variables, route config, or shared time/status
  utils. Palette: bg `#0d0d0d`, text `#e0e0e0`, panels `#1a1a1a`, borders `#222`,
  muted `#999`, accent `#2e7d32`. Strict TS has `noUnusedLocals` and
  `noUnusedParameters`. Backend catch-all serves `index.html`, so deep routes
  work. Curatarr has no static mockups; initial format comes from docs and
  snapshots. Useful pattern: fixed nav, bottom action bar, A–Z 2:3 poster grid,
  sticky filter strip, one card per show, icon actions, compact spacing. Curatarr
  has no Updates view and no episode/review UI. Keep Splitarr palette.
- Step 3 (Atomic Design restructure): complete. Moved flat UI into
  `components/atoms/`, `components/molecules/`, `components/organisms/`, plus
  shared `theme/`, `hooks/`, `utils/`, `navigation.ts`; kept `api/client.ts`.
  Preserved routes, behavior, user-visible strings, and comments. Centralized
  palette, status colors, time formatting, nav config, queue/scan/frame/review
  hooks. `make build` passed: `dist/assets/index-CJzLFtXD.js` 182.52 kB.
- Step 4 (mockups): complete, revised. Seven static SVG boards in
  `.project_documents/mockups/`: `library.svg`, `show-detail.svg`,
  `episode-review.svg`, `settings.svg`, `updates.svg`, `activity.svg`, `log.svg`.
  `README.md` indexes boards and records palette, responsive intent, and scope.
  Boards use placeholder TV data, Splitarr dark palette, compact type, icons,
  fixed nav, filter/action strips, 2:3 posters, and bottom action bar. Library
  nav and TV Library action now use an open-book icon like Curatarr. Episode
  review left list uses 28px rows; right review panel unchanged. Show detail
  episode list uses 30px rows. Settings shell stays. Scope text is review
  annotation only and will not ship in the final UI. Added Curatarr roadmap note
  to review Splitarr Updates page as a compact Updates reference. All SVG files
  parse as XML. PNG previews regenerated at exact SVG sizes in
  `.project_documents/mockups/screenshots/`. Temporary viewer on `:8013` was used
  for mobile review, then taken down. Recipe is in mockups `README.md`.
  No UI feature code added.
- Step 5 (mockup approval gate): complete. User approved revised static mockups
  on 2026-11-20. Scope footer is review annotation only; final UI omits it.
  Settings shell and review right-hand panel stay. No UI build started.
- Step 6 (library filter design decision): complete. Default view is
  `Candidates`; filter control is a Curatarr-style dropdown with `Candidates`,
  `All`, and `Hidden`; `All` excludes hidden and may include candidates;
  `Hidden` shows only hidden; hidden never appears in candidates or all;
  candidate and hidden are mutually exclusive. Eye action stays hide-only and
  clears candidate. `🎬` rejected as candidate icon because it implies movies
  and cannot use gray/yellow/green coding reliably. Chosen candidate icon is a
  colorable SVG with two overlapping frames: gray off, yellow candidate pending
  metadata build, green candidate ready. `library.svg` updated with the open
  dropdown, candidate states, book icons, eye/hide actions, and hidden-only
  unhide panel. All seven SVG files parse as XML. README now records filter and
  icon semantics. PNG previews regenerated at exact SVG sizes. Temporary viewer
  on `:8013` was taken down after approval.
- Step 7 (updated Library mockup approval gate): complete. User replied
  `Approved` on 2026-11-20. UI build may start. Scope footer does not ship;
  TV-only behavior stays in routes/data and placeholder state.
- Step 8 (UI build): complete. Built approved UI screens with placeholder data:
  Library, Show Detail, Episode Review, Settings, Updates, Activity, Log. Library
  defaults to `Candidates`; dropdown controls `Candidates`, `All`, `Hidden`.
  Candidate icon uses gray/yellow/green overlapping frames. Eye action hides;
  hidden view uses red eye-off unhide. Show detail uses compact episode rows.
  Episode review keeps right-hand panel, seven `-6s` to `+6s` frames, larger
  selected frame, `<<` / `>>`, and both back actions. Settings stays a UI shell
  with Plex OAuth, Updates, Activity, and Log. Routes and mock data are TV only.
  Final UI omits mockup-only scope footer. `make build` passed: `npm ci` +
  `tsc && vite build`; `dist/assets/index-DXXZ4dEz.css` 14.38 kB,
  `dist/assets/index-wPMSnV_6.js` 201.40 kB. `npm audit` reported 4 nonblocking
  vulnerabilities. No backend, TMDB, Plex OAuth, Curatarr wiring, or Phase 3.
- Step 9 (acceptance): complete. `make test` passed: 29 passed, 1 warning in
  7.05s. Warning is Starlette `anyio.abc.BlockingPortal` deprecation in
  `tests/test_api_flow.py::test_scan_creates_awaiting_review_job`.
  `make verify-sandbox` passed: `verify-sandbox: OK` on `:8011`/`:8012`.
  Matrix checks passed: `SCAN_DB_OK files=2 jobs=1`, `GUARD_MATRIX_OK cases=12`,
  `SESSION_OWNERSHIP_OK`, `OBSERVER_OK path=/media`, `WATCHDOG_SCAN_OK id=5`.
  Prod `:8010` untouched. No promotion. Docs synced. Local commit only. No push.
- Step 10 (viewer teardown + final docs sync): complete. Temporary mockup viewer
  on `:8013` was stopped with `kill 259724`; shell ended `143 (SIGTERM)` and no
  listener remains. Recipe documented in `.project_documents/mockups/README.md`.
  `ROADMAP.md`, `CHECKPOINT.md`, and root `README.md` now reflect the local
  Phase 2 UI pass. Prod `:8010` still untouched. Local commit only. No push.
- Step 11 (Pre-Promotion Safety Gate — backup + dry run): complete. New archive
  `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261120_125348-splitarr-phase2-promo/`.
  Copied `backup.sh` and `restore.sh` from the prior gate and rewrote `B` paths.
  `bash -n` passed on both scripts. Backup captured repo configs/source/data/output,
  container and image inspect JSON, and tailscale state. `sha256sum -c manifest.sha256`
  passed. DRY_RUN restore into `/tmp/opencode/splitarr-restore-mirror-20261120_125348`
  passed `diff -qr`. Inventory showed prod containers `splitarr` healthy and
  `ts-splitarr` up, `:8010` listening, health `{"status":"ok"}`, Funnel on for
  `https://splitarr.tail0307d.ts.net`, and git head `faad20c`. Prod `:8010` untouched.
  No prod switch applied during gate prep; go-ahead logged in Step 12. No push.
- Step 12 (promotion + verification): complete. User confirmed prod switch.
  Ran `docker compose up -d --build` from repo root. `splitarr` recreated and
  healthy; `ts-splitarr` unchanged. New image
  `sha256:9ad6824fadf3f09f29f1f71b78c8e9994f117a9181d7fcf5d187d8c0782e8893`.
  Old served bundle was `/assets/index-zpdW60r9.js`; new served bundle is
  `/assets/index-wPMSnV_6.js` with CSS `/assets/index-DXXZ4dEz.css`. Served hashes
  match local `frontend/dist`: JS `1b10f3c721673a7e48453b190c5d4dc7da06691401598f42cd3c2b91c2760c30`,
  CSS `57539c46210f95655d5bc899f41ce69fa1a48cdd1d2fd3f8a48e72794416c099`.
  LAN `:8010` and tailnet HTTPS both returned health `{"status":"ok"}` and index
  hash `51f21bf67f531ad891f968cb66c3b43c7941b34d58a078eeacacc0e3bb655295`.
  Deep links `/updates`, `/settings`, `/shows/alpha-station`, and `/queue`
  returned the same new index. Tailscale Funnel is on for
  `https://splitarr.tail0307d.ts.net`. No mutating E2E scan run. Docs synced.
  Local commit only. No push.
- Step 13 (backend work kickoff): in progress. User chose backend work; UI pass
  deferred to a later pass. Read `ROADMAP.md`, `TECHNICAL_SPECIFICATION.md`,
  `DATABASE_ENTITIES.md`, and `USER_FLOWS.md`. Canonical next backend items:
  TMDB client + metadata storage, episode metadata build after candidate
  selection, scan/progress jobs, metadata cache, and runtime double-episode
  flagging. Launched read-only audits of Splitarr backend patterns and reusable
  Curatarr metadata work. No backend code changed yet.
  User decisions: scan the media mount with explicit library/path filters borrowed
  from Curatarr, not an unrestricted full-mount scan; TMDB key comes from env only
  and may copy Curatarr's key pattern; hidden and candidate state persist as
  columns on `series`; first backend slice is core metadata + scan with raw JSON
  TMDB cache, parsed into needed fields so future metadata needs no bulk refetch.
  Need inspect Curatarr library/path mapping/permission implementation before code.
- Step 14 (backend analysis only): complete. Curatarr audits finished. Findings
  and minimal borrow plan recorded in
  `.project_documents/BACKEND_CORE_METADATA_SCAN_ANALYSIS.md`. User instruction:
  `Analysis only recorded in markdowns. ask before implementing`. No backend
  code, schema, API, or dependency changes. Seven product decisions answered:
  include-only library roots; show-level approval; two-phase hide with Sync;
  parse core TMDB fields and keep raw JSON; trusted single-user LAN; one scan
  with polling; keep completed items on stop. Analysis doc updated with decisions
  and implementation impact. Stop before implementation until explicit go-ahead.
- Step 15 (backend core metadata + scan implementation): complete. User gave
  explicit `Start implementation` approval. Scope: TV only, include-only library
  roots, show-level approval, two-phase hide with Sync, core TMDB fields with raw
  JSON retained, trusted single-user LAN, one scan with polling, keep completed
  items on stop. Implemented in commit `b6bc5d5`: library/root models, source-key
  associations, env-only `TMDB_KEY`, stdlib TMDB client, raw JSON cache with
  parsed-field backfill, library/show APIs, one library scan with heartbeat and
  stop, and two-phase hide with Sync. All 12 first review findings and 7 final
  review findings fixed before commit. No UI changes, no prod changes, no push.
  `make test` passed 50 tests; `make verify-sandbox` OK on `:8011`/`:8012`. Prod
  `:8010` untouched.
- Step 16 (UI wiring to backend): complete. Wired approved UI to local backend
  library/root/show/scan and split-review APIs. Kept TV-only behavior, dark
  layout, compact mobile styling, icons, and current routes. Library now uses
  real shows, library selection, candidates, two-phase hide with Sync, scan
  start/stop/progress, roots, and library create/delete controls. Show Detail
  uses backend seasons/episodes. Episode Review finds a matching split job,
  loads real frames, and gates actions on `awaiting_review`. Activity shows live
  scan progress. Settings keeps Plex shell and adds library metadata controls.
  Updates and Log remain shells. Reviewer findings fixed: unignored
  `frontend/src/data/library.ts`, reload after scan stop, detail cache clear,
  nearest selected frame, and `canReview` status gate. Review verified RESOLVED.
  `make build` passed: 70 modules, `index-5ce_0qXN.js` 221.71 kB,
  `index-CvoGYb_a.css` 17.46 kB. `make test` passed 50 tests, 1 Starlette
  deprecation warning. `make verify-sandbox` OK on `:8011`/`:8012`. Prod
  `:8010` untouched. No backend changes, no prod promotion, no push.
- Step 17 (backend follow-on analysis): complete. User said `Proceed` after UI
  wiring closeout. Backend follow-ons were documented first, as requested.
  Created `.project_documents/BACKEND_FOLLOWONS_ANALYSIS.md` covering runtime
  double-episode flagging, per-episode actions, scoped episode/season/show scans,
  and Plex/Curatarr as a separate later design slice. Analysis records current
  local state: backend `b6bc5d5`, UI wiring `8c38f05`, `make test` 50 passed,
  `make verify-sandbox` OK, prod `:8010` still placeholder UI, no push. Open
  decisions listed before implementation: threshold details and probe scope;
  exact `Approve as is` semantics and override rules; scoped-scan `library_id`,
  one-active-scan scope, and progress endpoint reuse; Plex/Curatarr ownership
  and path mapping. No backend implementation, no promotion, no push.
- Step 18 (runtime heuristic decisions): complete. User chose runtime heuristic
  as the first backend follow-on, backend and API only. Decisions recorded in
  `.project_documents/BACKEND_FOLLOWONS_ANALYSIS.md`: flag when actual duration
  is more than `1.5 × TMDB runtime` and at least `5` minutes longer; probe only
  files linked to an episode with TMDB runtime; global settings hold default
  multiplier and minimum delta; nullable per-show and per-season overrides hold
  both fields; inheritance is season > show > global; clearing an override
  returns to parent. No override UI. Per-episode actions, scoped scans,
  Plex/Curatarr, Phase 3, promotion, and push stay out of scope.
- Step 19 (runtime heuristic implementation): complete. Implemented in local
  commit `483f487`. Added pure heuristic, global settings defaults, nullable
  per-show and per-season overrides, threshold APIs, and library-scan probing
  for files linked to TMDB runtime. APIs expose effective thresholds and
  `potential_double`. Reviewer findings fixed before commit: changed-file cache
  invalidation, failed-probe flag clearing, cancellation and heartbeat during
  probe loop, and orphan-season threshold responses. Added tests for changed-file
  re-probe, failed probe, stop during probe, inheritance recomputation on rescan,
  and orphan seasons. `make test` passed 72 tests, 1 Starlette deprecation
  warning. `make verify-sandbox` OK on `:8011`/`:8012`. No UI changes, no prod
  changes, no promotion, no push.

- Step 20 (per-episode action decisions): complete. User chose per-episode
  actions as the next backend follow-on. Decisions recorded in
  `.project_documents/BACKEND_FOLLOWONS_ANALYSIS.md`: `Approve as is` means one
  episode with no split needed; mark reviewed, set `approved_as_is`, clear
  `potential_double`, and create no split job. Override is allowed only from an
  existing `awaiting_review` split job and reuses the queue split path. Add
  clear-review. No implementation, scoped scans, Plex/Curatarr, Phase 3,
  promotion, or push.
- Step 21 (per-episode actions implementation): complete. User gave explicit
  go-ahead after decision review. Backend/API only. Implemented in local commit
  `fe23a6f`: `POST /api/v1/episodes/{episode_id}/approve-as-is` marks the episode
  reviewed, sets `approved_as_is`, clears `potential_double`, cancels linked
  `awaiting_review` jobs, and creates no split job. `POST .../override` requires
  an `awaiting_review` job and reuses the shared split path with atomic job
  claim. `POST .../clear-review` resets review state. Shared split approval
  logic moved to `services/split_review.py`; queue approve/manual use the same
  claim path. Reviewer fixes added duplicate-scheduling protection and
  approve-as-is cancellation coverage. `make test` passed 80 tests, 1 Starlette
  deprecation warning. `make verify-sandbox` OK on `:8011`/`:8012`. No UI,
  scoped scans, Plex/Curatarr, Phase 3, prod promotion, or push.

## Repository layout (as captured)

```
~/ai-projects/splitarr           (repo root = /home/michaelpeele/ai-projects/splitarr)
├── .gitignore
├── .test-media/
│   └── Curious George - S01E01-02 - ... WEBRip-1080p.mkv
├── .project_documents/           (← these planning docs)
├── Dockerfile
├── README.md
├── docker-compose.yml
├── backend/
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── requirements.txt
│   ├── routers/  (folders.py, frames.py, queue.py, settings.py)
│   └── services/ (detector.py, frames.py, renamer.py, scanner.py, splitter.py, settings_store.py, watcher.py)
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.ts
    ├── tsconfig*.json
    └── src/
        ├── main.tsx, App.tsx, styles.css
        ├── api/client.ts
        ├── components/ (FrameStrip.tsx, Layout.tsx, ReviewModal.tsx, StatusBadge.tsx)
        └── pages/ (Dashboard.tsx, Queue.tsx, Settings.tsx)
```

## Backend — what is implemented

- **API server**: FastAPI app in `main.py`, CORS enabled, four routers mounted
  (`/api/v1/queue`, `/api/v1/settings`, `/api/v1/folders`, `/api/v1/frames`).
  Serves built frontend from `frontend/dist` if present. Health check at
  `/api/health`.
- **DB init**: `Base.metadata.create_all(bind=engine)` on startup.
- **Models**: all core tables defined in `models.py` (settings, watched_folders,
  series, seasons, episodes, episode_files, split_jobs, media_files,
  show_profiles, split_point_history, worker_nodes, scan_tasks).
- **Settings router**: list all, get by key, upsert by key (JSON values).
- **Folders router**: list/add/delete watched folders.
- **Queue router**:
  - list (filter by status, limit/offset)
  - get job
  - `/{id}/approve` (accepts optional `selected_time`)
  - `/{id}/reject`
  - `/{id}/manual`
  - `/{id}/cancel`
  - `POST /scan` (background scan via FastAPI BackgroundTasks)
  - `GET /scans/{id}` (progress)
  - approve/manual validate the split point synchronously (reject `<=0` and
    out-of-range) and schedule the split as a `BackgroundTask` with its own DB
    session; a rejected approval leaves the job in `awaiting_review`.
- **Scanner service**: discovers video files in watched folders; creates
  EpisodeFiles; creates SplitJobs for dual-episode filenames; `run_analysis`
  probes duration + detects split points; global `auto_split` only starts
  automatic split for `expected_episodes == 2` with detected points;
  `probe_on_scan` records duration for single-episode files; `background_scan`
  updates ScanTask progress.
- **Watcher service**: `SPLITARR_ENABLE_WATCHDOG=1` starts a debounced
  watchdog observer; gate off keeps the manual "Scan" flow only.
- **Detector service**: ffprobe duration/info, chapters, blackdetect, silence
  detect, ordered `detect_split_points`, `rank_split_points` (25%–75% band,
  dedupe, midpoint ranking, fallback), frame extraction
  (`extract_frame`, `extract_frames_around`).
- **Splitter service**: lossless `-c copy` two-part split (part 2 uses output
  seeking); validates the chosen point against the media duration; writes
  outputs to the configured output folder; raises on filename collision;
  records `MediaFile` rows; sets completed/failed.
- **Settings store**: reads `output_folder`, `auto_split`, and `probe_on_scan`
  incl. the `{"value": ...}` shape.
- **Renamer service**: filename parser (`parse_filename`, supports
  `E01E02` / `E01-E02` / `E01-02` / `E0102` and real filenames with trailing
  tags), `is_dual_episode`, `rename_output_files` to Sonarr-style.

## Frontend — what is implemented

- **App.tsx**: routes `/` (Dashboard), `/queue` (Queue), `/settings` (Settings).
- **api/client.ts**: typed fetch wrappers for queue, settings, folders.
- **Dashboard**: scan button + progress bar (polling), stat cards, recent
  activity table.
- **Queue**: job list with review modal launch.
- **ReviewModal**: shows file info, detection method, split point list, frame
  strip, manual time input; approve/reject/manual actions.
- **FrameStrip**: clickable thumbnail strip with timestamp overlays.
- **Settings**: watch folder management, output folder, detection toggles,
  auto-split and probe-on-scan toggles.

## Status (pre-alpha promotion verified — 2026-11-20)

Resolved:

- **Testing** — 29 automated tests pass in the sandbox container (parser,
  split-point ranking, and full API smoke). The real 507MB file was split
  end-to-end in the sandbox.
- **Output folder** — `splitter`/`renamer` write to the configured output
  folder (settings, else `OUTPUT_DIR`).
- **DB path / test isolation** — `backend/conftest.py` pins `DATA_DIR`/
  `OUTPUT_DIR` and imports `main` once per session.
- **Frame-serving endpoint** — `/api/v1/frames/{token}` serves extracted
  frames with a path-traversal guard; `FrameStrip` fetches the strip.
- **Folder watcher** — `watchdog` observer is wired behind
  `SPLITARR_ENABLE_WATCHDOG=1`; gate off keeps manual "Scan" only.
- **Settings behavior** — `auto_split` (global, default off) and
  `probe_on_scan` are wired and verified in the sandbox harness.
- **Production Funnel/Tailscale verification** — LAN `:8010`, tailnet HTTPS,
  Funnel, and E2E split into prod `/output` all verified after the Safety Gate.

Still open (next phase):

- **Detection speed** — `blackdetect` on a large 1080p file takes ~9 min;
  optimization deferred.
- **Per-show automation** — global `auto_split` exists; per-show toggles and
  confidence learning stay in Phase 3.
- **Library UI** — Atomic Design restructure first, then TV-only poster grid;
  mockups required before build.

## Host command mapping

- Repo root on host: `~/ai-projects/splitarr`
- Host has **no system ffmpeg/pytest** — run tests in the sandbox container
  (see `PENDING_TESTS.md`).
- Sandbox suite: `make test` → rebuild sandbox image, 29 tests.
- Sandbox frontend build: `make build`.
- Full sandbox verification: `make verify-sandbox` → gate-off/on containers on
  `:8011`/`:8012`; prod on `:8010` untouched.
- `docker compose -f docker-compose.dev.yml up -d --build` binds `:8010`; do
  not run it while prod owns `:8010`.
- Prod: `docker compose up -d --build` (Tailscale sidecar, port 8010).
- Test media: `~/ai-projects/splitarr/.test-media/`.

## Session work log — 2026-11-20

Source: handoff review plus documented next-step plan.

- Step 1 (test repair): complete.
  - Restored missing `test_frames_endpoint_serves_review_strip` header in
    `backend/tests/test_api_flow.py`. Uses
    `FrameShow.S05E11E12.mkv` and its original body.
  - API-flow file now defines 6 tests.
- Step 2 (test suite): complete.
  - `make test` rebuilt sandbox image and ran suite: `29 passed, 1 warning`.
  - `pytest --collect-only -q`: 29 tests — API flow 6, detector 6, renamer 17.
  - Count is 29, not 28: the broken review-strip body collected no test before
    Step 1. Restoring its header added one real test.
  - Risk checks passed: watcher imports and watchdog gate, auto-split guard,
    `run_split(job_id, db=None)` session ownership, probe-duration assertions.
- Step 3 (frontend build): complete.
  - `make build` passed. `dist/assets/index-zpdW60r9.js` 181.16 kB.
  - `npm audit`: 4 vulnerabilities, nonblocking.
- Step 4 (sandbox verification): complete. Prod untouched.
  - Port 8010 checked first: prod owns it (`splitarr` + `ts-splitarr`),
    `/api/health` 200. Prod not stopped. User chose 8011 for sandbox.
  - `make build-sandbox` passed. Ran two verify containers from
    `splitarr-dev-splitarr-sandbox:latest` with `--user 1000:1000`:
    `splitarr-verify-off` on 8011 (`SPLITARR_ENABLE_WATCHDOG=0`) and
    `splitarr-verify-on` on 8012 (`SPLITARR_ENABLE_WATCHDOG=1`).
    Both `/api/health` 200.
  - Settings API verified: `PUT /api/v1/settings/{key}` with
    `{"value": true}` returns `{"key":{"value":true}}`; GET matches.
    Set `probe_on_scan=true`, `auto_split=false` on both.
  - Added watched folder `/media`; `POST /api/v1/queue/scan` completed on
    both: 2 files, no error.
  - `probe_on_scan` verified in SQLite: `Show.S02E01.mkv` (single ep)
    recorded `duration_seconds=10.0` and `last_probed_at`; no `SplitJob`
    created for it. Dual-ep file got one `awaiting_review` job.
  - Auto-split guard matrix (`guard_matrix.py`, 12 cases) passed in the
    gate-off container: thread starts and status `processing` only when
    `auto_split=True`, `expected_episodes==2`, and points non-empty.
    All other cases stay `awaiting_review`, no thread.
  - Watchdog gate verified functionally: new video triggered scans only
    in the gate-on container (scans 1–5); gate-off stayed at scan 1.
    Duplicate scans from multiple inotify events observed, nonblocking.
- Step 5 (wiring review): complete.
  - `watcher.py` reviewed: module-level `manager`, `start_watchers()`,
    `stop_watchers()`, `refresh_watchers(db=None)`, gate
    `SPLITARR_ENABLE_WATCHDOG == "1"`, observer scheduled per enabled
    existing folder. `observer_check.py` passed: `OBSERVER_OK path=/media`.
  - `splitter.py:121` reviewed: `run_split(job_id, db=None)` opens its own
    `SessionLocal` only when `db is None` and closes only that session.
    `session_ownership.py` passed: `SESSION_OWNERSHIP_OK`.
- Permanent verification harness: complete.
  - User asked whether sandbox testing could be permanent; approved recommended
    plan. Added `scripts/verify-sandbox.sh` plus `scripts/verify/` checks:
    `guard_matrix.py`, `session_ownership.py`, `observer_check.py`,
    `check_scan_db.py`, `check_watchdog_scan.py`.
  - `Makefile`: added `verify-sandbox` target (`build-sandbox` then
    `bash scripts/verify-sandbox.sh`) and `.PHONY` entry. Runs gate-off/on
    containers on 8011/8012 with unique names; prod on 8010 untouched;
    cleanup via trap.
  - Old manual containers removed. `make verify-sandbox` passed:
    `SCAN_DB_OK files=2 jobs=1` (both), `GUARD_MATRIX_OK cases=12`,
    `SESSION_OWNERSHIP_OK`, `OBSERVER_OK path=/media`,
    `WATCHDOG_SCAN_OK id=5`, final `verify-sandbox: OK`.
- Step 6 (Pre-Promotion Safety Gate): green. Prod unchanged by gate.
  - Backup folder:
    `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261120_034527-splitarr-promo/`.
    Contains `backup.sh`, `restore.sh`, `files/`, `container-state/tailscale-data/`,
    `docker-inspect/`, `inventory.txt`, `manifest.txt`, `manifest.sha256`.
  - `backup.sh` passed. It backs up current repo state, including uncommitted
    `PROGRESS.md`, `ROADMAP.md`, `Makefile`, test fix, and `scripts/`.
    Host `tailscale-data` is root-owned mode 700, so Tailscale state was
    captured from the running container with `docker cp`.
  - Inventory recorded git HEAD `7935112`, dirty working tree, LAN 8010 health
    `{"status":"ok"}`, running containers/images, no-interpolate compose config,
    output ownership `michaelpeele:michaelpeele`, and Tailscale Funnel URL.
  - `sha256sum -c manifest.sha256` passed for all 135 archived files.
  - Restore dry run passed: archived `files/` copied to
    `/tmp/opencode/splitarr-restore-test`; `diff -qr` clean, 124 files.
  - Rollback note: `restore.sh` restores archived repo files but does not
    copy `container-state/tailscale-data` back into the host bind mount.
    Host `tailscale-data` persists across container removal, so rollback keeps
    Tailscale state unless that host directory is lost.
- Step 6 promotion verification: complete. Safety Gate was green first.
  - `docker compose up -d --build` rebuilt `splitarr-splitarr:latest`;
    `ts-splitarr` stayed running; `splitarr` recreated healthy.
  - LAN `http://127.0.0.1:8010/api/health` returned `{"status":"ok"}`.
  - Tailnet `https://splitarr.tail0307d.ts.net/api/health` returned HTTP 200.
  - `tailscale funnel status` showed `https://splitarr.tail0307d.ts.net
    (Funnel on)` and `/ proxy http://127.0.0.1:8000`.
  - E2E split used a fresh 60s dual-episode test file and fresh output dir
    `/output/e2e-verify-20261120-0348` to avoid old output collisions.
    Scan 3 completed 2 files; job 3 was approved at 30.0s and completed.
    Outputs: `E2E.Verify.S01E01.mkv` (30.0s) and
    `E2E.Verify.S01E02.mkv` (28.8s), both uid/gid `1000:1000` in container
    and `michaelpeele:michaelpeele` on host.
  - Temporary `output_folder` setting removed after verification;
    `GET /api/v1/settings` returned `{}`. Temporary media file removed;
    verification outputs retained as evidence.
- Step 7 (docs sync): complete.
  - `README.md`: host port `:8010`, automation behavior, permanent harness.
  - `CHECKPOINT.md`: git repo state, 29 tests, wired settings/watchdog/frames,
    2026-11-20 promotion, latest rollback path.
  - `PENDING_TESTS.md`: 29 tests, permanent `make verify-sandbox`, production
    and Safety Gate evidence.
  - `ROADMAP.md`: production deploy, frame serving, settings toggles, sandbox
    harness, and global auto-split marked done; per-show automation remains.
  - `PROGRESS.md`: stale Sprint 1 status and command mapping corrected.
- Step 8 (local commit): complete. Working tree clean. No push.

## Phase 2 — per-episode UI action wiring (2026-11-20)

- Step 22 (typed API client): complete. Extended `frontend/src/api/client.ts`
  with backend threshold types, episode review fields, `EpisodeReviewOut`, and
  typed methods for `approve-as-is`, `override`, and `clear-review`. No backend
  edits. Verification pending.
- Step 23 (episode state adapter): complete. `frontend/src/data/library.ts`
  now derives `status` from backend `potential_double` and review fields.
  Added `applyEpisodeReview` for shared state patches. No client heuristics.
  Verification pending.
- Step 24 (state layer): complete. `frontend/src/context/LibraryContext.tsx`
  now exposes `approveEpisodeAsIs`, `overrideEpisode`, and `clearEpisodeReview`.
  Each action calls the typed API, patches `shows` and cached show details from
  `EpisodeReviewOut`, clears context error on success, and rethrows on failure.
  Verification pending.
- Step 25 (Episode Review actions): complete. `frontend/src/pages/EpisodeReview.tsx`
  now wires Approve as is, Override, and Clear review to the state layer.
  Override uses the selected frame timestamp and only runs for an awaiting
  review split job. Job status refreshes after job-changing actions. Disabled
  actions carry explicit reason labels. Existing frame and queue actions stay.
  Review state chips show approved-as-is, override, reviewed, and double flags.
  Verification pending.
- Step 26 (episode rows): complete. `frontend/src/components/molecules/EpisodeRow.tsx`
  now shows approved-as-is, override point, reviewed, and potential double
  state. `frontend/src/styles.css` adds compact rows for review chips/actions.
  Verification pending.
- Step 27 (review fixes, docs sync, verification): complete. Fixed all reviewer
  findings: stale frames after job cancellation, override guard for reviewed
  episodes, and empty review-state spacing. Synced ROADMAP, CHECKPOINT, README,
  and this progress log with local UI wiring status. `make build` passed.
  `make test` passed 80 tests with 1 warning. `make verify-sandbox` passed on
  `:8011`/`:8012`. Prod `:8010` untouched and not promoted. No push.

## Phase 2 — scoped library scan backend (2026-11-20)

- Step 28 (task choice and decisions): complete. Docs had no explicit next-step
  choice. User chose backend follow-ons. Follow-ons 1 and 2 are already in
  `ac40597`. User explicitly overrode the no-scoped-scans constraint and
  approved Follow-on 3, backend/API only. Decisions: require explicit
  `library_id` for scoped scans; keep one global active scan; reuse
  `GET /api/v1/library-scans/{id}` for progress, stop, heartbeat, and stale
  reclaim. Plex/Curatarr stays out of scope. Implementation pending.

- Step 29 (implementation and verification): complete. Added nullable
  `library_id`, `target_scope`, and `target_id` to `ScanTask` with schema
  migration. Added `ScopedScanRequest` and three scoped scan endpoints. Scoped
  scans keep `scope='library'` so the shared one-active guard, progress, stop,
  heartbeat, and stale reclaim stay intact. Scoped targets resolve through
  `EpisodeFileSource` inside the explicit library. Added tests for show, season,
  and episode scope, missing/unknown library, no-files-in-library, and the
  active-scan guard. `make build` passed. `make test` passed 87 tests with 1
  warning. `make verify-sandbox` passed on `:8011`/`:8012`. Prod `:8010`
  untouched and not promoted. No push.

- Step 30 (review fixes and final verification): complete. Diff review found
  three risks. Scoped scans now include on-disk files that match the target
  show/season/episode but lack an `EpisodeFileSource` row. Test teardown now
  deletes only Series created by its fixture. Added tests for stop/cancel
  keeping completed items and for new unscanned files. `make build` passed.
  `make test` passed 89 tests with 1 warning. `make verify-sandbox` passed on
  `:8011`/`:8012`. Prod `:8010` untouched. No push.

## Phase 2 — scoped library scan UI (2026-11-20)

- Step 31 (client and state wiring): complete. `frontend/src/api/client.ts`
  now prefixes API errors with the HTTP status, so 409, 422, 404, and 400
  appear in user-visible messages. Added typed `scanShow`, `scanSeason`, and
  `scanEpisode` calls with an explicit `library_id` body. `LibraryContext`
  gained `startScopedScan(kind, targetId, libraryId)`. It validates both ids,
  never infers the library, reuses the single `scan` state, and rethrows the
  status-prefixed message for the caller.
- Step 32 (show and season controls): complete. Added season id mapping to
  `data/library.ts`. Library cards gained a compact scan icon using the
  existing `scan` glyph. Library, Show Detail show, and Show Detail season
  controls call the scoped APIs with `selectedLibraryId`. All controls disable
  while busy, without a selected library, or while any scan is active. Existing
  layouts, dark palette, and mobile sizing stay intact.
- Step 33 (episode control and errors): complete. Episode Review gained a
  compact `Scan episode` control. It uses the selected library and current
  episode id. Existing `actionError` banner shows exact 409, 422, 404, and 400
  messages. Activity keeps the shared progress panel and stop control.
- Step 34 (docs, diff review, verification): complete. Docs synced. `git diff
  --check` clean. Diff review found one Library grouping indentation issue; fixed.
  `make build` passed with bundle `dist/assets/index-DgfBCGrC.js`. `make test`
  passed 89 tests with 1 warning. `make verify-sandbox` passed on `:8011`/`:8012`
  with `verify-sandbox: OK`. Prod `:8010` untouched. No push.
- Step 35 (Safety Gate and promotion): complete. User approved promotion of
  `1948b87` to prod `:8010`. Fresh gate folder:
  `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261120_194937-splitarr-scoped-ui-promo/`.
  `backup.sh` passed. `sha256sum -c manifest.sha256` passed. `restore.sh` dry run
  copied the archive to `/tmp/opencode/splitarr-restore-test-scoped-ui`; `diff -qr`
  was clean. Inventory recorded HEAD `1948b87`, clean tree, LAN health
  `{"status":"ok"}`, running containers, no-interpolate compose, output ownership,
  and Funnel URL. `docker compose up -d --build` rebuilt `splitarr-splitarr:latest`,
  recreated `splitarr`, and kept `ts-splitarr` running. `splitarr` reached
  `healthy`. LAN and tailnet `/api/health` returned `{"status":"ok"}`. Funnel still
  proxies `/` to `http://127.0.0.1:8000`. Served bundle
  `assets/index-DgfBCGrC.js` matched container SHA-256
  `655c5a7c07567329b42875e41dee8e514a47888b8eddbf96d4e5877c3fa619a2`. Docs
  synced. No push.

## Favicon and Apple web-app tag design pass — static mockups (2026-11-20)

- Step 36 (setup and reference review): complete. Started at clean HEAD
  `50548c0`. Read AGENTS.md, workflow.md, ROADMAP.md, CHECKPOINT.md,
  PROGRESS.md, README.md before editing. Reviewed Curatarr reference
  `index.html`, `logo.svg`, `apple-touch-icon.png`, `mockups/index.html`, and
  `mockups/README.md`. Borrowed the static gallery pattern and approval copy,
  not the cream/gold styling. No app file changed. No icon applied.
- Step 37 (six board designs): complete. Created six standalone SVG boards in
  `frontend/public/mockups/favicon/`: `split-frame.svg`, `film-strip-cut.svg`,
  `minimal-scissor-s.svg`, `app-tile.svg`, `high-contrast-mark.svg`,
  `cinema-split.svg`. Each board shows the mark at browser sizes 16 px, 32 px,
  64 px and as a 180 × 180 px iOS tile. Flat shapes only. Palette stays
  `#0d0d0d`, `#1a1a1a`, `#e0e0e0`, `#2e7d32`, `#388e3c`.
- Step 38 (PNG previews): complete. Host has no rsvg-convert, Inkscape,
  ImageMagick, cairosvg, or PIL. Rendered each SVG with headless Chromium at
  device scale factor 2 into `screenshots/<id>.png`, 1200 × 760 px. Sampled the
  PNGs with a small decoder to confirm layout, text, tiles, and marks render
  without clipping at all sizes.
- Step 39 (static gallery): complete. Built
  `frontend/public/mockups/favicon/index.html` with exactly six cards, no
  reference card. Cards show PNG preview, full-size SVG and PNG links, and an
  **Approve** checkbox. Toolbar offers **Select all** and **Copy approval
  list**. Compact 13 px base font, icons, mobile single-column layout, hover
  `#388e3c`. Public path `/mockups/favicon/`.
- Step 40 (review README): complete. Added
  `frontend/public/mockups/favicon/README.md` with the six options, preview and
  SVG links, palette, planned `frontend/index.html` head tags, and the approval
  flow. Head tags stay unapplied until user approval.
- Step 41 (diff review): complete. `git diff --check` clean. Reviewed all 15
  changed files (579 insertions). Gallery uses compact dark styling, six
  cards, per-card **Approve** checkboxes, **Select all**, and clipboard copy
  with fallback. Boards use flat shapes, correct palette, and 16/32/64 px plus
  180 px previews. No gradients, scripts, or external references. Fixed one
  wording issue in step 38. No behavioral fix needed.
- Step 42 (verification and local commit): complete. `make build` passed:
  `tsc` + `vite build`, 70 modules, no errors. `make test` passed: 89 tests.
  `make verify-sandbox` passed on ports 8011/8012: guard matrix, session
  ownership, observer, watchdog scan. Prod on 8010 untouched. Static mockups
  committed locally only. No push. No promotion; Safety Gate approval pending.
- Step 43 (tailnet mockup review): complete. User gave explicit Safety Gate
  approval for mockup review exposure only. Rebound the static preview server to
  `0.0.0.0:8011` and verified HTTP 200 from `100.109.231.108` and MagicDNS
  `pi-docker.tail0307d.ts.net`. Review URL:
  `http://pi-docker.tail0307d.ts.net:8011/mockups/favicon/`. No app files
  changed. No app promotion. Prod on 8010 untouched. No push.
- Step 44 (App Tile revision): complete. User requested film strip top and
  bottom on the two blocks only, with no position change. Added three light
  perforations along the top and bottom edge of each block inside the `#ico`
  symbol. Kept tile, border, blocks, scissor, and board layout positions
  unchanged. Updated option descriptions in SVG, gallery, and README.
  Regenerated `screenshots/app-tile.png` at 1200 × 760 px. Tailnet preview serves
  the updated files. No app files changed.
- Step 45 (App Tile diff review): complete. `git diff --check` clean. Reviewed
  all five changed files. Only App Tile artwork, its description, the regenerated
  PNG, and this progress log changed. Verified Tailnet gallery and PNG previews
  return HTTP 200. No behavioral fix needed.
- Step 46 (App Tile verification): complete. `make build` passed: `tsc` +
  `vite build`, 70 modules, no errors. `make test` passed: 89 tests. First
  `make verify-sandbox` run stopped because the Tailnet preview listener held
  port 8011. Paused that listener, reran `make verify-sandbox`, and it passed:
  guard matrix 12 cases, session ownership, observer, watchdog scan. Restarted
  the preview server on `0.0.0.0:8011`; gallery, PNG, and MagicDNS returned
  HTTP 200. Prod on 8010 untouched. No app files changed. No push.
- Step 47 (final favicon asset creation): complete. Created
  `frontend/public/favicon.svg` as standalone SVG, `viewBox="0 0 64 64"`, with
  the exact updated `#ico` geometry from
  `frontend/public/mockups/favicon/app-tile.svg`. Preserved rounded black tile,
  green border, two film-strip blocks, and centered scissor. No position
  changes. No board chrome, labels, swatches, or gradients. Created
  `frontend/public/apple-touch-icon.png` (180 × 180) from the same icon via
  headless Chromium. No board chrome.
- Step 48 (head tags and README update): complete. Edited
  `frontend/index.html` head, mirroring Curatarr's favicon and Apple touch icon
  tag pattern, and added exactly:
  `<link rel="icon" type="image/svg+xml" href="/favicon.svg" />`,
  `<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png" />`,
  `<meta name="theme-color" content="#0d0d0d" />`,
  `<meta name="apple-mobile-web-app-capable" content="yes" />`,
  `<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />`,
  `<meta name="apple-mobile-web-app-title" content="Splitarr" />`. Updated
  `frontend/public/mockups/favicon/README.md` to mark the tag list applied, not
  planned. Six-option gallery unchanged.
- Step 49 (diff review): complete. `git diff --check` clean. Reviewed full diff
  for asset creation, head-tag edit, README, and progress log. No findings.
- Step 50 (verification): complete. `make build` passed: `tsc` + `vite build`,
  70 modules. `make test` passed: 89 tests, 1 warning (Starlette
  `anyio.abc.BlockingPortal` deprecation). Paused tailnet static preview on
  `:8011`, ran `make verify-sandbox` on `:8011`/`:8012`: `verify-sandbox: OK`
  (`SCAN_DB_OK`, `GUARD_MATRIX_OK cases=12`, `SESSION_OWNERSHIP_OK`,
  `OBSERVER_OK`, `WATCHDOG_SCAN_OK`). Restarted preview with
  `python3 -m http.server 8011 --bind 0.0.0.0 --directory frontend/public`.
  Tailnet review URLs returned HTTP 200. Prod `:8010` untouched. No promotion. No
  push.
- Step 47 (apply approved App Tile favicon): complete. User approved concept #4
  App Tile with film-strip perforations. Copied the approved `#ico` artwork to
  `frontend/public/favicon.svg` at 64 × 64 with viewBox `0 0 64 64`. Added the
  six Curatarr-style head tags to `frontend/index.html`: SVG icon, Apple touch
  icon, theme color, web-app capable, black-translucent status bar, and app
  title. Updated the mockup README to mark the tags applied. Generated
  `frontend/public/apple-touch-icon.png`; first output occupied only the top
  64 × 64 px of the 180 × 180 canvas, so regenerated it from a scaled copy of
  the approved SVG to fill the full tile with transparent rounded corners.
  Verified PNG dimensions and opaque center pixels. No other app files changed.
- Step 48 (favicon diff review): complete. `git diff --check` clean. Reviewed
  `favicon.svg` against the approved `#ico` symbol: tile, border, blocks,
  perforations, and scissor match exactly. Confirmed six head tags use the
  requested paths and values. Confirmed `apple-touch-icon.png` is 180 × 180
  RGBA with the mark scaled across the full canvas. No behavioral fix needed.
- Step 49 (favicon verification): complete. `make build` passed: `tsc` +
  `vite build`, 70 modules, no errors. `make test` passed: 89 tests, one anyio
  deprecation warning. Paused the Tailnet preview listener to free port 8011.
  `make verify-sandbox` then passed on ports 8011/8012: scan DB checks, guard
  matrix 12 cases, session ownership, observer, and watchdog scan. Restarted
  the preview server on `0.0.0.0:8011` with `--directory frontend/public`.
  Root, `/favicon.svg`, `/apple-touch-icon.png`, `/mockups/favicon/`, and
  MagicDNS URLs returned HTTP 200. Prod on 8010 untouched. No push. No
  promotion; separate Safety Gate approval still required.
- Step 50 (Docker public asset fix and final verification): complete. Found that the Dockerfile build stage did not copy `frontend/public`, so `favicon.svg`, `apple-touch-icon.png`, and the mockup gallery would be missing from the sandbox and prod images. Added `COPY frontend/public ./public` after the `frontend/index.html` copy. Final `make verify-sandbox` passed on ports 8011/8012: scan DB checks, guard matrix 12 cases, session ownership, observer, and watchdog scan. The port was briefly blocked by a `splitarr-favicon-preview` Docker container and lingering preview sockets; removed that preview container and reran verification. Prod on `:8010` untouched. No push. No promotion; separate Safety Gate approval still required.

## Favicon promotion to prod — Apple web-app readiness (2026-11-21)

- Step 51 (Apple readiness, checks, and Safety Gate): complete. Verified the applied icon works as an Apple web-app icon. `frontend/index.html` serves `rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png"`, `apple-mobile-web-app-capable=yes`, `apple-mobile-web-app-status-bar-style=black-translucent`, `apple-mobile-web-app-title=Splitarr`, `theme-color=#0d0d0d`, and the SVG icon link. Built output contains both icon files; source and dist copies match byte for byte. `apple-touch-icon.png` is 180 × 180 RGBA with full-canvas artwork and transparent rounded corners. Built dist served both assets locally: `/apple-touch-icon.png` returned HTTP 200 `image/png` and `/favicon.svg` returned HTTP 200 `image/svg+xml`. `make build`, `make test` (89 passed), and `make verify-sandbox` all passed. Fresh Safety Gate folder: `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_013511-splitarr-favicon-promo/`. `backup.sh` was updated to include `frontend/public`, ran clean, and produced a complete manifest. `sha256sum -c manifest.sha256` passed. `restore.sh` dry run copied the archive to `/tmp/opencode/splitarr-restore-test-favicon`; `diff -qr` against the archive was clean. Inventory recorded HEAD `d5163d1`, clean tree, LAN health `{"status":"ok"}`, running containers and images, no-interpolate compose, output ownership, and Tailscale Funnel status. Prod on `:8010` was untouched during checks. No push.
- Step 52 (prod promotion and verification): complete. User's conditional approval was met after Apple readiness passed. `docker compose up -d --build` rebuilt `splitarr-splitarr:latest`, recreated `splitarr` (`6ab3c5661318` → `0695464db3b7`), and kept `ts-splitarr` running. `splitarr` health reached `healthy`. LAN and tailnet `/api/health` returned `{"status":"ok"}`. Funnel still serves `https://splitarr.tail0307d.ts.net` with `/ proxy http://127.0.0.1:8000`. Served `/favicon.svg` and `/apple-touch-icon.png` returned HTTP 200 on LAN and tailnet with correct MIME and hashes matching the container: SVG `4ad52412a628c88c6c179dbd5fb118380c87cd2bd1c3e2e8a046d6a4f4625a6b` and PNG `317d876f2122164811262f06e5fbd61f52c818b139eb1caf25036f6642085198`. Served index contained the exact Apple touch icon tag. Bundle `assets/index-DgfBCGrC.js` matched container hash `655c5a7c07567329b42875e41dee8e514a47888b8eddbf96d4e5877c3fa619a2`. No push.
- Step 53 (docs finalization): complete. Updated `PROGRESS.md`, `CHECKPOINT.md`, `PENDING_TESTS.md`, `README.md`, and `ROADMAP.md` to record the promoted favicon and Apple web-app tags, current Safety Gate folder, rollback commands, 89-test count, manual verification, and promoted checklist items. `git diff --check` clean; full docs diff reviewed with no behavioral findings. No push.

## Apple icon artwork scale adjustment (2026-11-21)

- Step 54 (artwork scale and diff review): complete. User asked to make the Apple icon fill more of the space with less whitespace. Kept the dark tile and green border unchanged. Wrapped only the film-strip blocks, perforations, and scissor artwork in `translate(32 32) scale(1.12) translate(-32 -32)` inside the 64 × 64 symbol. Applied the same wrapper to `frontend/public/favicon.svg` and the `#ico` symbol in `frontend/public/mockups/favicon/app-tile.svg` so the applied icon and approved mockup stay aligned. Regenerated `frontend/public/apple-touch-icon.png` at 180 × 180 RGBA and the App Tile board preview at 1200 × 760. Light-mark bbox grew from 146 × 110 px to 164 × 124 px; artwork stays inside the green border with no clipping. `git diff --check` clean; full SVG diff reviewed. No coordinates, perforations, scissor transforms, tile, border, or board layout changed beyond the added scale wrapper. No behavior fix needed. No app promotion. No push.
- Step 55 (scaled icon verification): complete. `make build` passed: node:20-alpine `npm ci && npm run build`, 70 modules, no errors. npm audit reported the same four pre-existing vulnerabilities. `make test` rebuilt the sandbox image with `COPY frontend/public ./public` and passed 89 tests with one anyio deprecation warning. `make verify-sandbox` passed on ports 8011/8012: `SCAN_DB_OK files=2 jobs=1`, guard matrix 12 cases, session ownership, observer, and watchdog scan. Ports 8011/8012 were free before the run. Prod on `:8010` untouched. No push. No promotion for this tweak.
- Step 56 (Safety Gate for scaled icon promotion): complete. User explicitly approved promotion after the tweak passed checks. Clean tree at HEAD `f7c749c`; prod `:8010` healthy; ports 8011/8012 free. Fresh gate folder: `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_015402-splitarr-icon-scale-promo/`. Copied `backup.sh` and `restore.sh` from the favicon promotion gate and rewrote paths. `backup.sh` backed up source, `frontend/public`, config, scripts, docs, data, output, container inspections, images, and Tailscale state. `sha256sum -c manifest.sha256` passed. `restore.sh` dry run to `/tmp/opencode/splitarr-restore-test-icon-scale` completed with containers untouched; `diff -qr` against the archive was clean. Inventory recorded the clean tree, LAN health `{"status":"ok"}`, running containers and images, no-interpolate compose, output ownership, and Funnel status. No live restore. No push.
- Step 57 (scaled icon promotion and verification): complete. A server restart interrupted the first promotion command before execution; checks confirmed prod still served the old icon hashes. Reran `docker compose up -d --build`. The first compose retry hit a transient container-name conflict during recreate; the next retry recreated `splitarr` successfully (`0695464db3b7` → `7acb6eb32951`) with image `sha256:4008f773f95b37e1dae5f524a43bb2f95d3d3e1f07651d00b718bfbe095bb0a9`. `ts-splitarr` stayed unchanged. Health reached `healthy`; LAN and tailnet `/api/health` returned `{"status":"ok"}`. Funnel still serves `https://splitarr.tail0307d.ts.net` with `/ proxy http://127.0.0.1:8000`. Served `/apple-touch-icon.png` and `/favicon.svg` returned HTTP 200 on LAN and tailnet with correct MIME and new hashes matching the container: PNG `a6d984ca1b05908846a321c3324ad61ac49dd3dd40eaf32e9c2a9b52c28ea551`, SVG `2932818feeb602b6ce858922027c13e4e730c3b87b5602713111a46d5e5938de`. Served index contained the exact Apple touch icon tag on LAN and tailnet. Bundle `assets/index-DgfBCGrC.js` matched container hash `655c5a7c07567329b42875e41dee8e514a47888b8eddbf96d4e5877c3fa619a2`. No push.
- Step 58 (post-promotion docs finalization): complete. Updated `CHECKPOINT.md`, `PENDING_TESTS.md`, `README.md`, and `ROADMAP.md` with the scaled icon promotion, new Safety Gate path, latest rollback command, 1.12× artwork detail, manual verification, and promoted checklist items. `git diff --check` clean; full docs diff reviewed with no behavioral findings. No push.

## Apple icon full-bleed background (2026-11-21)

- Step 59 (full-bleed tile and diff review): complete. User reported a white border around the Apple web-app icon and asked it to fill the whole space. Removed the transparent rounded corners from the tile by changing the outer tile in `favicon.svg` and the `#ico` symbol in `frontend/public/mockups/favicon/app-tile.svg` to a full 64 × 64 square `fill="#0d0d0d"` with no `rx`. The green border, film-strip blocks, perforations, 1.12× artwork scale, and board layout stayed unchanged. Regenerated `apple-touch-icon.png` at 180 × 180; it is now 8-bit RGB with opaque `#0d0d0d` at all four corners and no alpha channel, so no white can show through. Regenerated the App Tile board preview at 1200 × 760. `git diff --check` clean; reviewed the SVG diff. No coordinate, perforation, scissor transform, border, or layout changes beyond removing the tile corner radius. No behavior fix needed. No app promotion. No push.
- Step 60 (full-bleed icon verification): complete. A server restart interrupted the first verification run after the build and test artifacts were produced. `frontend/dist/apple-touch-icon.png` and `frontend/dist/favicon.svg` matched the new source hashes, and the rebuilt sandbox image included `COPY frontend/public ./public`. Ports 8011/8012 were free. Reran `make verify-sandbox`: `SCAN_DB_OK files=2 jobs=1` twice, guard matrix 12 cases, session ownership, observer, and watchdog scan all passed. Prod on `:8010` still served the previously promoted scaled icon hashes, not this full-bleed tweak, so prod was untouched. No push.
- Step 61 (Safety Gate for full-bleed icon promotion): complete. User explicitly approved promotion after the full-bleed tweak passed checks. Clean tree at HEAD `804f582`; prod `:8010` healthy; ports 8011/8012 free. LAN and tailnet `/api/health` returned `{"status":"ok"}`; Funnel still serves `https://splitarr.tail0307d.ts.net` with `/ proxy http://127.0.0.1:8000`. Fresh gate folder: `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_023656-splitarr-fullbleed-icon-promo/`. Copied `backup.sh` and `restore.sh` from the scaled icon gate and rewrote paths. `backup.sh` backed up source, `frontend/public`, config, scripts, docs, data, output, container inspections, images, and Tailscale state. `sha256sum -c manifest.sha256` passed. `restore.sh` dry run to `/tmp/opencode/splitarr-restore-test-fullbleed` completed with containers untouched; `diff -qr` against the archive was clean. Inventory recorded the clean tree, LAN health, running containers and images, no-interpolate compose, output ownership, and Funnel status. Archived assets matched the new hashes: PNG `2e59dd0d7d274ad91c7f7f21afa3a252ada3072674e86ba81285feec5e6c5b93` and SVG `f2873b60f43fedfbfbcd818d4d23c8884b8d91abda12d22b64eabcdfa25aa27f`. Prod still served the prior scaled icon hashes before promotion. No live restore. No push.
- Step 62 (full-bleed icon promotion and verification): complete. `docker compose up -d --build` rebuilt `splitarr-splitarr:latest`, showed `COPY frontend/public ./public`, kept `ts-splitarr` running, and recreated `splitarr` (`7acb6eb32951` → `f00ae8a50973`) with image `sha256:71db6d0684d3724d2c9ce098a33e04d0d72da3ff5825ca40cb8fe9d894f85f59`. Health reached `healthy`. LAN and tailnet `/api/health` returned `{"status":"ok"}`. Funnel still serves `https://splitarr.tail0307d.ts.net` with `/ proxy http://127.0.0.1:8000`. Served `/apple-touch-icon.png` and `/favicon.svg` returned HTTP 200 on LAN and tailnet with correct MIME and new hashes matching the container: PNG `2e59dd0d7d274ad91c7f7f21afa3a252ada3072674e86ba81285feec5e6c5b93` and SVG `f2873b60f43fedfbfbcd818d4d23c8884b8d91abda12d22b64eabcdfa25aa27f`. Served index contained the exact Apple touch icon tag on LAN and tailnet. Bundle `assets/index-DgfBCGrC.js` matched container hash `655c5a7c07567329b42875e41dee8e514a47888b8eddbf96d4e5877c3fa619a2`. No push.
- Step 63 (post-promotion docs finalization): complete. Updated `CHECKPOINT.md`, `PENDING_TESTS.md`, `README.md`, and `ROADMAP.md` with the full-bleed icon promotion, new Safety Gate path, latest rollback command, opaque square tile detail, manual verification, and promoted checklist items. `git diff --check` clean; full docs diff reviewed with no behavioral findings. No push.

## Curatarr TV-show sources seeding (2026-11-27)

- Step 64 (implementation): complete. Added `seed/tv-shows.json` with Curatarr
  `Show` roots `/media/tvshows`, `/media/tvshows-volume1`, `/media/tvshows1`,
  `/media/tvshows2`. Added idempotent `backend/services/seed.py`, wired env-gated
  `SPLITARR_SEED_FILE` startup seeding in `backend/main.py`, shipped `seed/` via
  `Dockerfile`, and enabled seeding in `docker-compose.yml` and
  `docker-compose.dev.yml`. Added `backend/tests/test_seed.py` and
  `.project_documents/PLAN-tv-show-sources.md`; README points to that plan. Local
  `.env` now sets `HOST_MEDIA_DIR=/Volumes/data`; `.env` is gitignored and was not
  staged or committed. Prod stack on `:8010` was not recreated.
- Step 65 (`make check`): complete. Image build showed `COPY seed ./seed`.
  Backend pytest passed: `138 passed, 1 warning in 21.25s`. Frontend `tsc && vite
  build` passed. Final line: `check: backend tests + frontend build OK`.
- Step 66 (`make verify-sandbox`): complete. Sandbox image rebuilt; checks ran on
  `:8011`/`:8012` with the raw image and no seed env. Output included
  `SCAN_DB_OK files=2 jobs=1` twice, `GUARD_MATRIX_OK cases=12`,
  `SESSION_OWNERSHIP_OK`, `OBSERVER_OK path=/media`, `WATCHDOG_SCAN_OK id=5`, and
  final `verify-sandbox: OK`. Prod `:8010` untouched.
- Step 67 (throwaway `:8013`, real media mount): complete. Ran disposable
  `splitarr-e2e-8013` from `splitarr-dev-splitarr-sandbox:latest` with
  `-v /Volumes/data:/media:ro`, temp `/app/data` and `/app/output`,
  `SPLITARR_SEED_FILE=/app/seed/tv-shows.json`, and `TMDB_KEY` read-only from
  `curatarr-api` env `TMDB__ApiKey` (value never logged). `/api/health` returned
  `{"status":"ok"}`. `GET /api/v1/libraries` returned one `TV Shows` library,
  id `1`. `GET /api/v1/libraries/1/roots` returned the four exact ordered paths.
  After `docker restart splitarr-e2e-8013`, health recheck gave
  `RESTART_IDEMPOTENT_OK library_id=1 tv_shows=1 roots=4`.
- Step 68 (throwaway `:8013`, scan proof): complete. Full scan was impractical:
  video counts were 36650, 5995, 19879, and 9561 files per root (72085 total).
  Container was torn down and replaced with the same image and env, mounting a
  small temp `/media` populated with four real sample files copied from those
  Curatarr roots into matching `/media/...` paths. Results: `ROOTS_OK count=4`,
  `SCAN_STARTED id=1`, `SCAN_POLL i=1 status=running processed=1 total=4`,
  `SCAN_POLL i=3 status=completed processed=4 total=4`, and `SHOWS_OK count=4`
  with titles `Adventure Time`, `DumbLand`, `Gilly and Keeves`, `Kaleidoscope`.
  Direct SQLite check of `/app/data/splitarr.db` returned
  `DB_ROWS_OK series=4 seasons=4 episodes=5 episode_files=4`. Scan used the API
  `id` field; `POST /api/v1/libraries/{id}/scan` returns `id`, and polling uses
  `GET /api/v1/library-scans/{id}`.
- Step 69 (teardown): complete. `docker rm -f splitarr-e2e-8013` returned
  `E2E_CONTAINER_REMOVED`; `/tmp/opencode/splitarr-e2e-*` temp paths were removed
  (`E2E_TEMP_CLEANED`). Port `:8013` is free. No prod container was recreated;
  no Curatarr application source was changed.
