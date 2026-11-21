# Checkpoint: Splitarr — Sprint 1 Complete + Pre-Alpha Promotion (2026-11-20)

## Project Context
- **Project:** Splitarr (self-hosted dual-episode video splitter).
- **Host:** Raspberry Pi (Debian aarch64), Docker.
- **Repo:** `/home/michaelpeele/ai-projects/splitarr`.
- **Git:** branch `main`; origin `https://github.com/michaelpeele/splitarr.git`;
  remote is empty. No push has been made.
- **Deploy:** Docker (app + Tailscale sidecar), host port **8010**, Tailscale
  Serve + Funnel, outputs to a host bind mount, containers as host user
  (`PUID`/`PGID` = 1000:1000).

## Session Goal
Close Sprint 1, verify the sandbox, then promote pre-alpha behind the
Pre-Promotion Safety Gate. Per-show automation and library UI stay deferred.

## What Changed (this sprint)
| Area | Change |
|------|--------|
| `services/renamer.py` | Supports `E01E02`, `E01-E02`, `E01-02`, `E0102`, real filenames with trailing tags |
| `services/detector.py` | `rank_split_points` — 25%–75% band, dedupe, midpoint ranking, fallback |
| `services/settings_store.py` | Reads `output_folder`, `auto_split`, `probe_on_scan`, incl. `{"value":...}` shape |
| `services/splitter.py` | Background-safe; validates point vs duration; honors output folder; records `MediaFile`; real completed/failed |
| `services/scanner.py` | Retries pending/failed on rescan; probes on scan; guards global auto-split; commits analyzing status |
| `services/watcher.py` | Watchdog observer behind `SPLITARR_ENABLE_WATCHDOG=1`; refreshes per enabled folder |
| `services/frames.py` | Frame extraction + signed-style token serving with path-traversal guard |
| `routers/queue.py` | approve/manual via BackgroundTasks + own session; synchronous out-of-range validation; reject/cancel guards; frame-strip route |
| `schemas.py` | `created_at` fixed str→datetime (was 500 on Queue API) |
| `main.py` | SPA catch-all for route refresh; watcher lifespan wiring |
| Frontend | 2s queue polling during live jobs; `ReviewModal` submitting state; frame strip; `tsc` clean |
| `Dockerfile` | wget/curl + healthcheck + `npm ci`; `package-lock.json` |
| `docker-compose{,.dev}.yml` | port 8010, `PUID`/`PGID`, Tailscale sidecar, ro media / rw output |
| `serve.json`, `.env.example`, `.gitignore` | Funnel enabled; deploy config |
| `backend/tests/*` | 29 tests: parser, ranking, API smoke (scan→review→approve→split, frames, out-of-range) |
| `scripts/verify-sandbox.sh`, `scripts/verify/*` | Permanent sandbox harness on :8011/:8012; prod untouched |
| `.project_documents/` | Added `DESIGN.md`, `TECHNICAL.md`, `PENDING_TESTS.md`, `CHECKPOINT.md`; refreshed others |

## Verified
- **29** automated tests pass in the sandbox container.
- Sandbox E2E split verified (718.306s point → two outputs).
- `make verify-sandbox` passed: settings API, probe metadata, auto-split guard
  matrix (12 cases), watchdog gate, observer, and `run_split` session ownership.
- **Production deployed (2026-11-14 04:40):** `splitarr` + `ts-splitarr` up.
  - LAN `:8010` → HTTP 200.
  - Tailnet Serve + **Funnel on**: `https://splitarr.tail0307d.ts.net` → HTTP 200.
  - Tailscale node `splitarr` joined the tailnet.
  - Prod E2E split (tiny dual-episode MKV) → two Sonarr-named files in
    `./output`, **owned by host user `michaelpeele` (uid 1000), not root**.

## This session (post-deploy)
- **Real 1080p E2E in prod (task A):** scanned + split
  `Curious George ... WEBRip-1080p.mkv` at the 718.306s black-frame candidate
  → `./output/Curious.George.S01E01.mkv` (296MB) + `S01E02.mkv` (235MB),
  owned by `michaelpeele` (uid 1000).
- **Frame-serving endpoint (task B2):** added `services/frames.py`,
  `GET /queue/{id}/frames` + `GET /frames/{token}` (path-traversal guarded),
  wired `FrameStrip` into `ReviewModal`. Verified live: 7-frame strip, jpg
  served, `..` → 404.
