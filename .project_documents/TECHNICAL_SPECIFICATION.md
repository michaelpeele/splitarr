# Splitarr — Technical Specification (v1)

> Living document — last updated: initial v1.

---

## 1. Overview

Splitarr is a self-hosted web application for managing media files that contain
multiple episodes in a single video file. It detects split points, allows human
review, splits files losslessly, and integrates with Sonarr/Plex naming and
library structures. Over time it learns per-show split behavior and can automate
the process.

It is built to mirror the architecture of **Curatarr**:
React + Vite + TypeScript frontend, Python FastAPI backend, SQLite via
SQLAlchemy, and a multi-stage Docker build.

---

## 2. Architecture

```
┌──────────────────────────────────────────────┐
│                  Splitarr                    │
│                                              │
│  ┌─────────────┐      ┌──────────────────┐   │
│  │  Frontend   │      │  Backend (FastAPI)│  │
│  │  React/Vite │◄────►│  API, auth, jobs │   │
│  └─────────────┘      └────────┬─────────┘   │
│                                │             │
│  ┌─────────────────────────────▼──────────┐  │
│  │  Core Services                         │  │
│  │  - Scanner (watch folders)             │  │
│  │  - Detector (ffmpeg)                   │  │
│  │  - Splitter (ffmpeg)                   │  │
│  │  - Renamer (Sonarr style)              │  │
│  │  - TMDB Client                         │  │
│  │  - Learning Engine (per-show)          │  │
│  │  - Repair / Lineage                    │  │
│  └────────────────────────────────────────┘  │
│                                              │
│  SQLite (file-based)                         │
└──────────────────────────────────────────────┘
```

**Standalone mode** (default): all services run in one container.

**Distributed mode** (optional): server and worker roles can be split across two
machines. The server runs the UI/API/database; the worker runs ffmpeg detection
and splitting. Communication via HTTP.

---

## 3. Tech Stack

| Layer | Technology |
|-------|------------|
| Frontend | React 18 + Vite + TypeScript |
| Backend | Python 3.11 + FastAPI + Uvicorn |
| Database | SQLite + SQLAlchemy |
| Processing | ffmpeg / ffprobe via subprocess |
| Image comparison | OpenCV (Phase 4) |
| Task queue | FastAPI BackgroundTasks + in-process job table (no Redis) |
| Docker | Multi-stage: Node 20-alpine build → Python 3.11-slim runtime |
| Metadata | TMDB API (free key) |

---

## 4. Database Schema (Core Tables)

The canonical version of this schema lives in
[DATABASE_ENTITIES.md](./DATABASE_ENTITIES.md). The intent-level schema is below
for reference.

```sql
series ( id, tmdb_id, title, overview, poster_path, backdrop_path,
         first_air_date, vote_average, created_at )

seasons ( id, series_id, season_number, tmdb_id )

episodes ( id, season_id, episode_number, tmdb_id, title, overview,
           runtime_minutes, air_date )

episode_files ( id, episode_id, file_path, file_size, duration_seconds,
                mtime, last_probed_at, is_split, potential_double )

watched_folders ( id, path, recursive, enabled )

worker_nodes ( id, name, hostname, port, status, last_heartbeat,
               max_concurrent_jobs )

split_jobs ( id, source_path, original_filename, episode_file_id, status,
             expected_episodes, detection_method, split_points_json,
             approved_points_json, selected_point, error_message,
             parent_job_id, assigned_worker_id, created_at, updated_at )

media_files ( id, split_job_id, episode_file_id, final_path, series_title,
              season, episode_numbers, file_size, duration_seconds, created_at )

show_profiles ( id, series_id, auto_split_enabled, preference, created_at,
                updated_at )

split_point_history ( id, show_profile_id, split_job_id, selected_time,
                      total_duration, fraction, method, was_correct, created_at )

settings ( key, value )
```

---

## 5. Core API Endpoints

### Queue / Review

