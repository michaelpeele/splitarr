# PLAN — Review table: inline actions, no ID, timestamps and sorting

> Context for the `Review table: inline row actions, no ID/Actions columns,
> timestamps and sorting` task in `plan.md`. This doc owns the table shape;
> `PLAN-review-queue-actions.md` owns the hide API and batch rules, and
> `PLAN-job-timestamps-timezone.md` owns the formatter and time zone setting.

## Problem

- The Split jobs table has an **Actions** column that is empty for most rows
  (terminal jobs have no action) and a separate **ID** column that is backend
  noise.
- Row actions are not where the user looks: they want ✓ and ✗ immediately next
  to the filename text, for every row that is not `completed`/`failed`/
  `cancelled`.
- There is no timestamp and no sorting; `GET /queue` always returns newest
  first with a 100-row limit.

## Goal

One dense table: checkbox, Filename (with inline ✓/✗), Expected Episodes,
Detection, Status, Created. No ID column, no Actions column. Sortable headers.

## Design

### Columns

| Column | Content |
| --- | --- |
| checkbox | bulk selection (unchanged) |
| Filename | `original_filename`, ellipsised, followed by inline icon buttons |
| Expected Episodes | as today |
| Detection | as today |
| Status | `StatusBadge` + `publish_status` line |
| Created | `formatDateTime(job.created_at, timeZone)` from the time zone plan |

Apply the compact font to Filename, Expected Episodes and Detection only (the
other plan's `.cell-compact` idea moves here).

### Inline row actions

Inside the Filename cell, after the text:

- `awaiting_review`: ✓ approve at the detected point (calls the existing approve
  endpoint with the job's selected point), ✗ cancel.
- `pending`, `analyzing`: ✗ remove (cancel + hide, per the queue-actions plan).
  ✓ is not shown because there is nothing to approve yet.
- `processing`: no buttons (a live ffmpeg cannot be acted on).
- `completed`, `failed`, `cancelled`: trash icon (hide the row), per the
  queue-actions plan.

Buttons are 24px icon buttons with `aria-label` and `title`, grouped in
`.row-actions` with `white-space: nowrap`; the filename keeps `cell-ellipsis`
and shrinks to make room (`flex: 1 1 auto; min-width: 0`). On mobile the icons
stay visible; the filename may ellipsise more.

### Sorting

- Client-side over the loaded page (limit is 100): sortable headers for
  Filename, Expected Episodes, Detection, Status, Created.
- Click cycles asc → desc → default (Created desc, id desc). Show an arrow and
  `aria-sort`. Selection survives a sort. No refetch.
- Default stays the server order (Created desc, id desc) so live jobs appear on
  top.
- Do not add server-side sort parameters in this task; note the 100-row limit as
  a follow-up if the log grows.

### Batch bar

Unchanged from `PLAN-review-queue-actions.md`: approve/cancel only when the
selection has `awaiting_review` jobs, remove for pending, delete for terminal.

## File map

- `frontend/src/pages/Queue.tsx` — columns, inline actions, sort state.
- `frontend/src/api/client.ts` — no new methods beyond the hide/approve ones.
- `frontend/src/styles.css` — `.row-actions`, `.row-icon-button`,
  `.cell-compact`, sort indicator, filename cell flex.
- `frontend/src/utils/format.ts` — `formatDateTime` (delivered by the time zone
  plan; this task consumes it).

## Ordered steps

1. Remove the ID and Actions columns; move approve/cancel/remove/delete into the
   Filename cell.
2. Wire each icon to the existing approve/cancel endpoints and the hide methods
   from the queue-actions task.
3. Add the Created column using the shared formatter and display time zone.
4. Add sortable headers with arrow state and stable tie-break by id.
5. Compact font and row-action styling.
6. `tsc --noEmit`; browser check at desktop and mobile widths.

## Tests

- `npx tsc --noEmit`.
- Browser: awaiting_review row shows ✓/✗; pending shows only ✗; processing shows
  none; terminal shows trash; sorting by each header changes order and keeps the
  checkbox selection; no `ID` or `Actions` header remains.

## Acceptance criteria

- No ID column and no Actions column.
- ✓/✗ appear directly beside the filename for non-terminal rows, with the
  actions the queue-actions plan defines.
- A Created timestamp is visible and sorting works on every listed column.
- The table fits the page at 1440px and remains usable at 390px.

## Risks

- Icon-only actions need clear `aria-label`/`title` text; keep the hover text.
- Client-side sort must not reorder rows between clicks in a way that loses
  selection; sort the array copy, not the state in place.
- Live polling (every 2s while a job is live) must preserve the current sort.
