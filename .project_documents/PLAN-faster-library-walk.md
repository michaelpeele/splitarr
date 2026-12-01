# PLAN — Season-directory fast path for the library walk

> Context for the `Season-directory fast path for the library walk` task in
> `plan.md`.

## Goal

Stop paying a full recursive walk of every library root on every scan. A season
whose directory has not changed since the last scan should be skipped without
listing its files, so a rescan costs a few directory stats per show instead of
one `stat` per episode.

## Current behaviour (measured 2026-12-01)

- `services/library_scan.py` `_collect_files()` uses `os.walk` over every root
  and returns a tuple per video file. A scoped rescan of one 46-file show still
  took ~43s because the whole 72k-file library was walked first.
- `_folder_fingerprint()` then stats each file in a folder and hashes
  name+size+mtime. `scan_fingerprints` stores one row per root/season. This
  removed per-file DB work for unchanged seasons, but not the walk or the
  per-file `stat`.
- Progress (`total_files`, `processed_files`) is derived from the full file list,
  and probe-only scans iterate every path.

## Design

### Fingerprint additions

- `models.ScanFingerprint`: add `dir_mtime` (`Float`, nullable) recording the
  season directory's own mtime when the fingerprint was stored.
- A directory's mtime changes when entries are added, removed or renamed inside
  it, which is exactly the "new episode landed" case. A file edited in place
  under the same name does **not** change it (see Risks).

### Walk

- New `_walk_library(db, library, task, *, full=False)` replacing `_collect_files`
  for metadata scans:
  - Recursive `os.scandir` instead of `os.walk`.
  - For each directory, `stat` the directory itself first (one call).
  - If not `full`, a `ScanFingerprint` row exists for that folder, `dir_mtime`
    matches, `file_count` matches, and the stored mappings still exist and have
    complete show metadata, skip the folder: add `file_count` to
    `unchanged_files`, add `file_count` to `total_files`, and do not list its
    files.
  - Otherwise list the directory, keep video files, compute the
    name+size+mtime fingerprint, recurse into subdirectories, and record the new
    fingerprint plus `dir_mtime` after the folder is processed successfully.
  - A folder with no stored row (new show or new season) is always listed and
    crawled.
- Return a small result object: `files` (only folders that need processing),
  `unchanged_files`, `total_files`, and `skipped_folders` for the progress line.
- `_run_library_scan_impl`: use the walk result; keep the existing per-folder
  grouping and per-file `_is_unchanged_mapped` checks for listed files. Progress
  starts at the walked total, and processed counts skipped files as they are
  credited.
- Probe-only scans always call the walk with `full=True` (they need every path).

### Scoped scans

- `source_keys_for_target()` currently calls `_collect_files` without a task to
  see new files on disk. Change it to resolve keys from the database only, and
  let the walk discover new files inside the target folders. A scoped scan then
  walks roots, skips untouched seasons without listing them, and completes with
  `unchanged_files == total_files` when nothing changed.
- If the target show or season has no stored fingerprints yet, behaviour is the
  current full walk.

### Escape hatch

- `POST /api/v1/libraries/{id}/scan` accepts an optional `full=true` body/query
  flag that skips all fast-path decisions (still writes fingerprints). This is
  the recovery path for an in-place file replacement.

## File map

- `backend/models.py` — `ScanFingerprint.dir_mtime`.
- `backend/database.py` — `scan_fingerprints.dir_mtime` schema addition.
- `backend/services/library_scan.py` — `_walk_library`, fingerprint recording,
  progress accounting, `source_keys_for_target`, probe path.
- `backend/routers/libraries.py` — optional full-scan flag.
- `backend/tests/test_library_metadata.py`,
  `backend/tests/test_scoped_scans.py` — fast-path coverage.

## Ordered steps

1. Add `dir_mtime` and record it whenever a folder fingerprint is stored.
2. Implement `_walk_library` with the fast path and the `full` switch.
3. Switch `_run_library_scan_impl` and the progress counters to the new result.
4. Update `source_keys_for_target` to be DB-only; keep `_process_file` filtering
   by target inside the scan.
5. Add the `full=true` escape hatch.
6. Tests and measurement.

## Tests