```
GET    /api/v1/queue                     # paginated, filter by status
GET    /api/v1/queue/{id}                # job details + detected split points
POST   /api/v1/queue/{id}/approve        # body: { selected_time? }
POST   /api/v1/queue/{id}/reject
POST   /api/v1/queue/{id}/manual         # body: { selected_time }
POST   /api/v1/queue/{id}/process        # start split after approval
POST   /api/v1/queue/{id}/cancel
GET    /api/v1/queue/{id}/frames         # list of frame image URLs
GET    /api/v1/frames/{token}            # serves extracted frame images
GET    /api/v1/queue/{id}/preview        # short video clip (optional)
```

### Library / Shows

```
GET    /api/v1/shows                      # poster grid
GET    /api/v1/shows/{id}                 # show detail (backdrop, info)
GET    /api/v1/shows/{id}/seasons         # list seasons
GET    /api/v1/shows/{id}/seasons/{season}/episodes   # paginated episode list
GET    /api/v1/episodes/{id}              # episode detail (TMDB + files)
GET    /api/v1/episodes/{id}/history      # lineage + jobs + thumbnails
POST   /api/v1/episodes/{id}/scan         # trigger one-off analysis
POST   /api/v1/shows/{id}/scan            # scan all seasons (background)
POST   /api/v1/seasons/{id}/scan          # scan all episodes in season
PUT    /api/v1/show-profiles/{id}         # update auto/preference
POST   /api/v1/show-profiles/{id}/reset   # clear learning history
```

### History / Repair

```
GET    /api/v1/history                    # paginated list of all jobs
POST   /api/v1/history/{id}/re-split      # re-run split with original file
POST   /api/v1/history/{id}/mark-wrong    # mark as bad split, adjust learning
DELETE /api/v1/history/{id}               # soft-delete job entry
```

### Scans

```
GET    /api/v1/scans/{id}                 # progress: total, processed, current_file, status
POST   /api/v1/scans/cancel
GET    /api/v1/scans/{id}/results         # streaming updates via WebSocket or polling
```

### Settings / Workers / Integrations

```
GET    /api/v1/settings
PUT    /api/v1/settings
GET    /api/v1/workers
POST   /api/v1/workers/register
DELETE /api/v1/workers/{id}
POST   /api/v1/integrations/sonarr/test
POST   /api/v1/integrations/plex/test
```

---

## 6. Detection Strategy

Order of operations for a file:

1. **Chapter markers** – if ffprobe reports chapters, use them.
2. **Black-frame detection** – `ffmpeg -vf blackdetect=d=0.5:pix_th=0.10`,
   collect black segments with duration 0.5–5s. Choose the last black segment
   before the expected episode boundary.
3. **Silence detection** – `ffmpeg -af silencedetect=noise=-30dB:d=0.5`, fallback
   if no black frames.
4. **Filename parsing** – extract episode count from `E01E02`, `E01-E02`,
   `E0102`, etc.
5. **Runtime heuristic** – if TMDB runtime known and duration ≈ 2× runtime,
   flag as potential double.
6. **Manual** – user selects a frame from the timeline.

If no candidates match expectations, the job goes to `awaiting_review` and the
UI shows the full timeline for manual selection.

---

## 7. Processing Pipeline

1. **Ingest**: file appears in watch folder or via manual push.
2. **Analyze**: `ffprobe` duration, then detection (see above).
3. **Review**: if auto-split is off or detection is uncertain, create job with
   `awaiting_review` and notify UI.
4. **Approve**: user selects split point; `selected_point` saved.
5. **Split**: `ffmpeg -i input -map 0 -c copy -ss 0 -to selected_point` and
   `-ss selected_point -c copy` for part 2. If frame-perfect needed,
   configurable re-encode with `libx264 -crf 18`.
6. **Rename**: use Sonarr-style pattern: `Show.S01E01.mkv`, `Show.S01E02.mkv`.
7. **Move/Notify**: move files to output folder; trigger Sonarr/Plex rescan via API.
8. **Cleanup**: keep original file for configurable retention (default 7 days),
   then move to trash.

---

## 8. Review UI (Manual + Auto)

When a job is in `awaiting_review`, the UI shows:

