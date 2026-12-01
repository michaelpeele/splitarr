# PLAN — Plex/Curatarr integration decision

> Context for the `(plan) Decide Plex/Curatarr integration scope` task in
> `plan.md`. Source: `BACKEND_FOLLOWONS_ANALYSIS.md` Follow-on 4.
> Status: record-only; no code until a separate design pass and Safety Gate.

## Why this is separate

- Plex OAuth backend is out of scope today.
- Curatarr backend wiring is out of scope today.
- Curatarr has no dedicated show/season/episode entities; its model differs.
- Path mapping, permissions, and metadata ownership need explicit decisions.
- This topic can change prod integrations and needs its own Safety Gate.

## Decisions needed

1. **Plex OAuth**: local token, SSO, or manual token entry?
2. **Curatarr exchange**: read-only metadata, library-state sync, or bidirectional?
3. **Ownership**: which system owns show identity and hidden/candidate state?
4. **Path mapping**: does Splitarr need Plex-visible path mappings?

## Acceptance for this task

- Produce a mapped decision doc (`PLAN-<slug>.md`) with a recommendation per
  question and an explicit out-of-scope list.
- Do not implement Plex/Curatarr code in this task.
- Keep TV only; no Phase 3 learning coupling.

## Risks

- Bidirectional sync risks conflicting state; prefer read-only first.
- Any prod integration change requires a new Pre-Promotion Safety Gate.