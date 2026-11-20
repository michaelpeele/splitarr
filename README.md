# Splitarr

Splitarr is a self-hosted web application for splitting dual-episode video files into separate episode files. It detects split points (via ffmpeg black-frame/silence detection), allows manual review with visual confirmation, splits losslessly, and renames files to match Sonarr/Plex conventions.

## Features

- 🔍 **Watch folder monitoring** – scans configured folders for dual-episode files
- 🧠 **Smart detection** – uses chapter markers, black-frame detection, and silence detection
- 👁️ **Manual review** – approve or adjust detected split points before splitting
- ✂️ **Lossless splitting** – fast `-c copy` cuts with no quality loss
- 🏷️ **Sonarr-style renaming** – automatically renames output files (e.g., `Show.S01E01.mkv`, `Show.S01E02.mkv`)
- ⚙️ **Full settings UI** – configure folders, detection thresholds, and automation
- 🐳 **Docker deployment** – one-command install via docker-compose

## Quick Start

### Prerequisites

- Docker + Docker Compose
- [ffmpeg](https://ffmpeg.org/) (included in the Docker image)

### Running with Docker

1. Clone this repository
2. Edit `docker-compose.yml` to mount your media folders
3. Run:

```bash
docker-compose up -d
```

4. Open http://localhost:8000

### Running locally (development)

**Backend:**
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

The frontend dev server proxies API calls to `localhost:8000`.

## Usage

1. **Add a watch folder** in Settings pointing to where your downloads land.
2. **Run a scan** from the Dashboard.
3. Splitarr finds dual-episode files and queues them for review.
4. In the **Queue**, review each file, approve the detected split point or enter a manual time.
5. Splitarr splits the file and writes `S01E01.mkv` + `S01E02.mkv` to the output folder (or next to the source).

## Roadmap

- [ ] TMDB metadata integration (posters, episode details)
- [ ] Per-show learning + auto-split profiles
- [ ] Sonarr/Plex API integration
- [ ] Episode history/lineage view
- [ ] Remote worker node support

## License

TBD
