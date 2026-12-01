# PLAN — Scan progress: source and file labels

> Context for the `Scan progress shows source and file separately` task in
> `plan.md`.

## Problem

The library scan progress line shows the raw stable key:

```
3:Saturday Night Live/Season 00/HQ Videos,Dress rehearsals,Promos,Backstage/HQ videos from episodes (season 3-30)/season 22/2/Saturday Night Live - Airport.mp4
```

`3` is the `LibraryRoot.id`, not a source number, and it is stored glued to the
relative path in `ScanTask.current_file`. The user cannot tell which mounted
root is being scanned and reads the prefix as a meaningless index.

## Goal

Show two labelled values while a scan runs:

```
Source   /media/tvshows1
File     Saturday Night Live/Season 00/.../Saturday Night Live - Airport.mp4
```

Keep the stored column unchanged (it is also used by split-output filtering and
probe progress), and derive the labels in the API so there is no migration.

## Design

### Backend

- `schemas.LibraryScanOut`: add `current_source: Optional[str]` and
  `current_path: Optional[str]`.
- `routers/libraries.py`: add `scan_out(db, task) -> LibraryScanOut` that:
  - splits `task.current_file` on the first `:` when the prefix is all digits;
  - loads `LibraryRoot` for that id and returns `current_source = root.path`,
    `current_path = rest`;
  - for the walk phase (`"finding files · /abs/path"`) returns
    `current_source = None`, `current_path = `/abs/path`` (and keeps
    `current_file` as-is);
  - otherwise falls back to `current_source = None`,
    `current_path = current_file`.
- Use `scan_out` in every scan response: start, active, get, stop (both
  `libraries.scan_router` and the scoped scan router), and keep `current_file`
  populated for backwards compatibility.
- No model change; `current_file` keeps storing the stable key.

### Frontend

- `api/client.ts` `BackendLibraryScan`: add `current_source`, `current_path`.
- `data/library.ts`: `LibraryScan.currentSource`, `currentPath`, mapped in
  `adaptScan`; keep `currentFile`.
- `pages/Library.tsx` and `pages/Activity.tsx`: render two labelled lines
  (`Source` and `File`) with `word-break: break-all`/ellipsis, full value in
  `title`. On mobile keep only the File line plus a short source basename to
  avoid a third line.
- `styles.css`: `.scan-current-label` (muted, 9–10px uppercase) and
  `.scan-current-value`; wrap both in `.scan-current-grid`.

## File map

- `backend/schemas.py` — two optional fields.
- `backend/routers/libraries.py` — `scan_out` helper and four endpoints.
- `backend/routers/scoped_scans.py` — scoped start uses the helper.
- `backend/tests/test_scoped_scans.py` or `test_library_metadata.py` — API fields.
- `frontend/src/api/client.ts`, `frontend/src/data/library.ts`.
- `frontend/src/pages/Library.tsx`, `frontend/src/pages/Activity.tsx`.
- `frontend/src/styles.css`.

## Ordered steps

1. Add the schema fields and `scan_out`; use it in the library scan endpoints.
2. Use it in the scoped scan endpoint.
3. Tests for a scoped scan: `current_source` equals the root path,
   `current_path` equals the relative path, and no value starts with `N:`.
4. Map the fields in the frontend and render the labelled lines.
5. `tsc --noEmit`; browser check during a scoped scan.

## Tests

- Backend: after starting a scoped scan of a show, poll once and assert
  `current_source == str(root_path)` and `current_path` is root-relative; assert
  `current_file` still contains the stable key.
- Backend: a task with `current_file="finding files · /media/tvshows2"` returns
  `current_source is None` and the path.
- Frontend: `npx tsc --noEmit`; visual check that `3:` is never displayed.

## Acceptance criteria

- The scan UI never shows the numeric root prefix; it names the source root and
  the file separately.
- Both values are available from the API for any scan state (walking,
  processing, stopped).
- No database migration and no change to `current_file` semantics.

## Risks

- Relative paths can be very long; wrap or ellipsis them, never widen the page.
- `current_file` also carries walk-phase text; the splitter must only treat an
  all-digit prefix as a root id.
- Other pages (Activity, flyers) consume `currentFile`; keep it populated.
