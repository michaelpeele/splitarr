# PLAN — Testing & Verification

> How Splitarr tests are run, and the rule that tests are created/updated as each
> task lands. Referenced from `plan.md`.

## Test commands (host has no system ffmpeg/pytest/node — all via Docker)

- `make check` — backend suite (89 tests) + frontend type-check/build. Full gate.
- `make test` — backend tests only, in the sandbox image.
- `make build` — frontend `tsc` + Vite build only.
- `make verify-sandbox` — full sandbox harness on `:8011`/`:8012`; prod `:8010`
  untouched. Covers settings, scan, probe metadata, auto-split guard matrix,
  watchdog gate, observer, and `run_split` session ownership.

## Per-task rule (applies to every implement task)

1. Implement the change.
2. Add or update the relevant tests under `backend/tests/` (pytest) and/or the
   frontend build.
3. Run the narrowest relevant suite, then `make check`.
4. Only then mark the `plan.md` item `- [x]`.

## Sprint validation

- Each sprint's `(validation: <Type>)` task runs `sprintTestCommand`
  (`make check`) inside the sprint integration worktree after all task branches
  merge.
- Pass → validation task checked, sprint complete. Fail → branches/worktree kept
  for review, no merge to main.

## Production promotion (separate, human-gated)

- Prod changes require the Pre-Promotion Safety Gate (`backup.sh` + `restore.sh`,
  inventory, dry-run) before `docker compose up -d --build`.
- Verify LAN `:8010`, tailnet HTTPS, Funnel, served bundle hash, and output
  ownership (uid 1000).

## Current baseline

- `make check` green (89 tests + build); `make verify-sandbox` OK on `:8011`/`:8012`.
- Docs-only onboarding changes do not alter the baseline; re-run `make check` to
  confirm.