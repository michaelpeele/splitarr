# Splitarr — Pending Tests

> Last updated: 2026-11-14 (Sprint 1).

## How to run the automated suite

Tests must run in an environment with `ffmpeg`/`ffprobe` and Python deps.
The host has no system ffmpeg/pytest, so use the sandbox image:

```bash
# Full suite (unit + API smoke) — 26 tests, ~5s
docker run --rm \
  -v /home/michaelpeele/ai-projects/splitarr/backend:/app/backend \
  -w /app/backend \
  splitarr-dev-splitarr-sandbox:latest \
  sh -c "pip install -q pytest==8.3.4 httpx==0.28.1 && python3 -m pytest tests -q"
```

Unit tests alone (no ffmpeg needed) can also run in a host venv:

```bash
/tmp/opencode/splitarr-venv/bin/python -m pytest backend/tests/test_renamer.py backend/tests/test_detector.py -q
```

`backend/conftest.py` pins `DATA_DIR`/`OUTPUT_DIR` to fresh temp dirs and
imports `main` once per session, so the API smoke tests share one engine and
SQLite file. The `Makefile` target `test` wires this up.

## ✅ Passed (2026-11-14)

- **Filename parser** (`test_renamer.py`, 13 cases) — `E01E02`, `E01-E02`,
  `E01-02`, `E0102`, single-episode, real filenames with trailing
  title/release tags (`Curious George - S01E01-02 - ... WEBRip-1080p.mkv` →
  `('Curious George', 1, [1, 2])`).
- **Split-point ranking** (`test_detector.py`, 6 cases) — midpoint preference,
  band filtering, fallback, dedupe, invalid-timestamp rejection.
- **API smoke** (`test_api_flow.py`, 5 cases) —
  - scan creates an `awaiting_review` job,
  - approve runs the split and writes both renamed outputs,
  - out-of-range point is rejected (400, "outside the media duration"),
  - `GET /queue/{id}/frames` returns a frame strip and `GET /frames/{token}`
    serves the image (unknown token → 404).

## ⏳ Manual / not yet automated

- **End-to-end on the real 507MB test file** — verified once in the sandbox
  (job split at 718.306s → `S01E01.mkv` + `S01E02.mkv`), but not scripted.
  Re-run after any splitter/renamer change.
- [x] **Production Funnel/Tailscale verification** (2026-11-14) — LAN
  `:8010` → 200; tailnet `https://splitarr.tail0307d.ts.net` → 200; Funnel
  on; node `splitarr` joined; prod E2E split wrote two host-owned files to
  `./output`.
- [x] **Ownership re-check on the real 1080p file** (2026-11-14) — the actual
  Curious George split ran in production: `Curious.George.S01E01.mkv`
  (296MB) + `S01E02.mkv` (235MB) in `./output`, owned by `michaelpeele`
  (uid 1000), not root.
- [x] **Frame-serving endpoint** — `GET /api/v1/queue/{id}/frames` returns a
  strip of frames around the candidate point; `GET /api/v1/frames/{token}`
  serves each image with a path-traversal guard (token must match
  `^job\d+_.*\.jpg$` AND resolve inside `<DATA_DIR>/frames`). Verified live:
  7-frame strip around the 718.306s candidate, first frame serves as
  `image/jpeg`; `..` traversal → 404.

## Standing rule

The Pre-Promotion Safety Gate (plan §6) must be executed before any production
change: `backup.sh` + `restore.sh`, inventory, dry-run verification.