- **`.dockerignore` added** — the prod deploy created a root-owned
  `tailscale-data/` that broke the Docker build context; the ignore file
  excludes `data/`, `data-dev/`, `output/`, `.test-output/`, `tailscale-data/`,
  `.test-media/`, `.env`.
- **Pre-alpha promotion (2026-11-20):** Safety Gate green, then
  `docker compose up -d --build`. LAN `:8010`, tailnet HTTPS, and Funnel
  rechecked. Fresh 60s dual-episode E2E wrote two uid-1000 outputs to
  `/output/e2e-verify-20261120-0348`. Temp `output_folder` setting removed.

## Phase 2 UI-only pass (promoted, 2026-11-20)
- Commit `7b89c45` adds the Atomic Design restructure and approved TV-only UI:
  Library, Show Detail, Episode Review, Settings, Updates, Activity, and Log.
- Placeholder data only. No TMDB, Plex OAuth backend, Curatarr backend wiring,
  scan jobs, metadata cache, or Phase 3 learning features.
- `make build`, `make test` (29 passed), and `make verify-sandbox` passed.
- Pre-Promotion Safety Gate green. User confirmed. `docker compose up -d --build`
  applied. LAN `:8010`, tailnet HTTPS, Tailscale Funnel, deep links, and served
  bundle hash verified. New prod image
  `sha256:9ad6824fadf3f09f29f1f71b78c8e9994f117a9181d7fcf5d187d8c0782e8893`.
- Temporary mockup viewer on `:8013` was used for mobile review, then taken down.
  Recipe is in `.project_documents/mockups/README.md`.

## Phase 2 backend core metadata + scan (local, 2026-11-20)
- Commit `b6bc5d5` adds backend library metadata + scan. Scope is TV only.
- Uses env-only `TMDB_KEY`, include-only libraries and roots, raw TMDB JSON
  retention, parsed-field backfill, library/show APIs, one library scan with
  polling/heartbeat/stop, and two-phase hide with Sync.
- `make test` passed 50 tests. `make verify-sandbox` passed on `:8011`/`:8012`.
  Prod `:8010` was not changed or promoted. No UI changes in backend commit.
  No push.
- Backend follow-ons are documented in
  `.project_documents/BACKEND_FOLLOWONS_ANALYSIS.md`: runtime double-episode
  heuristic, per-episode actions, scoped scans, and separate Plex/Curatarr
  design. Runtime heuristic implemented locally in `483f487`; per-episode action
  APIs in `fe23a6f`; scoped scan APIs implemented locally in the current
  uncommitted slice. Plex/Curatarr awaits explicit go-ahead.

## Phase 2 UI wiring (local, 2026-11-20)
- Approved UI wired to local backend library/root/show/scan and split-review
  APIs. Keeps dark palette, compact mobile styling, icons, and TV-only scope.
- Library uses real shows, library selection, candidates, two-phase hide with
  Sync, scan start/stop/progress, and include-only root/library controls.
  Show Detail uses backend seasons/episodes. Episode Review finds matching
  split jobs, loads real frames, and gates actions on `awaiting_review`.
  Activity shows live scan progress. Settings keeps Plex shell and adds library
  metadata controls. Updates and Log remain shells.
- `make build` passed. `make test` passed 50 tests. `make verify-sandbox` passed
  on `:8011`/`:8012`. Reviewer findings resolved. Prod `:8010` still serves the
  promoted placeholder-screen UI. UI wiring is local and not promoted. No push.

## Phase 2 runtime heuristic (local, 2026-11-20)
- Runtime double-episode heuristic added locally in `483f487`, backend/API only.
- Flag rule: duration > `1.5 × TMDB runtime` and at least `5` minutes longer.
- Global settings hold default multiplier and minimum delta. Per-show and
  per-season overrides inherit season > show > global; no override UI yet.
- Library scan probes only files linked to an episode with TMDB runtime.
- `make test` passed 72 tests. `make verify-sandbox` passed on `:8011`/`:8012`.
  Prod `:8010` unchanged and not promoted. No push.

## Phase 2 per-episode actions (local, 2026-11-20)
- Per-episode review APIs added locally in `fe23a6f`, backend/API only.
- `approve-as-is` marks reviewed, clears `potential_double`, cancels linked
  `awaiting_review` jobs, and creates no split job.
