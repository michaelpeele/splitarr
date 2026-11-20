# Splitarr — Design

> Living document — last updated: 2026-11-14 (Sprint 1 complete).

## Overview

Splitarr is a self-hosted web app for media files that contain **two episodes
in a single video file**. It detects the episode boundary, presents it for human
review, splits the file losslessly, renames the two outputs to Sonarr style,
and hands them to the configured output folder. It is built to mirror
**Curatarr**'s stack: React + Vite + TypeScript frontend, Python FastAPI
backend, SQLite via SQLAlchemy, multi-stage Docker build.

Sprint 1 (MVP) makes the core loop real: watch folder → scan → detect split
point → review → approve → two renamed outputs.

## Architecture

```
┌───────────────────────────────────────────────────────────────┐
│  splitarr container (app + Tailscale sidecar share netns)    │
│                                                               │
│   React SPA ──► FastAPI (:8000) ──► SQLite (./data/splitarr.db)
│                     │                                          │
│   /media (ro)  ◄────┤  ffmpeg / ffprobe (subprocess)           │
│   /output (rw)  ◄───┘  split outputs written here             │
│                                                               │
│   Tailscale sidecar ── Serve/Funnel ──► host :8010 → :8000     │
└───────────────────────────────────────────────────────────────┘
```

### Components

- **Frontend** — React 18 + Vite + TypeScript. Pages: Dashboard (scan +
  progress), Queue (review list + `ReviewModal`), Settings (folders, output
  folder, detection toggles). Polls queue every 2s while a live job runs.
- **Backend (FastAPI)** — routers `queue`, `settings`, `folders`; services
  `scanner`, `detector`, `splitter`, `renamer`, `settings_store`.
- **Detector** — `ffprobe` duration/info, then ordered candidate detection:
  chapters → black frames (`blackdetect`) → silence (`silencedetect`).
- **Splitter** — two lossless `ffmpeg -c copy` cuts (part 2 uses output
  seeking so no keyframe-skipping), then renames via the Renamer and records
  `MediaFile` rows.
- **Renamer** — filename parser + Sonarr-style output naming.

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Split-point band 25%–75%** | A two-episode boundary must sit near the middle; candidates outside the band are treated as intros/credits and discarded unless no in-band candidate exists. Candidates are ranked by closeness to 50% and deduped (≤1.0s apart). |
| **Output to configured folder, keep source 7 days, fail on collision** | Matches the spec; `rename_output_files` raises on an existing target so a re-run never silently clobbers a good split. |
| **Containers run as host user (`PUID`/`PGID`, default 1000:1000)** | Split outputs land in a host bind mount; running as the host user means files are host-owned, not root-owned. |
| **Host port 8010** | Portainer owns 8000 on this host; the app runs on 8000 inside the container and is exposed on 8010. |
| **Funnel enabled, no auth (v1)** | Accepted risk for early access. Documented as a known limitation; auth is deferred to a later phase. |
| **SQLite (file-based)** | Single-user self-host; zero external dependencies. |
| **FastAPI BackgroundTasks + in-process job table** | No Redis/queue broker; scan and split run after the response and open their own DB sessions (safe across threads). |

## Data Model

Canonical schema lives in `DATABASE_ENTITIES.md`. Core Sprint-1 tables:
`settings`, `watched_folders`, `episode_files`, `split_jobs`, `media_files`,
`scan_tasks`. `series`/`seasons`/`episodes`/`show_profiles`/
`split_point_history`/`worker_nodes` are defined for later phases.

Job lifecycle:

```
pending → analyzing → awaiting_review → processing → completed
                                              ↘ failed
pending/analyzing/awaiting_review/processing → cancelled
```
