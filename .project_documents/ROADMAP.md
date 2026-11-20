# Splitarr — Roadmap

## Phase 1 — MVP (Complete 🏁)

**Goal:** functional split tool with manual review.
Status: **completed 2026-11-20.** All pipeline components implemented,
tested, and verified end-to-end in sandbox and production.

- [x] Project scaffold (backend, frontend, Dockerfile, compose)
- [x] Database schema + conftest env-pinning
- [x] Scanner (polling scan; watchdog wired behind `SPLITARR_ENABLE_WATCHDOG=1`)
- [x] Filename parser (`E01E02`, `E01-E02`, `E01-02`, `E0102`, real filenames)
- [x] ffprobe integration (duration/stream info)
- [x] Black-frame + silence detection with `rank_split_points`
- [x] Lossless `-c copy` split (part 2 uses output seeking)
- [x] Renaming to Sonarr style (`_output_name`)
- [x] Background job execution (own DB session per task)
- [x] Basic Queue page (2s polling during live jobs, submitting state)
- [x] Frame strip UI with frame-serving endpoint
- [x] Manual split point selection with synchronous validation
- [x] Settings page (watch folders, output folder, detection toggles)
- [x] Docker image build (multi-stage, healthcheck)
- [x] **29 automated tests pass** in container (parser, ranking, API smoke)
- [x] E2E split verification in sandbox (718.306s → two outputs)

**Success criteria:** User drops a dual-episode file into a watch folder,
Splitarr finds it, detects a mid-point candidate, user approves, Splitarr
produces two renamed `.mkv` outputs in the configured output folder.

---

## Short-term

- [x] **End-to-end MVP test** — verified in sandbox (dummy + real 507MB file).
- [x] **Output folder handling** — split outputs write to the configured
      output folder (settings → `OUTPUT_DIR`).
- [x] **Production deploy** — Pre-Promotion Safety Gate (plan §6) passed
      2026-11-20; `docker compose up -d --build`; LAN `:8010`, tailnet HTTPS,
      Funnel, and E2E split into prod `/output` all verified.
- [x] **Frame-serving endpoint** — `GET /queue/{id}/frames` +
      `GET /frames/{token}` (path-traversal guarded); `FrameStrip` wired into
      `ReviewModal`.
- [x] **Settings toggles wired** — global `auto_split` (default off; only for
      dual-episode files with detected points) and `probe_on_scan`.
- [x] **Permanent sandbox harness** — `make verify-sandbox` checks 8011/8012
      without touching prod on 8010.
- [ ] **Atomic Design frontend restructure** — migrate `frontend/src/` from flat
      components/pages into atoms → molecules → organisms hierarchy with shared
      `theme/`, `hooks/`, `api/` dirs. Use MetaDatarr as pilot template
      (smallest frontend). See MetaDatarr `.project_documents/` for reference.
- [ ] **Curatarr-like library UI** — defer until after Atomic Design restructure.
      Keep Splitarr's current dark palette; borrow Curatarr's poster-grid layout,
      filters, and card actions. TV shows only. Anime stays a later candidate
      review; no movie support. Mockups required before build.

## Phase 2 — Library & TMDB Integration

- [ ] TMDB API client + metadata storage
- [ ] TV show library (poster grid; no movies; anime checked later if candidates)
- [ ] Show detail page (backdrop, info, seasons)
- [ ] Show filter: all / hidden; hidden-only view with unhide
- [ ] Per-show hide action for known non-double-episode series
- [ ] Episode list with runtime flags and per-episode "Approve as is"
- [ ] Episode review modal: frame thumbnails, larger selected frame, `<<` / `>>`
      navigation, and `<-` back to episode list
- [ ] Override action from the frame/thumbnail view
- [ ] Scan buttons per episode/season/show
- [ ] Background scan jobs with progress updates
- [ ] File metadata cache (no redundant probes)
- [ ] Potential double-episode flagging via runtime heuristic

## Phase 3 — Learning, Automation & Repair

- [ ] Show profiles and split-point history
- [ ] Per-show auto-split toggles
- [x] Global auto-split toggle (implemented and verified; default off)
- [ ] Confidence tracking from approvals and overrides
- [ ] Automatic mode by season after enough accepted selections (threshold TBD)
- [ ] Automatic mode by show from show list after confidence threshold met
- [ ] "Use Show Default" in review UI
- [ ] Mark-as-wrong feedback
- [ ] Re-split (with concat reconstruction)
- [ ] Lineage view in episode history
- [ ] Profile reset

## Phase 4 — Advanced Features & Polish

- [ ] Optional logo/title-card detection via OpenCV template matching
- [ ] User-provided reference images per show
- [ ] Radarr integration (for split movies)
- [ ] Authentication (optional, for open internet)
- [ ] Notifications (Telegram/Discord)
- [ ] Plex/Sonarr webhook events
- [ ] Worker node registration UI
- [ ] Enhanced logging and metrics
