# Splitarr — High-Level Project Plan

> Living document — last updated: initial v1.

This plan describes the four development phases. Each phase has a goal,
a checklist of deliverables, and success criteria. Status is tracked per item
as `[ ]` (not started), `[~]` (in progress), or `[x]` (done).

Current status: **Phase 1 — MVP is written but NOT yet tested end-to-end.**

---

## Phase 1 — MVP: Core Splitting Pipeline

**Goal:** functional split tool with manual review.

Status: **In progress** — code written, not yet verified against real media.

- [x] Project scaffold (backend, frontend, Dockerfile, compose)
- [x] Database schema (jobs, settings, watched folders)
- [~] Folder watcher (polling or watchdog) — polling scan implemented; watchdog present in deps but need to confirm wired
- [x] Filename parser (extract series/season/episodes)
- [x] ffprobe integration
- [x] Black-frame + silence detection
- [x] Split with `-c copy`
- [x] Renaming to Sonarr style
- [x] Basic Queue page
- [x] Frame strip UI for review
- [x] Manual split point selection
- [x] Settings page (core options)
- [x] Docker image build
- [ ] ✅ **TEST end-to-end with `.test-media/Curious George - S01E01-02...mkv`**

**Success criteria:** User drops a dual-episode file into a watch folder,
Splitarr finds and displays it in the review UI, user approves, Splitarr
produces `S01E01.mkv` and `S01E02.mkv`.

**Immediate next steps (#2):**
1. Run backend + frontend locally against the test media.
2. Run a scan, confirm the Curious George file is detected as a dual episode.
3. Confirm detection finds a sensible split point (black-frame/silence/chapters).
4. Approve in the review UI, verify two renamed `.mkv` outputs appear.
5. Build & test the Docker image / docker-compose.
6. Fix whatever surfaces during testing; then re-verify.

---

## Phase 2 — Library & TMDB Integration

**Goal:** full media library view, similar to Sonarr.

Status: **Not started.**

- [ ] TMDB API client + metadata storage
- [ ] Shows page (poster grid)
- [ ] Show detail page (backdrop, info, seasons)
- [ ] Episode list with runtime flags
- [ ] Episode modal with tabs (Details, Files, History)
- [ ] Scan buttons per episode/season/show
- [ ] Background scan jobs with progress updates
- [ ] File metadata cache (no redundant probes)
- [ ] Potential double-episode flagging via runtime heuristic

**Success criteria:** User sees all shows with posters and episode metadata, can
click a show, see episode list, and manually trigger a scan on one episode.

---

## Phase 3 — Learning, Automation & Repair

**Goal:** intelligent, self-correcting automation.

Status: **Not started.**

- [ ] Show profiles and split-point history
- [ ] Per-show auto-split toggles
- [ ] Global auto-split toggle
- [ ] "Use Show Default" in review UI
- [ ] Mark-as-wrong feedback
- [ ] Re-split (with concat reconstruction)
- [ ] Lineage view in episode history
- [ ] Profile reset

**Success criteria:** After manually reviewing 3+ episodes of a show, Splitarr
suggests the correct split point automatically; user can enable auto for that
show.

---

## Phase 4 — Advanced Features & Polish

**Goal:** robust, production-ready tool.

Status: **Not started.**

- [ ] Optional logo/title-card detection via OpenCV template matching
- [ ] User-provided reference images per show
- [ ] Radarr integration (for split movies)
- [ ] Authentication (optional, for open internet)
- [ ] Notifications (Telegram/Discord)
- [ ] Plex/Sonarr webhook events
- [ ] Worker node registration UI
- [ ] Enhanced logging and metrics

**Success criteria:** Splitarr is feature-complete and can be distributed
publicly as a turnkey Docker app.
