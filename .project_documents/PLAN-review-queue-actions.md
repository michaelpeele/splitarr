# PLAN — Review queue actions and discardable job log

> Context for the `Hideable split-job log` (Backend) and `Status-aware Review
> actions` (Frontend) tasks in `plan.md`.

## Goal

Make the Review → Split jobs table behave like a log: each row offers only the
action its status allows, the batch bar only offers actions that apply to the
selection, and the whole log can be discarded ("Delete" in the UI, hidden in the
backend). No history row is ever hard-deleted, so a discarded job cannot be
re-created or double-split by a later scan.

## Current behaviour

- `frontend/src/pages/Queue.tsx` always shows "Approve selected" and "Cancel
  selected" in the batch bar, whatever is selected. `POST /queue/batch/approve`
  and `/queue/batch/cancel` already skip ineligible rows, so the buttons mostly
  do nothing.
- Per row: `awaiting_review` gets Review, `pending`/`analyzing` gets Cancel,
  terminal rows get no action at all.
- `pending` jobs can only be "cancelled", leaving them in the log; terminal rows
  can never be removed.
- `GET /queue` has no notion of a hidden/discarded job, so every completed,
  failed or cancelled job stays in the list for ever.
- The ID through Detection columns use the same font size as the rest of the
  table and are wider than they need to be.

## Design

### Backend — soft delete

- `models.SplitJob`: add `hidden` (`Boolean`, not null, default false) and
  `hidden_at` (`DateTime`, nullable). Migration goes in
  `database.py` `_SCHEMA_ADDITIONS["split_jobs"]`.
- `routers/queue.py` `list_queue`: always filter `SplitJob.hidden.is_(False)`.
  `status=all` keeps meaning "no status filter"; it does not resurrect hidden
  rows.
- New `POST /queue/{job_id}/hide`:
  - 404 when missing.
  - 400 when `status == "processing"` — never hide a job whose ffmpeg is live.
  - `pending` / `analyzing` become `cancelled` first, then hidden, so the two
    live-status guards (`REVIEW_QUEUE_LIVE_STATUSES`) stop seeing them.
  - `awaiting_review`, `completed`, `failed`, `cancelled` are hidden as-is.
  - Response: `{ "id": ..., "status": "hidden", "previous_status": ... }`.
- New `POST /queue/batch/hide`, body `{ job_ids: [int], statuses: [str] }`:
  - With `job_ids`: hide those rows (same per-row rules) and return
    `{ updated, skipped }`.
  - With `statuses`: hide every non-processing job whose status is listed and
    is not already hidden. This backs the top-right Delete when the visible list
    is limited to the 100-row page.
  - Never hide `processing`; count those as skipped.
- `SplitJobOut` gains `hidden` and `hidden_at` for completeness; the list still
  excludes hidden rows, so the UI does not need them.
- `_queue_review_episodes` needs no change: a hidden pending job is cancelled,
  and terminal jobs were never live.

### Frontend — actions by status

`Queue.tsx` action matrix (Split jobs tab):

| Status | Row action | Batch action when selected |
| --- | --- | --- |
| `awaiting_review` | Review | Approve selected / Cancel selected |
| `pending`, `analyzing` | Remove (× icon) | Remove selected |
| `completed`, `failed`, `cancelled` | Delete (trash icon) | Delete selected |
| `processing` | none | none |

- Batch bar: compute the selected statuses and render only the buttons that
  apply. With a mixed selection, render one button per applicable group, each
  labelled with its count ("Remove 3 pending", "Delete 2 finished").
- Top-right "Delete": a button in the Review page header, next to the tabs and
  the level filter. Confirms, then calls `/queue/batch/hide` with the terminal
  statuses currently visible (`completed`, `failed`, `cancelled`). Keep the word
  **Delete** in the UI; the API and column keep `hidden` semantics.
- Row actions use `Icon name="close"` for Remove and `Icon name="trash"` (already
  defined) for Delete, with `aria-label` text.
- `api/client.ts`: add `hideJob(id)` and `batchHideJobs(payload)`.
- After any action, reload jobs and clear the selection.

### Frontend — table shape

The column layout, inline ✓/✗ placement, removal of the ID and Actions columns,
timestamps and sorting are defined in
[PLAN-review-table-actions-sorting.md](PLAN-review-table-actions-sorting.md).
This doc still owns which action each status allows and the hide/delete API.

## File map

- `backend/models.py` — `SplitJob.hidden`, `SplitJob.hidden_at`.
- `backend/database.py` — two `_SCHEMA_ADDITIONS` entries.
- `backend/routers/queue.py` — hidden filter; `/hide`; `/batch/hide`.
- `backend/schemas.py` — `BatchHideRequest`, `HideJobOut`, `SplitJobOut` fields.
- `backend/tests/test_queue_hide_api.py` (new) — see tests below.
- `frontend/src/pages/Queue.tsx` — action matrix, batch bar, Delete, compact cells.
- `frontend/src/api/client.ts` — hide methods and response types.
- `frontend/src/styles.css` — `.cell-compact`, any action-button spacing.

## Ordered steps

1. Model + migration + `hidden` filter in `list_queue`; tests for exclusion.
2. Single-row `/hide` with the pending/processing rules; tests.
3. Batch `/hide` by ids and by statuses; tests.
4. API client methods and types.
5. Queue action matrix and batch bar rewrite; wire single and batch hide.
6. Top-right Delete with confirmation.
7. Compact column classes.
8. `tsc --noEmit`, backend suite, manual browser pass on Review.

## Tests

- `test_hide_pending_cancels_and_hides_it`, `test_hide_completed_keeps_status`,
  `test_hide_rejects_processing_job`,
  `test_hidden_jobs_are_absent_from_list_and_status_all`,
  `test_batch_hide_by_statuses_skips_processing`,
  `test_batch_hide_unknown_ids_report_skipped`.
- Existing queue tests must keep passing (approve/cancel/review-batch).
- Frontend: `npx tsc --noEmit`; browser check that pending shows Remove, terminal
  shows trash, approve/cancel only with `awaiting_review`.

## Acceptance criteria

- Approve/Cancel never appear for a selection with no `awaiting_review` job.
- `pending` rows can be removed with one click; terminal rows can be deleted one
  by one or in bulk; `processing` rows cannot.
- A deleted job never returns to the list, including through `status=all`.
- The top-right Delete discards the visible terminal log and reports the count.
- ID→Detection columns are visibly narrower/smaller and still readable.

## Risks

- Hiding live jobs would orphan a running ffmpeg; the `processing` guard and the
  pending→cancelled transition are the protection.
- The 100-row page limit means "Delete the log" must hide by status, not only by
  visible ids.
- `hidden` jobs still exist for lineage and split history; do not reuse a hidden
  job when a new review is queued (the live-status guard already excludes them).
