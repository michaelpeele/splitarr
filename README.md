# Splitarr

Splitarr is a self-hosted web application for splitting dual-episode video files into separate episode files. It detects split points (via ffmpeg black-frame/silence detection), allows manual review with visual confirmation, splits losslessly, and renames files to match Sonarr/Plex conventions.

## Features

- 🔍 **Watch folder monitoring** – scans configured folders for dual-episode files
- 🧠 **Smart detection** – uses chapter markers, black-frame detection, and silence detection
- 👁️ **Manual review** – approve or adjust detected split points before splitting
- ✂️ **Lossless splitting** – fast `-c copy` cuts with no quality loss
- 🏷️ **Sonarr-style renaming** – automatically renames output files (e.g., `Show.S01E01.mkv`, `Show.S01E02.mkv`)
- ⚙️ **Settings UI** – manage watch folders, output folder, and automation toggles
- 📺 **TV library metadata scan** – local backend scan stores show, season, and episode metadata with raw TMDB JSON caching
- 🐳 **Docker deployment** – one-command install via docker-compose

## Quick Start

### Prerequisites

- Docker + Docker Compose
- [ffmpeg](https://ffmpeg.org/) (included in the Docker image)

### Running with Docker

1. Clone this repository.
2. Edit `docker-compose.yml` to mount your media folders.
3. Run:

```bash
docker compose up -d --build
```

4. Open http://localhost:8010.

The Tailscale sidecar publishes host port `8010` to container port `8000`.

## Automation

- `probe_on_scan` (settings) records duration metadata during scans. Default: off.
- `auto_split` (settings) is a global toggle. Default: off.
- When `auto_split` is on, only dual-episode files with detected split points split automatically. Other files go to review.
- `SPLITARR_ENABLE_WATCHDOG=1` enables continuous folder watching. Default: off ("Scan" stays manual).

## Usage

1. **Add a watch folder** in Settings pointing to where your downloads land.
2. **Run a scan** from the Dashboard.
3. Splitarr finds dual-episode files and queues them for review.
4. In the **Queue**, review each file, approve the detected split point or enter a manual time.
5. Splitarr splits the file and writes `S01E01.mkv` + `S01E02.mkv` to the output folder (or next to the source).

## Verification

```bash
make check           # 89 tests + frontend build
make verify-sandbox  # full sandbox checks on :8011/:8012; prod on :8010 untouched
```

`make verify-sandbox` is the permanent harness. It checks settings, scanning,
probe metadata, the auto-split guard, watchdog gate, watcher observer, and
`run_split` session ownership.

The Phase 2 UI-first TV library pass was promoted to `:8010` on 2026-11-20 after
the Pre-Promotion Safety Gate and sandbox checks. Approved mockups live in
`.project_documents/mockups/`.

Backend core metadata + scan exists locally in commit `b6bc5d5` and is not
promoted. It uses optional `TMDB_KEY`, include-only libraries, raw TMDB JSON
caching, library/show APIs, and two-phase hide with Sync. UI wiring to those
APIs is complete locally and not promoted. Runtime double-episode flagging was
added locally in `483f487` with global defaults and per-show/per-season
overrides. Per-episode action APIs were added locally in `fe23a6f`; per-episode
UI action wiring is complete locally. Scoped scan APIs and UI buttons for one
show, season, or episode were added locally with a required `library_id`, clear
409/422/404/400 messages, and the shared one-active-scan guard. None of this
local work is promoted.

## Roadmap

- [x] TMDB backend metadata integration (local; UI wired)
- [x] Runtime double-episode flagging (local; not promoted)
- [x] Per-episode review APIs and UI wiring (local; not promoted)
- [x] Scoped scan APIs + UI buttons for show/season/episode (local; not promoted)
- [ ] Per-show learning + auto-split profiles
- [ ] Sonarr/Plex API integration
- [ ] Episode history/lineage view
- [ ] Remote worker node support

## License

TBD
