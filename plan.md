# Splitarr build plan (looparr)

Looparr consumes this file: only `- [ ]` / `- [x]` checklist items are tracked, the
first unchecked item runs next, and an item is checked only after Implement verifies.
Short titles link to longer context in `.project_documents/`. Sprints: Backend and
Frontend. Testing: see [PLAN-testing-verification.md](.project_documents/PLAN-testing-verification.md).

## Completed (history; looparr skips these)

- [x] Mark-as-wrong feedback — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Review Curatarr sources used for tvshow type, add those same sources to splitarr
- [x] Review task 4 (formerly task 3 for why it has an error in looparr ui)
- [x] Phase 1 MVP — split pipeline, review UI, settings, Docker (see [ROADMAP.md](.project_documents/ROADMAP.md))

## Sprint: Backend — Phase 3 learning & automation

- [x] Phase 2 — TMDB metadata, library/show/episode UI, scoped scans, favicon (see [ROADMAP.md](.project_documents/ROADMAP.md))
- [x] Show profiles and split-point history — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Per-show auto-split toggles — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Confidence tracking from approvals and overrides — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Automatic mode by season after threshold (depends: 3) — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Automatic mode by show after threshold (depends: 3) — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [x] Re-split with concat reconstruction — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [ ] Profile reset — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Backend]
- [ ] (validation: Backend) [Backend] Validation [sprint:Backend]

## Sprint: Frontend — Phase 3 review UI

- [x] Re-split control in review UI — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md#4-re-split-control-in-review-ui-draft) [sprint:Frontend]
- [ ] "Use Show Default" in review UI — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md) [sprint:Frontend]
- [x] Lineage view in episode history — see [PLAN-phase3-learning.md](.project_documents/PLAN-phase3-learning.md#2-lineage-view-in-episode-history) [sprint:Frontend]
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