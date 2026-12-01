# PLAN — Real Log page and log store

> Context for the `Real log store and API` (Backend) and `Wire the Log page to
> real entries` (Frontend) tasks in `plan.md`.

## Goal

Replace the placeholder Log page with a view of what Splitarr actually did:
scans, analyses, splits, queue actions, archive purges and errors, with level
filtering, a retention window, live monitoring, time-zone-aware timestamps and a
Delete action.

## Current behaviour

- `frontend/src/pages/Log.tsx` renders four hard-coded rows, and its Refresh,
  Monitor live, level, retention, Save and debug controls do nothing.
- `frontend/src/pages/Settings.tsx` links to it as a UI shell.
- Backend loggers exist (`splitarr.scanner`, `splitarr.queue`,
  `services.library_scan`), but records only go to stdout; there is no store,
  endpoint or query surface.

## Design

### Storage

- `models.LogEntry`: `id`, `created_at` (UTC, indexed), `level` (`INFO`,
  `WARNING`, `ERROR`, `DEBUG`), `source` (logger/component name), `message`,
  `job_id` (nullable), `scan_id` (nullable).
- `services/log_store.py`:
  - `log_event(level, message, *, source=None, job_id=None, scan_id=None)` —
    the explicit API used by queue/scanner/scan code for user-visible events.
  - `QueueLogHandler(logging.Handler)` — formats `splitarr.*` records into the
    same shape and enqueues them.
  - One writer thread drains a bounded `queue.Queue` (max ~5000, drop oldest on
    overflow), inserting batches of up to 100 rows or every 1s, with a 5-attempt
    backoff on `OperationalError`. This keeps ffmpeg and scan threads off the
    SQLite write path.
  - The handler ignores its own logger name to avoid recursion.
  - `purge_expired(db, days)` deletes rows older than the retention window.
- Lifespan (`main.py`): install the handler once, purge at startup, and purge
  hourly from the existing archive-sweep thread (or its own daemon).
- Retention setting `log_retention_days` (default 7); validated 1–365.

### API

New `routers/logs.py`, mounted at `/api/v1/logs`:

- `GET ""` — params `level`, `q`, `limit` (default 200, max 500), `after_id`,
  `before_id`; newest first; returns `{ entries: [...], last_id }`. `after_id`
  powers live polling without re-reading the page.
- `DELETE ""` — clears all entries (the page's Delete). Optional `level` to clear
  one level. Returns `{ deleted }`.
- `GET /levels` — configured retention plus the levels present, for the filter
  UI.

### Events worth recording

- Library scan: started (library, scope), season changed (folder, file count),
  completed/cancelled/failed with counters.
- Split job: created/queued, analysis finished with method and candidate count,
  auto-split decision, split started, completed (outputs), failed with the
  ffmpeg error tail, cancelled, approved/rejected, hidden (single and batch).
- Probe pass start/finish, archive purge count, settings changes that affect
  splitting (thresholds, probe, archive).

### Frontend

`Log.tsx` becomes a real table:

- Load on mount with the selected level; Refresh button; "Monitor live" toggle
  that polls every 2s with `after_id` and appends rows.
- Level select (All/Info/Warn/Error/Debug), optional message search box.
- Retention select + Save, persisted as `log_retention_days`; show the note that
  older entries are purged on the next sweep.
- Delete button with confirmation, then reload.
- Timestamps rendered with `formatDateTime` and the time zone from
  `useDisplayTimezone` (see PLAN-job-timestamps-timezone); show full UTC value in
  the row `title`.
- Empty, loading and error states; row count; monospace level column reuse the
  existing `.log-table` styles.
- Remove the misleading "Debug entries are shown in this placeholder view"
  banner; keep a warning only when Debug is the active filter.
- Update the Settings ShellCard description to remove "(UI shell)".

## File map

- `backend/models.py` — `LogEntry`.
- `backend/database.py` — any index additions for `log_entries`.
- `backend/services/log_store.py` (new) — handler, writer, purge, `log_event`.
- `backend/routers/logs.py` (new) — GET/DELETE/levels.
- `backend/main.py` — router, handler install, purge schedule.
- `backend/routers/queue.py`, `backend/services/scanner.py`,
  `backend/services/library_scan.py`, `backend/services/archive.py` — explicit
  `log_event` calls at the events above.
- `backend/tests/test_log_store.py`, `test_logs_api.py` (new).
- `frontend/src/pages/Log.tsx` — real view.
- `frontend/src/api/client.ts` — log types and methods.
- `frontend/src/pages/Settings.tsx` — ShellCard wording.
- `frontend/src/styles.css` — any toolbar/empty-state tweaks.

## Ordered steps

1. Model + `log_store` (enqueue, batch writer, purge) with unit tests.
2. Install the handler and startup/hourly purge.
3. `logs` router with filters, pagination and clear; API tests.
4. Add explicit events to queue, scanner, library scan and archive.
5. API client + Log page rewrite (load, filters, refresh, live, delete).
6. Retention save and time zone display.
7. `tsc --noEmit`, backend suite, browser check of live updates during a scoped
   scan.

## Tests

- Store: enqueue→insert, batch flush, overflow drops oldest, purge removes only
  expired rows, handler ignores its own records.
- API: level filter, `after_id` pagination, `q` search, limit clamp, DELETE
  clears and reports the count.
- Events: an approved job and a completed scan each produce a readable entry
  with the right `job_id`/`scan_id`.
- Frontend: `npx tsc --noEmit`; manual live-monitor check with a running scoped
  scan.

## Acceptance criteria

- The Log page shows real entries with timestamps, levels and sources; Refresh
  and Monitor live work.
- Retention is configurable and enforced; Delete clears the log.
- Logging never blocks a scan or split and never raises into the caller.
- No placeholder text or fake rows remain.

## Risks

- Logging from the DB writer can recurse; filter by logger name and never log
  from `services.log_store`.
- High-volume debug logging could grow the database; bounded queue, retention
  and a max 500-row API limit are the guards.
- Writing logs while a scan commits can contend for SQLite; batching plus WAL is
  required, and failures must drop entries rather than block.
