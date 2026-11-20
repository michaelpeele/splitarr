# Splitarr — Technical

> Living document — last updated: 2026-11-14 (Sprint 1 complete).

## Code Layout

```
backend/
├── main.py                 # FastAPI app, CORS, router mounting, SPA catch-all, health
├── database.py             # engine + SessionLocal + Base (reads DATA_DIR at import)
├── models.py               # SQLAlchemy models (all tables)
├── schemas.py              # Pydantic request/response models
├── conftest.py             # pins DATA_DIR/OUTPUT_DIR + imports main once for tests
├── requirements.txt        # runtime deps
├── requirements-dev.txt    # pytest + httpx
├── routers/
│   ├── queue.py            # job list/get/approve/reject/manual/cancel + scan + scans
│   ├── settings.py         # settings list/get/upsert
│   └── folders.py          # watched folders list/add/delete
├── services/
│   ├── scanner.py          # watch-folder walk → EpisodeFile → SplitJob → analysis
│   ├── detector.py         # ffprobe + detection + rank_split_points
│   ├── splitter.py         # lossless two-part split + rename + MediaFile rows
│   ├── renamer.py          # filename parser + Sonarr-style naming
│   └── settings_store.py   # output_folder / settings readers
└── tests/
    ├── test_renamer.py     # parser + dual-episode detection (13 cases)
    ├── test_detector.py    # rank_split_points band/dedupe/fallback (6 cases)
    └── test_api_flow.py    # API smoke: scan→review→approve→split + out-of-range (4 cases)
```

## Key Endpoints (Sprint 1)

```
GET    /api/health                          # {"status":"ok"}
GET    /api/v1/queue?status=&limit=&offset=  # jobs
GET    /api/v1/queue/{id}                    # job detail
POST   /api/v1/queue/{id}/approve            # {selected_time?} → validates, schedules split
POST   /api/v1/queue/{id}/reject             # → cancelled
POST   /api/v1/queue/{id}/manual             # {selected_time} → validates, schedules split
POST   /api/v1/queue/{id}/cancel
POST   /api/v1/queue/scan                    # start background scan → {scan_id}
GET    /api/v1/queue/scans/{id}             # scan progress
GET    /api/v1/queue/{id}/frames           # frame strip around the candidate point
GET    /api/v1/frames/{token}              # serve one extracted frame (jpg)
GET/POST/DELETE /api/v1/folders             # watched folders
GET/PUT /api/v1/settings[/{key}]            # settings
```

**Approve / Manual validation.** Before scheduling a split, the endpoint
rejects the request synchronously (400) when the chosen point is `<= 0` or
`>= duration - 0.5s` ("outside the media duration"). It prefers the duration
already captured on the `EpisodeFile` and only falls back to a live `ffprobe`
when missing. A rejected approval leaves the job in `awaiting_review` so the
reviewer can retry.

## Detection Pipeline

1. `ffprobe` duration + stream info.
2. Candidate detection, in order: chapters → `blackdetect` → `silencedetect`.
3. Each method's raw timestamps pass through `rank_split_points`:
   - keep only `0 < t < duration`,
   - (in-band pass) drop anything outside 25%–75% of duration,
   - dedupe timestamps closer than 1.0s,
   - sort by closeness to the 50% midpoint, cap at 12.
4. First method with in-band candidates wins; otherwise all raw candidates
   are ranked without the band as a last resort; otherwise method = `none`.
5. Even with zero candidates the job goes to `awaiting_review` so a manual
   time can still be entered.

On the 507MB 1080p test file, `blackdetect` takes ~9 min. This is acceptable
for now; detection-speed optimization is deferred.

## Split Pipeline

- Two `ffmpeg -c copy` cuts. Part 1: `-t split_point`. Part 2: output
  seeking `-ss split_point` so the first frames after the boundary are kept
  rather than snapped back to a keyframe.
- Outputs are written to the configured `output_folder` (from settings,
  falling back to `OUTPUT_DIR`).
- `rename_output_files` produces Sonarr-style `Title.SxxExx.mkv`; it raises on
  a filename collision and rolls the half-rename back.
- `MediaFile` rows are recorded with per-part durations; the job is marked
  `completed` or `failed` with a captured error.

## Frame serving (review UI)

- `GET /queue/{id}/frames` — extracts a strip of frames (default: 6s before to
  6s after the candidate point at 2s intervals) into `<DATA_DIR>/frames/` and
  returns `[{timestamp, url}]` where `url` is `/api/v1/frames/<token>`. The
  center is the job's `selected_point`, falling back to the first detected
  point; an empty list is returned while the job is still analyzing.
- `GET /frames/{token}` — serves the frame as `image/jpeg`. The token must
  match `^job\d+_.*\.jpg$` **and** resolve inside `<DATA_DIR>/frames` (path
  prefix check), so `..`/absolute tokens 404. Unknown-but-well-formed tokens
  also 404.
- The frontend `ReviewModal` fetches the strip on open and renders it via
  `FrameStrip`; clicking a frame sets the split point to that timestamp.

## Deployment

- **Dockerfile** — multi-stage: Node 20-alpine builds the frontend, Python
  3.11-slim runtime. Installs `ffmpeg`/`ffprobe` + `wget`/`curl`; a
  healthcheck curls `:8000/api/health`.
- **`docker-compose.yml`** (prod) — app + Tailscale sidecar sharing a network
  namespace. Tailscale `serve` terminates HTTPS and proxies to `:8000`.
  Host port **8010** (Portainer owns 8000). `PUID`/`PGID` (default 1000:1000)
  so outputs are host-owned. `OUTPUT_DIR=/output`.
- **`docker-compose.dev.yml`** (sandbox) — read-only `.test-media`, writable
  `.test-output`, port 8010, for local validation.
- **`serve.json`** — proxies 8000 with **Funnel enabled** for early remote
  access (no auth; accepted risk in v1).
- **`.env.example`** — template with `TS_AUTHKEY`, `HOST_MEDIA_DIR`,
  `HOST_OUTPUT_DIR`, `PUID`/`PGID`. Copy to `.env` before prod deploy.

## Testing

See `PENDING_TESTS.md` for the run command and coverage. Currently 29 tests
pass in the container (parser, ranking, and full API smoke).
