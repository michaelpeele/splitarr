# Splitarr build plan (looparr)

Looparr consumes this file: only `- [ ]` / `- [x]` checklist items are tracked, the
first unchecked item runs next, and an item is checked only after Implement verifies.
Short titles link to longer context in `.project_documents/`. Sprints: Backend and
Frontend. Testing: see [PLAN-testing-verification.md](.project_documents/PLAN-testing-verification.md).

## Completed (history; looparr skips these)

- [x] Mark-as-wrong feedback — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Review Curatarr sources used for tvshow type, add those same sources to splitarr
- [x] Review task 4 (formerly task 3 for why it has an error in looparr ui)
- [x] Keep the current page across a refresh with hash routing, and drop the duplicate hidden-only panel — see [PLAN-navigation-and-hidden-panel.md](.project_documents/PLAN-navigation-and-hidden-panel.md)
- [x] Merge Series rows that share one TMDB id so duplicate shows form one card — see [PLAN-metadata-provider-fallbacks.md](.project_documents/PLAN-metadata-provider-fallbacks.md)
- [x] Poster cards: real season counts and a centred title — see [PLAN-poster-card-labels.md](.project_documents/PLAN-poster-card-labels.md)
- [x] Phase 1 MVP — split pipeline, review UI, settings, Docker (see [ROADMAP.md](.project_documents/ROADMAP.md))

## Sprint: Backend — Phase 3 learning & automation

- [x] Phase 2 — TMDB metadata, library/show/episode UI, scoped scans, favicon (see [ROADMAP.md](.project_documents/ROADMAP.md))
- [x] Show profiles and split-point history — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Per-show auto-split toggles — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Confidence tracking from approvals and overrides — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Automatic mode by season after threshold (depends: 3) — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Automatic mode by show after threshold (depends: 3) — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Re-split with concat reconstruction — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Profile reset — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [ ] (validation: Backend) [Backend] Validation [sprint:Backend]

## Sprint: Frontend — Phase 3 review UI

- [x] Re-split control in review UI — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Frontend]
- [x] "Use Show Default" in review UI — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Frontend]
- [x] Lineage view in episode history — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Frontend]
- [ ] Confidence and auto-mode indicators in review UI — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Frontend]
- [ ] (validation: Frontend) [Frontend] Validation [sprint:Frontend]

## Sprint: Backend — Phase 4 integrations

- [ ] Radarr integration (split movies) — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Backend]
- [ ] Plex/Sonarr webhook events — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Backend]
- [ ] Notifications (Telegram/Discord) — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Backend]
- [ ] (validation: Backend) [Backend] Validation [sprint:Backend]

## Sprint: Frontend — Phase 4 polish

- [ ] Optional authentication (open-internet) — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Frontend]
- [ ] Worker node registration UI — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Frontend]
- [ ] Enhanced logging and metrics — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Frontend]
- [ ] Optional logo/title-card detection (OpenCV) — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Frontend]
- [ ] User-provided reference images per show — see [PLAN-phase4-advanced.md](.project_documents/PLAN-phase4-advanced.md) [sprint:Frontend]
- [ ] (validation: Frontend) [Frontend] Validation [sprint:Frontend]

## Decisions

- [ ] (plan) Decide Plex/Curatarr integration scope — see [PLAN-plex-curatarr.md](.project_documents/PLAN-plex-curatarr.md)

## Repository & distribution

- [ ] Create GitHub repo and push main with tag v1.0 — see [PLAN-distribution.md](.project_documents/PLAN-distribution.md)
- [ ] Publish multi-arch Docker container (amd64 + arm64) like Curatarr — see [PLAN-distribution.md](.project_documents/PLAN-distribution.md)
- [ ] Link GitHub and Docker repo URLs on the project so card buttons appear — see [PLAN-distribution.md](.project_documents/PLAN-distribution.md)
- [ ] Verify GitHub and Docker card buttons resolve (no 404, no /-/ bug) — see [PLAN-distribution.md](.project_documents/PLAN-distribution.md)

## Sprint: Backend — Review log, real logging & scan speed

- [ ] Hideable split-job log with status-aware removal — see [PLAN-review-queue-actions.md](.project_documents/PLAN-review-queue-actions.md) [sprint:Backend]
- [ ] Real log store and API for the Log page — see [PLAN-real-log-page.md](.project_documents/PLAN-real-log-page.md) [sprint:Backend]
- [ ] Season-directory fast path for the library walk — see [PLAN-faster-library-walk.md](.project_documents/PLAN-faster-library-walk.md) [sprint:Backend]
- [ ] Metadata fallback chain: TMDB matching fixes, TVmaze provider, manual re-match API — see [PLAN-metadata-provider-fallbacks.md](.project_documents/PLAN-metadata-provider-fallbacks.md) [sprint:Backend]

## Sprint: Frontend — Review log, timestamps & Log page

- [ ] Status-aware Review actions, Delete log and compact table — see [PLAN-review-queue-actions.md](.project_documents/PLAN-review-queue-actions.md) [sprint:Frontend]
- [ ] Job timestamps with a time zone display setting — see [PLAN-job-timestamps-timezone.md](.project_documents/PLAN-job-timestamps-timezone.md) [sprint:Frontend]
- [ ] Wire the Log page to real entries — see [PLAN-real-log-page.md](.project_documents/PLAN-real-log-page.md) [sprint:Frontend]
- [ ] Scan progress shows source and file separately — see [PLAN-scan-progress-source-label.md](.project_documents/PLAN-scan-progress-source-label.md) [sprint:Frontend]
- [ ] Review table: inline row actions, no ID/Actions columns, timestamps and sorting — see [PLAN-review-table-actions-sorting.md](.project_documents/PLAN-review-table-actions-sorting.md) [sprint:Frontend]
- [ ] Full-width pages and desktop bottom-bar removal — see [PLAN-responsive-shell-layout.md](.project_documents/PLAN-responsive-shell-layout.md) [sprint:Frontend]
- [ ] Show page metadata source badge, manual re-match picker and missing-poster search shortcut — see [PLAN-metadata-provider-fallbacks.md](.project_documents/PLAN-metadata-provider-fallbacks.md) [sprint:Frontend]