- `override` requires an `awaiting_review` job and uses the shared atomic split
  claim path. `clear-review` resets review state.
- `make test` passed 80 tests. `make verify-sandbox` passed on `:8011`/`:8012`.
  Prod `:8010` unchanged and not promoted. No push.

## Phase 2 per-episode UI action wiring (local, 2026-11-20)
- Frontend-only wiring to the per-episode APIs in `fe23a6f`; no backend changes.
- Typed client methods call `approve-as-is`, `override`, and `clear-review`.
- Library state refreshes shows and cached show details after each action.
- Episode Review wires all three actions. Override needs an awaiting review job
  and uses the selected frame timestamp. Existing frame and queue actions stay.
- Episode rows show approved-as-is, override point, reviewed, and double state.
- Reviewer findings fixed: stale frame state after job cancellation, override
  review guard, and empty review-state spacing.
- `make build` passed. `make test` passed 80 tests with 1 warning.
  `make verify-sandbox` passed on `:8011`/`:8012`.
  Prod `:8010` untouched and not promoted. No push.

## Phase 2 scoped library scan APIs (local, 2026-11-20)
- Added `POST /api/v1/shows/{id}/scan`, `POST /api/v1/seasons/{id}/scan`, and
  `POST /api/v1/episodes/{id}/scan`. Backend/API only; no UI buttons.
- Every scoped request requires an explicit `library_id`. Missing id returns
  422; unknown library returns 404; target with no files in that library
  returns 400.
- Scoped targets resolve to `EpisodeFileSource` keys inside that library.
- Scoped scans keep `ScanTask.scope='library'` so the existing one-global-active
  guard, progress endpoint, stop, heartbeat, and stale reclaim stay intact.
- `ScanTask` records `library_id`, `target_scope`, and `target_id`.
- `make build` passed. `make test` passed 89 tests with 1 warning.
  `make verify-sandbox` passed on `:8011`/`:8012`. Prod `:8010` untouched.
  No push.

## Phase 2 scoped library scan UI (promoted, 2026-11-20)
- Wired `POST /api/v1/shows/{id}/scan`, `POST /api/v1/seasons/{id}/scan`, and
  `POST /api/v1/episodes/{id}/scan` into Library, Show Detail, and Episode
  Review. Each request sends an explicit `library_id`; no inference is used.
- Added status prefixes to frontend API errors. 409, 422, 404, and 400 messages
  reach the existing error banners.
- Shared scan state keeps the one-global-active guard. Activity retains the
  existing progress panel and stop control.
- Dark palette, compact mobile layout, smaller font, icons, and approved page
  layouts stay intact. No design rewrite.
- `make build` passed. `make test` passed 89 tests with 1 warning.
  `make verify-sandbox` passed on `:8011`/`:8012`.
- Promoted to prod `:8010` after user-approved Safety Gate. Gate folder:
  `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261120_194937-splitarr-scoped-ui-promo/`.
  Backup, manifest check, and restore dry run passed. LAN and tailnet health OK.
  Served bundle `index-DgfBCGrC.js` matched container hash. No push.

## Favicon and Apple web-app tags (promoted, 2026-11-21)
- Applied approved App Tile concept #4 with film-strip perforations as
  `frontend/public/favicon.svg` and a full-canvas 180 × 180 RGBA
  `frontend/public/apple-touch-icon.png`.
- Added SVG icon, Apple touch icon, theme color, web-app capable,
  black-translucent status bar, and app title tags to `frontend/index.html`.
  Dockerfile copies `frontend/public` into the build.
- `make build`, `make test` (89 passed), and `make verify-sandbox` passed.
  Apple readiness verified: 180 × 180 full-canvas icon, transparent rounded
  corners, correct MIME types and matching hashes in dist, LAN, and tailnet.
- Promoted to prod `:8010` after user-approved Safety Gate. Gate folder:
  `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_013511-splitarr-favicon-promo/`.
  Backup, manifest check, and restore dry run passed. LAN and tailnet health OK.
  Funnel and served bundle hash verified. No push.

## Apple icon artwork scale adjustment (promoted, 2026-11-21)

- Applied a 1.12× artwork scale around the center of the 64 × 64 icon. Dark tile
  and green border stayed unchanged. Film-strip blocks, perforations, and
  scissor artwork fill more of the 180 × 180 Apple tile; light-mark bbox grew
  from 146 × 110 px to 164 × 124 px with no clipping.
