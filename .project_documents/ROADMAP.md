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
- [x] **Atomic Design frontend restructure** — complete 2026-11-20. `frontend/src/`
      uses atoms → molecules → organisms with shared `theme/`, `hooks/`, `api/`,
      `utils/`, `navigation.ts`, `context/`, and `data/`. Commit `7b89c45`.
- [x] **Curatarr-like library UI** — UI-only pass complete 2026-11-20. Mockups
      approved before build. Splitarr dark palette and TV-only scope retained.
      Commit `7b89c45`. Promoted to `:8010` on 2026-11-20 after Safety Gate.

## Phase 2 — Library & TMDB Integration

- [x] TMDB API client + metadata storage (backend only, local commit `b6bc5d5`)
- [x] TV show library UI (poster grid; no movies; anime not yet reviewed)
- [x] Show detail UI (backdrop, info, seasons; backend episode list)
- [x] Show filter UI: `Candidates` default / `All` / `Hidden` with unhide
- [x] Per-show hide UI for TV shows
- [x] Episode list with runtime flags and per-episode "Approve as is"
      (backend API local `fe23a6f`; per-episode UI action wiring complete locally,
      local only, not promoted)
- [x] Episode review UI: frame thumbnails, larger selected frame, `<<` / `>>`
      navigation, and `<-` back to episode list
- [x] Override action from the frame/thumbnail view
      (backend API local `fe23a6f`; per-episode UI action wiring complete locally,
      local only, not promoted)
- [x] Scan API for one episode/season/show (backend only, local, not promoted; UI buttons pending)
- [x] Background library scan jobs with progress updates (local commit `b6bc5d5`)
- [x] File metadata cache (raw TMDB JSON retained; parsed-field backfill)
- [x] Potential double-episode flagging via runtime heuristic (local commit `483f487`)

UI-only Phase 2 pass completed 2026-11-20 in commit `7b89c45`: Library, Show
Detail, Episode Review, Settings, Updates, Activity, and Log were placeholder
screens. It was promoted to prod after Safety Gate; LAN, tailnet HTTPS, Funnel,
deep links, and served bundle hash verified. Backend core metadata + scan was
added locally in commit `b6bc5d5`: env-only `TMDB_KEY`, include-only libraries,
raw TMDB JSON caching, library/show APIs, and two-phase hide with Sync. UI wiring
to those APIs is complete locally and not promoted. Prod still serves the
placeholder-screen UI. Runtime double-episode heuristic was added locally in
`483f487` with global defaults and per-show/per-season overrides; it is not
promoted. Per-episode action APIs were added locally in `fe23a6f`; per-episode
UI action wiring is complete locally and not promoted. Scoped scan APIs were
added locally in a new uncommitted slice: explicit `library_id`, one global
active scan, and shared progress/stop. Plex OAuth, Curatarr backend wiring, and
Phase 3 stay out of scope. The remaining Plex/Curatarr design pass is documented
in `.project_documents/BACKEND_FOLLOWONS_ANALYSIS.md` and awaits explicit
go-ahead.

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
