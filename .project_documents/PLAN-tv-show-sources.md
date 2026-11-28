# TV show sources from Curatarr

Curatarr `SourceRoots` with `MediaType == 'Show'`:

- `/media/tvshows`
- `/media/tvshows-volume1`
- `/media/tvshows1`
- `/media/tvshows2`

Splitarr ships this list as `seed/tv-shows.json`. Set
`SPLITARR_SEED_FILE=/app/seed/tv-shows.json` to seed a fresh or existing database
on startup. Seeding is idempotent: one library named `TV Shows`, four roots, no
duplicates on restart.

Host paths behind the roots are under `/Volumes/data`. Set
`HOST_MEDIA_DIR=/Volumes/data` in the local `.env` so Docker mounts those folders
at `/media:ro`.

## UAT

1. Recreate the Splitarr stack with `HOST_MEDIA_DIR=/Volumes/data` and a
   `TMDB_KEY` set.
2. Open Settings and select the `TV Shows` library.
3. Run a library scan.
4. Confirm shows, seasons, and episodes appear from the four roots.