- Unchanged season: second scan does not list the season (monkeypatch
  `os.scandir` to count entries), reports `unchanged_files == file_count`, and
  leaves `processed_files == total_files`.
- New season folder: no fingerprint, files are read, fingerprint stored with
  `dir_mtime`.
- New episode in an existing season: directory mtime bumps, folder is listed,
  only the new file is processed.
- In-place edit with unchanged names: documented miss on the fast path, then
  `full=true` reprocesses it.
- Probe-only scan still visits every file.
- Scoped rescan of an unchanged show completes without reading files.

## Acceptance criteria

- A full rescan of an unchanged 72k-file library performs no per-file `stat` for
  untouched seasons and is materially faster than the current walk (record
  before/after wall time and `unchanged_files`).
- New shows and new seasons are always discovered and crawled.
- Existing scan tests, including stop/cancel and scoped scans, keep passing.

## Risks

- In-place file replacement (same name, no directory change) is invisible to the
  fast path. Mitigation: `full=true`, probe scans, and a note in the scan UI.
- Mappings can be deleted independently of the fingerprint (library cleanup);
  the fast path must verify mappings as well as `dir_mtime` before skipping.
- Progress totals become estimates that include skipped files; keep
  `processed_files <= total_files` and never count the same file twice.
- Skipping a folder means its stored size/mtime and duration are not refreshed;
  this is intentional, and `full=true` is the recovery.

## Progress counters

A folder skipped by the walk was counted in `total_files` but never in
`processed_files`, so a finished fast rescan showed a few percent (for example
5% instead of 100%). The scan loop now starts `processed` at the walk's
`unchanged` count, and the UI reports 100% for a completed or partial scan.

A scoped scan also walked every root of the library because `only_dirs` used
`starts or [""]` for roots without a target folder; it now skips those roots.

### Re-measured 2026-11-30 (after the metadata negative cache and root skip)

- Whole-library rescan: **241s** for 72,376 files, 72,304 unchanged, progress
  reached 72,376 / 72,376 (100%) on completion (was 410s and 5% before).
- Scoped show scans finish in seconds and report their own file count
  (18/18, 6/6 instead of counting the whole library mid-walk).

## Measured result (2026-12-01, library 1, 72,376 files)

| Scan | Walk | Duration | unchanged | processed |
| --- | --- | --- | --- | --- |
| 40 | old `os.walk` + per-file DB check | 691s | 60,491 | 72,376 |
| 42 | new walk, first pass (fills directory mtimes) | 372s | 62,980 | 3,456 |
| 43 | new walk, warm fingerprints | 410s | 69,162 | 3,379 |
| 44 | `full=true` | 406s | 69,106 | 72,376 |

- 69,162 of 72,376 files are skipped without a per-file `stat` or DB read, and
  a normal scan is ~1.7x faster than the old one (691s → ~410s).
- With a warm page cache the full walk costs only ~34s more than the fast one
  (44 vs 43), so the walk is no longer the bottleneck. The remaining ~6 minutes
  is 3,379 files re-read because their show metadata is incomplete (76 shows
  have no TMDB match), which `_is_unchanged_mapped()` retries forever. Fixing
  that is `PLAN-metadata-provider-fallbacks.md`; a negative cache for shows that
  will never match would remove the rest.
- `full=true` genuinely re-lists everything, and because the processing loop
  still compares folder fingerprints it re-reads an in-place edit (the recovery
  path the fast walk documents as its one blind spot).

### Bugs found and fixed while measuring

- Parent folders must never be skipped by directory mtime: `file_count` only
  counts the files directly inside, so SNL `Season 00` (5,984 extras in
  subfolders) lost 6,183 files from `total_files` (66,250 instead of 72,376).
  Parent folders are tracked in `ScanWalk.parent_keys`, never get a `dir_mtime`,
  and a one-time cleanup cleared the mtimes already written for them.
- A folder that matched its fingerprint returned early and never visited its
  subfolders (a season with an Extras tree dropped those files). The walk now
  continues into `subdirs` in every case.
- Broken symlinks are counted as files again so they surface as per-file
  failures (partial scan) instead of disappearing from the scan.
- Probe scans (`probe_on_scan`) force the full walk, otherwise probes would
  only cover the files the fast path left in the list.