- A frame strip: 7 frames from `selected_time - 6s` to `selected_time + 6s` at
  2-second intervals.
- Clickable frames; selected frame becomes the new split point.
- "Use Show Default" button (if the show has prior history).
- "Play Preview" small clip.
- Approve / Reject / Manual Timecode input.

**Automation toggles** (in Settings and per-show) control whether review is
skipped. When auto is on, the highest-confidence candidate is used without
showing the review screen.

---

## 9. Library/TMDB Integration

- TMDB API key configured in Settings.
- Initial library scan parses filenames, matches to TMDB shows via title + year.
- Data is cached locally.
- By default, `ffprobe` is **not** run on every file during scanning
  (configurable). Duration is only probed when:
  - A manual "Scan" button is clicked per episode/season/show.
  - The global "Probe on scan" setting is enabled.
- If a file duration is > 1.5× the TMDB runtime, it is flagged as
  `potential_double` and appears in the review queue automatically.

---

## 10. Per-Show Learning & Profiles

- Every approved (or marked-wrong) split is recorded in `split_point_history`
  as a **fraction** of total duration.
- For each show, the median fraction and standard deviation are computed.
- During detection, the candidate nearest to `median_fraction * duration` is
  given a "high confidence" label.
- If the show has ≥3 recorded decisions and auto is enabled, that candidate is
  auto-approved.
- Users can set per-show preference: `split_always`, `split_never`,
  `review_first`.
- Users can reset a show profile at any time.

---

## 11. Repair & Lineage

- Original source files are retained by default for 7 days after splitting.
- In History, each job shows:
  - Source file
  - Child output files
  - Parent job (if re-split)
  - Thumbnails from the review step
- **Re-split**: if the original still exists, it is re-analyzed. If not, the
  command `ffmpeg -f concat -i parts.txt -c copy` reconstructs the original
  losslessly, then splits again.
- **Mark as Wrong**: records `was_correct=0` in history, excludes the point from
  future learning, and offers to re-split.

---

## 12. User Interface Pages

| Page | Description |
|------|-------------|
| Dashboard | Recent activity, queue count, split stats, scan progress |
| Queue | List of files awaiting processing/review; filter by status |
| Shows | Poster grid from TMDB; click → detail |
| Show Detail | Backdrop, info, season selector, episode list with status icons |
| Episode Modal | Tabbed: Details, Files, History, Split Review |
| History | Full log of split jobs, lineage view, re-split/mark-wrong actions |
| Settings | General, Detection, Review, Library, Integrations, Workers, Logs |

**Status icons** on episode rows:

- Split icon: episode was produced by Splitarr.
- Potential Double icon: duration flagged.
- Scan button: triggers one-off analysis.
- History button: opens episode modal → History tab.

---

## 13. Settings (All UI-Accessible)

**General**
- Watch folders
- Output folder
- Naming pattern (Sonarr-style)
- Cut mode: lossless `copy` / re-encode
- Original file retention period

**Detection**
- Black-frame threshold (%)
- Min black duration (sec)
- Silence threshold (dB)
- Use chapters (toggle)

**Review**
- Frames before/after (default: 6s)
- Frame interval (default: 2s)
- Global auto-split (default: OFF)
- Auto-open scan modal when potential double found (default: OFF)

**Library**
- Probe file durations on library scan (default: OFF)
- Show scan button on episode rows (default: ON)

**Integrations**
- Sonarr URL/API key
- Plex URL/token
- TMDB API key

**Workers**
- List of registered workers
- Max concurrent jobs

**Logs**
- In-app log viewer

---

## 14. Non-Functional Requirements

- **Raspberry Pi support:** backend + UI lightweight enough for Pi 4/5 when
  running only the controller. Remote workers handle heavy ffmpeg.
- **Lossless default:** no quality loss unless re-encode is explicitly enabled.
- **Docker deployment:** one-command install (`docker-compose up -d`).
- **Security:** no authentication in v1 (local network assumption), but
  architecture allows adding auth later. Optional API keys for integrations.
- **Scalability:** job queue stored in DB; multiple workers can pull jobs.
