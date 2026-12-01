# PLAN — Job timestamps and time zone display

> Context for the `Job timestamps with a time zone display setting` task in
> `plan.md`.

## Goal

Show when each split job entered the log, stored in UTC and rendered in a time
zone the user picks in Settings. The time zone only changes display: no stored
value, API payload or scheduling decision changes with it.

## Current behaviour

- `SplitJob.created_at` (server default `now()`) and `updated_at`
  (`onupdate=now()`) exist and are UTC, but SQLite stores them naive.
- `schemas.SplitJobOut` exposes `created_at` only; `updated_at` is not returned.
- `frontend/src/api/client.ts` already types `created_at` as optional.
- Nothing renders a job timestamp; `frontend/src/utils/format.ts` only formats
  durations.
- Settings stores arbitrary JSON per key through `PUT /settings/{key}`, so no
  new endpoint is needed for a time zone value.
- `frontend/src/pages/Settings.tsx` reads settings once on mount and saves with
  `api.updateSetting(key, { value })`.

## Design

### Backend

- `SplitJobOut`: add `updated_at` and a `field_serializer` for both timestamps
  that marks naive values as UTC, so every client receives
  `2026-11-30T23:43:12+00:00` (or `Z`) instead of a bare local-looking string.
  Apply the same serializer style to any other schema that gains a timestamp in
  this task; do not change existing fields' values.
- No model change; the columns already store UTC.
- Settings key `display_timezone` (string, IANA name, default `""` = browser
  local). Saved through the existing generic settings route; a test asserts the
  round-trip and the default.

### Frontend

- `utils/format.ts`: add
  `formatDateTime(value: string | null | undefined, timeZone?: string)` using
  `Intl.DateTimeFormat` (`dateStyle: 'medium'`, `timeStyle: 'short'`), returning
  `—` for null/invalid and falling back to `timeZone: undefined` when the value
  is unknown to the browser.
- `hooks/useDisplayTimezone.ts`: read `display_timezone` from `GET /settings`,
  cache it at module scope, and expose `{ timeZone, setTimeZone }` so Queue and
  Log do not each refetch. `setTimeZone` persists with `api.updateSetting` and
  updates the cache; subscribers re-render.
- `Settings.tsx`: new "Display" card (same pattern as the archive card) with a
  time zone `<select>`: "Browser default (UTC+offset)" plus
  `Intl.supportedValuesOf('timeZone')` when available, otherwise a curated list
  (UTC, Europe/London, Europe/Berlin, America/New_York, America/Chicago,
  America/Denver, America/Los_Angeles, Asia/Tokyo, Australia/Sydney). Save
  writes `display_timezone`; a short note states "Stored in UTC, display only".
- `Queue.tsx`: add a `Created` column (after Status, before Actions) using
  `formatDateTime(job.created_at, timeZone)`; row `title` shows
  `Updated: ...` from `updated_at` when present. Keep the column header short so
  the table stays narrow alongside the compact ID→Detection columns.
- The Log page consumes the same hook and formatter when it lands.

## File map

- `backend/schemas.py` — `updated_at`, UTC field serializer.
- `backend/tests/test_queue_review_api.py` or `test_api_flow.py` — timestamp
  serialization assertions; settings round-trip test.
- `frontend/src/utils/format.ts` — `formatDateTime`.
- `frontend/src/hooks/useDisplayTimezone.ts` (new).
- `frontend/src/pages/Settings.tsx` — Display card and selector.
- `frontend/src/pages/Queue.tsx` — Created column.
- `frontend/src/api/client.ts` — time zone setting typing if useful.

## Ordered steps

1. Serialize `created_at`/`updated_at` as explicit UTC in `SplitJobOut`; test.
2. Confirm `PUT /settings/display_timezone` round-trips and defaults to browser
   local; test.
3. Add `formatDateTime` and the time zone hook.
4. Add the Settings Display card.
5. Add the Created column to the Split jobs table.
6. `tsc --noEmit`, backend suite, browser check that changing the selector
   re-renders existing timestamps without reloading data.

## Tests

- Backend: job payload `created_at` and `updated_at` end with `+00:00` (or `Z`);
  an explicit UTC value is unchanged; settings round-trip for
  `display_timezone`.
- Frontend: `npx tsc --noEmit`; manual check of two zones (e.g. UTC and
  America/Los_Angeles) showing different clock times for the same row.

## Acceptance criteria

- Every split job row shows a timestamp that changes when the Settings time zone
  changes, with no scan or job data rewritten.
- Timestamps are unambiguous UTC on the wire and in the database.
- Browser-default mode renders the viewer's local time.

## Risks

- Naive SQLite datetimes can be misread as local; the serializer is the single
  place that fixes this, so do not format timestamps anywhere else.
- `Intl.supportedValuesOf` is not available everywhere; the curated fallback
  must always include UTC and the browser default.
- Changing display time zone must never touch `created_at`/`updated_at` values.
