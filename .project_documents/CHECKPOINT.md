# Checkpoint: Splitarr — Sprint 1 Complete (2026-11-14)

## Project Context
- **Project:** Splitarr (self-hosted dual-episode video splitter).
- **Host:** Raspberry Pi (Debian aarch64), Docker. No git repo.
- **Repo:** `/home/michaelpeele/ai-projects/splitarr`.
- **Deploy:** Docker (app + Tailscale sidecar), host port **8010**, Tailscale
  Serve + Funnel, outputs to a host bind mount, containers as host user
  (`PUID`/`PGID` = 1000:1000).

## Session Goal
Close Sprint 1: make the MVP real (parser/detector/splitter/scanner/queue),
add tests, and run the Pre-Promotion Safety Gate before a Tailscale/Funnel
deploy.

## What Changed (this sprint)
| Area | Change |
|------|--------|
| `services/renamer.py` | Supports `E01E02`, `E01-E02`, `E01-02`, `E0102`, real filenames with trailing tags |
| `services/detector.py` | `rank_split_points` — 25%–75% band, dedupe, midpoint ranking, fallback |
| `services/settings_store.py` | New; reads `output_folder` incl. `{"value":...}` shape |
| `services/splitter.py` | Background-safe; validates point vs duration; honors output folder; records `MediaFile`; real completed/failed |
| `services/scanner.py` | Retries pending/failed on rescan; commits analyzing status |
| `routers/queue.py` | approve/manual via BackgroundTasks + own session; synchronous out-of-range validation; reject/cancel guards |
| `schemas.py` | `created_at` fixed str→datetime (was 500 on Queue API) |
| `main.py` | SPA catch-all for route refresh |
| Frontend | 2s queue polling during live jobs; `ReviewModal` submitting state; `tsc` clean |
| `Dockerfile` | wget/curl + healthcheck + `npm ci`; `package-lock.json` |
| `docker-compose{,.dev}.yml` | port 8010, `PUID`/`PGID`, Tailscale sidecar, ro media / rw output |
| `serve.json`, `.env.example`, `.gitignore` | Funnel enabled; deploy config |
| `backend/tests/*` | 26 tests: parser, ranking, API smoke (scan→review→approve→split, out-of-range) |
| `.project_documents/` | Added `DESIGN.md`, `TECHNICAL.md`, `PENDING_TESTS.md`, `CHECKPOINT.md`; refreshed others |

## Verified
- **27** automated tests pass in the sandbox container (incl. frame endpoint).
- Sandbox E2E split verified (718.306s point → two outputs).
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
  wired `FrameStrip` into `ReviewModal`. 27 tests pass; frontend build clean;
  verified live (7-frame strip, jpg served, `..` → 404).
- **`.dockerignore` added** — the prod deploy created a root-owned
  `tailscale-data/` that broke the Docker build context; the ignore file
  excludes `data/`, `data-dev/`, `output/`, `.test-output/`, `tailscale-data/`,
  `.test-media/`, `.env`.
- B2 deployed to prod (`docker compose up -d --build`), app healthy.

## Next Steps (in order)
1. **Wire the Settings toggles** (`auto_split`, `probe_on_scan`) into backend
   behavior, or hide them until Phase 3.
2. **Folder watcher** — wire `watchdog` for continuous watching, or drop the
   unused dep (current flow is manual/poll "Scan").
3. **Disk check** — `./output` now holds ~530MB of real split outputs; the
   source in `.test-media` is kept (7-day retention not implemented yet).
4. Rollback (if ever needed): `bash .../20261114_041158-splitarr-promo/restore.sh`.

## Known Limitations (accepted)
- No authentication in v1 — Funnel exposes the public URL (accepted risk).
- Detection on a large 1080p file takes ~9 min (`blackdetect`); optimization
  deferred.