- Updated `frontend/public/favicon.svg`, `frontend/public/apple-touch-icon.png`,
  and the matching App Tile mockup SVG/PNG. `make build`, `make test`
  (89 passed), and `make verify-sandbox` passed.
- Promoted to prod `:8010` after explicit user approval and a fresh Safety Gate.
  Gate folder:
  `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_015402-splitarr-icon-scale-promo/`.
  Backup, manifest check, and restore dry run passed. `splitarr` was recreated
  as `7acb6eb32951`; `ts-splitarr` stayed unchanged. LAN and tailnet health OK.
  Funnel intact. Served PNG hash `a6d984ca1b05908846a321c3324ad61ac49dd3dd40eaf32e9c2a9b52c28ea551`;
  served SVG hash `2932818feeb602b6ce858922027c13e4e730c3b87b5602713111a46d5e5938de`.
  No push.

## Full-bleed Apple icon background (promoted, 2026-11-21)
- User reported a white border around the Apple web-app icon. Removed transparent
  rounded corners from the dark tile in `frontend/public/favicon.svg` and the
  matching App Tile mockup. The icon is now an opaque square background; green
  border, film-strip perforations, scissor artwork, and 1.12× scale stayed the same.
- Regenerated `apple-touch-icon.png` at 180 × 180, 8-bit RGB, with opaque
  `#0d0d0d` corners and no alpha channel. Regenerated the App Tile board preview.
  Build/test artifacts were intact after a server restart; `make verify-sandbox`
  passed with `COPY frontend/public ./public`.
- Promoted to prod `:8010` after explicit user approval and a fresh Safety Gate.
  Gate folder:
  `/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_023656-splitarr-fullbleed-icon-promo/`.
  Backup, manifest check, and restore dry run passed. `splitarr` was recreated
  as `f00ae8a50973` with image
  `sha256:71db6d0684d3724d2c9ce098a33e04d0d72da3ff5825ca40cb8fe9d894f85f59`;
  `ts-splitarr` stayed unchanged. LAN and tailnet health OK. Served PNG hash
  `2e59dd0d7d274ad91c7f7f21afa3a252ada3072674e86ba81285feec5e6c5b93` and SVG
  hash `f2873b60f43fedfbfbcd818d4d23c8884b8d91abda12d22b64eabcdfa25aa27f`
  matched the container. Funnel and bundle hash verified. No push.

## Next Steps (in order)
1. Validate the promoted scoped scan UI and the full-bleed favicon/Apple web-app
   icon on prod `:8010`, then decide next major step. Plex/Curatarr needs its own
   design pass and Safety Gate before code.
2. Per-show automation remains deferred to Phase 3.
3. Disk check: `./output` holds ~530MB of real split outputs plus the 2026-11-20
   E2E verification files; no 7-day retention yet.
4. Rollback (latest): `ROOT=/home/michaelpeele/ai-projects/splitarr B=/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_023656-splitarr-fullbleed-icon-promo bash /home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_023656-splitarr-fullbleed-icon-promo/restore.sh`.
   Previous rollback: `ROOT=/home/michaelpeele/ai-projects/splitarr B=/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_015402-splitarr-icon-scale-promo bash /home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_015402-splitarr-icon-scale-promo/restore.sh`.
   Older rollback: `ROOT=/home/michaelpeele/ai-projects/splitarr B=/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_013511-splitarr-favicon-promo bash /home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_013511-splitarr-favicon-promo/restore.sh`.
   Scoped UI rollback: `ROOT=/home/michaelpeele/ai-projects/splitarr B=/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261120_194937-splitarr-scoped-ui-promo bash /home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261120_194937-splitarr-scoped-ui-promo/restore.sh`.
   Legacy rollback: `bash /home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261120_125348-splitarr-phase2-promo/restore.sh`.
   Oldest rollback: `bash .../20261120_034527-splitarr-promo/restore.sh`.

## Known Limitations (accepted)
- No authentication in v1 — Funnel exposes the public URL (accepted risk).
- Detection on a large 1080p file takes ~9 min (`blackdetect`); optimization
  deferred.
- Global `auto_split` is off by default. Per-show toggles are not implemented.
- Watchdog is off unless `SPLITARR_ENABLE_WATCHDOG=1`; duplicate inotify scans
  were observed and are nonblocking.
