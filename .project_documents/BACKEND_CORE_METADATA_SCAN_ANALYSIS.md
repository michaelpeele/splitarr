# Backend Core Metadata + Scan Analysis

Status: analysis complete. Product decisions answered. Implementation awaits explicit go-ahead.

User instruction: `Analysis only recorded in markdowns. ask before implementing`.

## Scope agreed so far

- First backend slice: `Core metadata + scan`.
- TV shows only. No movies or anime in this pass.
- Scan source: media mount with explicit libraries and include-only roots. No full unrestricted mount scan.
- Borrow from Curatarr where useful. Do not reinvent working parts.
- TMDB key: environment variable only. Copy Curatarr key pattern if useful.
- Hidden, pending hide, and candidate state persist on `series`.
- Store raw TMDB JSON once as staged cache. Parse needed fields locally. Future metadata work must not require a bulk refetch.
- UI pass is deferred; this pass is backend only.
- No backend code, schema changes, API changes, or dependency changes until explicit go-ahead.

## Decisions answered

| Area | Decision | Implementation impact |
|---|---|---|
| Library roots | Include-only roots | Each library stores the roots it may scan. No exclude list. No unrestricted mount scan. |
| Approval granularity | Show level | Approval and hide state attach to `series`, not episode rows. |
| Hide behavior | Two-phase with Sync | Hide requests stay pending until Sync. A backend Sync action is required. UI lands later. |
| TMDB fields | Core fields, keep raw JSON | Parse fields listed below. Retain raw JSON indefinitely for future metadata work. |
| Security | Trusted single-user LAN | No auth roles now. Document that APIs are unauthenticated. Keep existing LAN/Tailscale boundary. |
| Scan control | One scan, polling | One active scan at a time. Progress stays available through polling. |
| Stop semantics | Keep completed items | Stop cancels in-flight work. Completed scan results remain. |

## Splitarr current backend findings

- `backend/database.py`: SQLite via `DATA_DIR`; `get_db` yields sessions; `Base.metadata.create_all(bind=engine)` runs at import. No migrations.
- `backend/models.py`: shared `Base`; 12 tables already exist. `Series`, `Season`, `Episode`, `EpisodeFile`, `ScanTask` already define most planned metadata fields. `duration_seconds`, `last_probed_at`, and `potential_double` exist on `EpisodeFile`.
- `backend/routers/settings.py`: settings stored as JSON text; readers must unwrap `{"value": ...}`.
- `backend/services/scanner.py`: scans enabled `WatchedFolder` paths; caches files by path/size/mtime; probes and creates split jobs; updates `ScanTask`. Do not break this split scan behavior.
- `backend/services/renamer.py`: parses `SxxEyy`; no year extraction. Curatarr title/year parsing can inspire an improved parser.
- `backend/requirements.txt`: no HTTP client yet. Need one for TMDB when implementation is approved.
- New routers must register in `backend/main.py` before the SPA catch-all.
- Tests run in container via `make test`; host lacks ffmpeg/pytest. Current suite: 29 tests.
- One shared app/engine in tests; no per-test DB reset. Use unique paths and clean settings in tests.

## Curatarr findings worth borrowing

- Library roots: `SourceRoot` has `Id`, `Name`, `Path`, `MediaType`.
- Catalog rows: TV shows are stored one row per episode with `SourceRootId + RelativePath`.
- Raw TMDB cache: `TmdbRawDetails` key is `{mediaType}:{tmdbId}`. One row per title, not per episode.
- TMDB fetch: one details call with `append_to_response`; raw body stored with `FetchedAt` and `RequestedWith`.
- Retry semantics: sentinel `NULL` means retry. Failed fetch writes nothing. Curatarr only sweeps cached JSON for dates; it does not generic-reparse all metadata.
- TMDB key: `.env.example` uses `TMDB_KEY`; compose maps to app config. Empty key uses fake/no-key provider.
- Scan control: cooperative pause/resume/stop. Progress callback updates state. Partial results kept on stop.
- Stable item id: `rootId:relativePath`.
- TV scan: recursive show folders, one show lookup, episode row per video.
- Scan scope is media type. Per-library root selection does not exist in Curatarr.
- Curatarr permissions are ASP.NET Identity with roles and per-library memberships. Minimal Splitarr does not need parity, but must keep at least one auth or network boundary.
- Curatarr hide is two-phase. Effective hide depends on library reconciliation time. Splitarr can use a simpler series-level pending state plus Sync.

## Minimal borrow plan — analysis only

1. Add explicit library and include-only library-root concepts to Splitarr. A small `library` plus `library_root(library_id, root_path)` shape is enough. Do not copy Curatarr virtual libraries wholesale.
2. Keep Splitarr split scanning separate from new metadata scanning. New scan should populate metadata and episode files; do not replace existing split job creation.
3. Add a raw TMDB JSON cache table keyed by `{media_type}:{tmdb_id}`. Save raw response plus fetch metadata. Parse only fields Splitarr needs now.
4. Use a pure parser from cached JSON. Backfill rows with `parsed_at IS NULL`. Mark parse attempts even when JSON is empty or invalid.
5. Add optional `TMDB_KEY` env config. Empty key must use a no-key/fake provider and avoid live calls.
6. Use cooperative scan control: one active scan at a time, progress state, stop support. Poll progress from the existing `ScanTask` pattern.
7. Keep approval and hidden/candidate state on `series`. Two-phase hide needs a pending state and a Sync action. Do not copy Curatarr per-library approval/hide join tables.
8. Use `root:relative_path` as the stable file identity.
9. Add tests for parser, raw-cache upsert, no-key mode, library-root filtering, scan progress, and stop semantics.

## TMDB fields to parse now

- Series: title, first air date, overview, poster path, backdrop path, vote average, TMDB ID.
- Seasons: season number, TMDB ID.
- Episodes: episode number, TMDB ID, title, overview, runtime minutes, air date.
- Keep raw JSON indefinitely. Future metadata work parses existing raw rows instead of refetching bulk content.

## Explicitly out of scope for this slice

- ASP.NET Identity, global roles, per-library memberships.
- Path mapping, Plex integration, symlink engine.
- Library rules, schedules, activity audit.
- One-phase direct hide.
- Full Curatarr grid filters/facets.
- Generic cached-JSON reparse beyond fields Splitarr needs now.
- UI changes. UI pass comes later.

## What needs approval before code

Implement the minimal borrow plan above, using the answered decisions.

No implementation starts until the user gives explicit go-ahead.
