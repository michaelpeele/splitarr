# PLAN — Phase 4: Advanced Features & Polish

> Context for the `Backend` and `Frontend` Phase 4 sprint tasks in `plan.md`.
> Source of truth: `ROADMAP.md` Phase 4, `DATABASE_ENTITIES.md`
> (`worker_nodes`), `TECHNICAL.md` (deployment).

## Goal

Production-hardening and integrations. Lower priority than Phase 3; kept in its
own sprints so it can be deferred without blocking Phase 3.

## Backend tasks

### 1. Radarr integration (split movies)
- File map: `backend/services/radarr.py` (new), `backend/routers/integrations.py`
  (new), `backend/schemas.py`.
- Steps: optional Radarr base URL + API key in settings; after a movie split,
  trigger Radarr refresh/scan for the output folder. Feature-flagged off by default.
- Tests: mocked Radarr client; refresh called only when configured; disabled path
  is a no-op.

### 2. Plex/Sonarr webhook events
- File map: `backend/routers/webhooks.py` (new).
- Steps: receive Plex/Sonarr webhook POSTs (scans, library changes) and enqueue a
  scoped scan; validate a shared secret.
- Tests: valid payload enqueues scan; bad secret rejected; TV only.

### 3. Notifications (Telegram/Discord)
- File map: `backend/services/notify.py` (new).
- Steps: post split-complete / failure notifications to a configured webhook or
  bot token; off by default.
- Tests: message built for completed and failed jobs; send failure is logged, not
  fatal.

### Validation (Backend)
- `(validation: Backend)` sprint task runs `make check` in the sprint worktree.

## Frontend tasks

### 1. Optional authentication (open-internet)
- File map: `backend/main.py` (auth middleware), `frontend/src/...` login screen.
- Steps: optional single-user password gate (env-driven); off by default so LAN
  behavior is unchanged.
- Tests: auth off = open; auth on = protected routes 401 without session.

### 2. Worker node registration UI
- File map: `backend/routers/workers.py` (new), worker registration component.
- Steps: list/register/remove `worker_nodes`; heartbeat status display.
- Tests: register/list/remove; offline status after stale heartbeat.

### 3. Enhanced logging and metrics
- File map: `backend/services/metrics.py` (new), `/api/metrics` route.
- Steps: structured job/scan metrics (counts, durations, failures) and a health
  summary.
- Tests: metrics reflect completed/failed jobs.

### 4. Optional logo/title-card detection (OpenCV)
- File map: `backend/services/detector.py` (extend), `requirements.txt`.
- Steps: optional template-match pass for title cards; feature-flagged, off by
  default; falls back to existing detection.
- Tests: disabled path unchanged; enabled path returns candidates when a reference
  image is set.

### 5. User-provided reference images per show
- File map: `backend/routers/references.py` (new), settings.
- Steps: upload/store a per-show reference image used by task #4.
- Tests: upload/list/delete; path-traversal guarded.

### Validation (Frontend)
- `(validation: Frontend)` sprint task runs `make check` in the sprint worktree.

## Acceptance

- Every integration is opt-in/off by default; LAN behavior unchanged.
- `make check` and `make verify-sandbox` pass.
- Local commit only; no push. Prod changes need a separate Safety Gate.

## Risks

- External integrations (Radarr/Plex/Telegram) add failure modes; keep them
  non-blocking and feature-flagged.
- Auth changes can lock out the Funnel path; document rollback (disable auth).