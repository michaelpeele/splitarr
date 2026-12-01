# PLAN — Repository & distribution (GitHub + Docker)

> Context for the repository/distribution tasks in `plan.md`. Mirrors looparr's
> final tasks (link GitHub repo, push tag, publish multi-arch Docker image, link
> the container repo so the card buttons render). Source: `TECHNICAL.md`
> (Dockerfile, compose), `CHECKPOINT.md` (origin URL, no push yet).

## Current state

- Git: branch `main`; origin `https://github.com/michaelpeele/splitarr.git`
  (remote may be empty; no push made).
- Docker: multi-stage `Dockerfile` (Node build → Python 3.11 + ffmpeg), prod
  `docker-compose.yml` (app + Tailscale sidecar, host `:8010`).
- looparr project `splitarr` has empty `githubRepoUrl` / `dockerRepoUrl`, so no
  card buttons show yet.

## Tasks

### 1. Create/verify the GitHub repository
- Ensure `https://github.com/michaelpeele/splitarr` exists (create if missing).
- Commit docs/onboarding, push `main`, tag `v1.0`.
- Acceptance: remote has `main` and tag `v1.0`.

### 2. Publish the multi-arch Docker container (like Curatarr)
- Build and push `ghcr.io/michaelpeele/splitarr` for `linux/amd64` +
  `linux/arm64` (host is aarch64) with `docker buildx`.
- Acceptance: both arches pullable; `:latest` and `v1.0` tags present.

### 3. Link repos on the looparr card
- Set the looparr project `githubRepoUrl` and `dockerRepoUrl` (project settings /
  `PATCH /api/projects/:id`) so the GitHub + whale buttons render.
- Acceptance: both buttons appear on the card and detail view.

### 4. Verify the buttons resolve
- Open each button: GitHub URL loads; Docker button points at the package page
  (no `/-/` 404).
- Acceptance: no 404, correct package link.

## Risks

- Multi-arch build needs `docker buildx` + a registry login; arm64 emulation can
  be slow.
- Keep `.env`, `data/`, `tailscale-data/` out of the image (`.dockerignore`).