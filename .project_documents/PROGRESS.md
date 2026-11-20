# Splitarr — Implementation Progress Snapshot

> Point-in-time snapshot of the codebase. **Last updated: 2026-11-14, Sprint 1
> complete.** Derived from the current source; refresh after each meaningful
> change.

## Repository layout (as captured)

```
~/ai-projects/Splitarr            (repo root = /codebase/splitarr)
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
│   ├── routers/  (folders.py, queue.py, settings.py)
│   └── services/ (detector.py, renamer.py, scanner.py, splitter.py, settings_store.py)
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

- **API server**: FastAPI app in `main.py`, CORS enabled, three routers mounted
  (`/api/v1/queue`, `/api/v1/settings`, `/api/v1/folders`). Serves built
  frontend from `frontend/dist` if present. Health check at `/api/health`.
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
  probes duration + detects split points; `background_scan` updates ScanTask
  progress.
- **Detector service**: ffprobe duration/info, chapters, blackdetect, silence
  detect, ordered `detect_split_points`, `rank_split_points` (25%–75% band,
  dedupe, midpoint ranking, fallback), frame extraction
  (`extract_frame`, `extract_frames_around`).
- **Splitter service**: lossless `-c copy` two-part split (part 2 uses output
  seeking); validates the chosen point against the media duration; writes
  outputs to the configured output folder; raises on filename collision;
  records `MediaFile` rows; sets completed/failed.
- **Settings store**: reads `output_folder` (and other settings) incl. the
  `{"value": ...}` shape.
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

## Status (Sprint 1 — 2026-11-14)

Resolved this sprint:

- **Testing** — 26 automated tests pass in the sandbox container
  (parser, split-point ranking, and full API smoke). The real 507MB file was
  split end-to-end in the sandbox.
- **Output folder** — `splitter`/`renamer` now write to the configured output
  folder (settings, else `OUTPUT_DIR`).
- **DB path / test isolation** — `backend/conftest.py` pins `DATA_DIR`/
  `OUTPUT_DIR` and imports `main` once per session.

Still open (next phase / pre-deploy):

- **Frame-serving endpoint** — detector can extract frames, but there is no
  `/api/v1/frames/{token}` yet; the `FrameStrip` has nothing to fetch.
- **Folder watcher** — `watchdog` is in `requirements.txt`, but the flow is
  polling-based (manual "Scan"). Continuous watching is not wired.
- **Production Funnel/Tailscale verification** — LAN `:8010`, tailnet HTTPS,
  Funnel, split into prod `/output`. Gated on the Pre-Promotion Safety Gate.
- **Detection speed** — `blackdetect` on a large 1080p file takes ~9 min;
  optimization deferred.

## Host command mapping

- Repo root on host: `~/ai-projects/splitarr`
- Host has **no system ffmpeg/pytest** — run tests in the sandbox container
  (see `PENDING_TESTS.md`).
- Sandbox: `docker compose -f docker-compose.dev.yml up -d --build` →
  `http://127.0.0.1:8010/api/health`.
- Prod: `docker compose up -d --build` (Tailscale sidecar, port 8010).
- Test media: `~/ai-projects/splitarr/.test-media/`.
