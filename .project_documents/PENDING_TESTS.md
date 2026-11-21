# Splitarr — Pending Tests

> Last updated: 2026-11-21 (favicon promotion, scaled Apple icon promotion, and full-bleed icon promotion verified).

## How to run the automated suite

Tests must run in an environment with `ffmpeg`/`ffprobe` and Python deps.
The host has no system ffmpeg/pytest, so use the sandbox image:

```bash
make test
```

That rebuilds `splitarr-dev-splitarr-sandbox:latest` and runs the full suite:
**89 tests**.

Unit tests alone (no ffmpeg needed) can also run in a host venv:

```bash
/tmp/opencode/splitarr-venv/bin/python -m pytest backend/tests/test_renamer.py backend/tests/test_detector.py -q
```

`backend/conftest.py` pins `DATA_DIR`/`OUTPUT_DIR` to fresh temp dirs and
imports `main` once per session, so the API smoke tests share one engine and
SQLite file. The `Makefile` target `test` wires this up.

## ✅ Passed (2026-11-20)

- **Filename parser** (`test_renamer.py`, 17 cases) — `E01E02`, `E01-E02`,
  `E01-02`, `E0102`, single-episode, real filenames with trailing
  title/release tags (`Curious George - S01E01-02 - ... WEBRip-1080p.mkv` →
  `('Curious George', 1, [1, 2])`).
- **Split-point ranking** (`test_detector.py`, 6 cases) — midpoint preference,
  band filtering, fallback, dedupe, invalid-timestamp rejection.
- **API smoke** (`test_api_flow.py`, 6 cases) —
  - scan creates an `awaiting_review` job,
  - approve runs the split and writes both renamed outputs,
  - out-of-range point is rejected (400, "outside the media duration"),
  - `GET /queue/{id}/frames` returns a frame strip and `GET /frames/{token}`
    serves the image (unknown token → 404).

## ✅ Permanent sandbox harness

```bash
make verify-sandbox
```

Runs gate-off and gate-on containers on ports **8011/8012** from
`splitarr-dev-splitarr-sandbox:latest`. Prod on `:8010` stays untouched.
Covers settings API, watched folders, scan completion, probe metadata for
single-episode files, no `SplitJob` for those files, auto-split guard matrix,
watchdog gate, observer start, and `run_split` session ownership. Cleanup runs
via trap. Latest run passed: `verify-sandbox: OK`.

## ✅ Manual / production verification

- **End-to-end on the real 507MB test file** — verified once in sandbox
  (job split at 718.306s → `S01E01.mkv` + `S01E02.mkv`); not scripted.
- [x] **Production Funnel/Tailscale verification** (2026-11-14, rechecked
  2026-11-20) — LAN `:8010` → 200; tailnet
  `https://splitarr.tail0307d.ts.net` → 200; Funnel on; node `splitarr`
  joined; prod E2E split wrote host-owned files to `./output`.
- [x] **Ownership re-check on the real 1080p file** (2026-11-14) — the actual
  Curious George split ran in production: `Curious.George.S01E01.mkv`
  (296MB) + `S01E02.mkv` (235MB) in `./output`, owned by `michaelpeele`
  (uid 1000), not root.
- [x] **Frame-serving endpoint** — `GET /api/v1/queue/{id}/frames` returns a
  strip of frames around the candidate point; `GET /api/v1/frames/{token}`
  serves each image with a path-traversal guard. Verified live: 7-frame strip,
  first frame serves as `image/jpeg`; `..` traversal → 404.
- [x] **Pre-alpha promotion E2E** (2026-11-20) — fresh 60s dual-episode file,
  fresh `/output/e2e-verify-20261120-0348`, approved at 30.0s; outputs
  `E2E.Verify.S01E01.mkv` and `E2E.Verify.S01E02.mkv`, both uid/gid 1000.
- [x] **Favicon and Apple web-app promotion** (2026-11-21) — 180 × 180 RGBA
  `apple-touch-icon.png`, `/favicon.svg`, and six head tags verified in built
  dist. LAN `:8010` and tailnet returned 200 with `image/png`,
  `image/svg+xml`, and matching hashes. Bundle hash matched the container;
  Funnel proxy stayed intact.
- [x] **Scaled Apple icon promotion** (2026-11-21) — artwork scaled 1.12× inside
  the unchanged tile and border. LAN `:8010` and tailnet returned 200 with PNG
  hash `a6d984ca1b05908846a321c3324ad61ac49dd3dd40eaf32e9c2a9b52c28ea551`
  and SVG hash `2932818feeb602b6ce858922027c13e4e730c3b87b5602713111a46d5e5938de`.
  Exact Apple tag, bundle hash, container hashes, health, and Funnel proxy
  verified. No push.
- [x] **Full-bleed Apple icon promotion** (2026-11-21) — transparent tile corners
  removed; 180 × 180 RGB icon is opaque at all corners. LAN `:8010` and tailnet
  returned 200 with PNG hash
  `2e59dd0d7d274ad91c7f7f21afa3a252ada3072674e86ba81285feec5e6c5b93` and SVG
  hash `f2873b60f43fedfbfbcd818d4d23c8884b8d91abda12d22b64eabcdfa25aa27f`.
  Exact Apple tag, bundle hash, container hashes, health, and Funnel proxy
  verified. No push.

## Standing rule

The Pre-Promotion Safety Gate (plan §6) must be executed before any production
change: `backup.sh` + `restore.sh`, inventory, dry-run verification. Latest
gate folder:
`/home/michaelpeele/pi-ai-workspace/bak-config/promotion/20261121_023656-splitarr-fullbleed-icon-promo/`.
