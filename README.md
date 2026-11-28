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

Curatarr TV-show source seeding and UAT steps: [PLAN-tv-show-sources.md](.project_documents/PLAN-tv-show-sources.md).

The Phase 2 UI-first TV library pass was promoted to `:8010` on 2026-11-20 after
the Pre-Promotion Safety Gate and sandbox checks. Approved mockups live in
`.project_documents/mockups/`.

Favicon concept #4 (App Tile with film-strip perforations) and the Curatarr-style
Apple web-app tags were promoted to `:8010` on 2026-11-21 after a separate
Safety Gate. Mockups live in `frontend/public/mockups/favicon/`. The Apple
icon artwork was then enlarged 1.12× and promoted to `:8010` after another
Safety Gate; the dark tile and green border stayed unchanged. The dark tile was
then made full-bleed to remove transparent corners and promoted to `:8010`
after another Safety Gate.

Backend core metadata + scan from `b6bc5d5`, UI wiring from `8c38f05`, runtime
double-episode flagging from `483f487`, per-episode action APIs from `fe23a6f`,
and scoped scan APIs + UI buttons from `1948b87`, plus the favicon and Apple
web-app tags from `d5163d1`, the enlarged Apple icon artwork from `f7c749c`,
and the full-bleed dark tile from `804f582`, are promoted to `:8010`.
The scoped scan controls require an explicit `library_id`, show clear
409/422/404/400 messages, and reuse the shared one-active-scan guard. Plex
OAuth, Curatarr integration, and Phase 3 learning stay out of scope.

## Roadmap

- [x] TMDB backend metadata integration (promoted 2026-11-20; UI wired)
- [x] Runtime double-episode flagging (promoted 2026-11-20)
- [x] Per-episode review APIs and UI wiring (promoted 2026-11-20)
- [x] Scoped scan APIs + UI buttons for show/season/episode (promoted 2026-11-20)
- [x] Splitarr favicon and Apple web-app tags (approved #4, enlarged full-bleed Apple icon, promoted 2026-11-21)
- [ ] Per-show learning + auto-split profiles
- [ ] Sonarr/Plex API integration
- [ ] Episode history/lineage view
- [ ] Remote worker node support

## License

TBD
