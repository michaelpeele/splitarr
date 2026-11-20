# Splitarr — Project Documents

This folder is the **canonical source of truth** for high-level planning and
technical design for Splitarr. It exists so the project can be resumed from any
machine, chat, or LLM without requiring prior conversation history.

Every document here follows the same rules:

- Written in Markdown.
- **Living documents** — updated whenever the corresponding design changes or
  a phase makes progress.
- Versioned at the top of each file with the date of the last substantive change.

## Contents

| File | Purpose |
|------|---------|
| `BACKEND_CORE_METADATA_SCAN_ANALYSIS.md` | Decisions and design for core backend metadata + scan |
| `BACKEND_FOLLOWONS_ANALYSIS.md` | Analysis, decisions, and plan for backend follow-ons |
| `CHECKPOINT.md` | Latest session state + next steps (updated each session) |
| `DESIGN.md` | High-level architecture, components, key decisions |
| `TECHNICAL.md` | Implementation details — code layout, endpoints, data model, deploy |
| `PENDING_TESTS.md` | Test coverage, how to run, what's still manual |
| `PROGRESS.md` | Point-in-time snapshot of what is implemented vs. remaining |
| `ROADMAP.md` | Phases + short/medium/long-term goals, known limitations |
| `README.md` | Index of this folder + conventions |

Legacy (still authoritative where they overlap):

| File | Purpose |
|------|---------|
| `TECHNICAL_SPECIFICATION.md` | The full product + technical specification (v1). |
| `PROJECT_PLAN.md` | High-level phases (MVP → polish), with status tracking. |
| `DATABASE_ENTITIES.md` | All database entities/columns and relationships. |
| `USER_FLOWS.md` | End-to-end user flows for the main features. |

## Conventions

- Host commands referenced in conversations are shown relative to
  `~/ai-projects/Splitarr` (which maps to this repository).
- The working tree in this repo mirrors that path one-to-one.
- Status terms used in this project (in order of a job's lifecycle):

```
pending → analyzing → awaiting_review → processing → completed
                                             ↘ failed
        pending/analyzing/awaiting_review/processing → cancelled
```

## Updating

When a planning conversation results in a design decision, update the relevant
document **in the same session**. If in doubt, record the decision even if it
is small — future sessions will benefit.

## Required file set (project-docs convention)

Per the shared convention, every project's `.project_documents/` folder should
carry the standard set and a README index:

| File | Purpose |
|------|---------|
| `DESIGN.md` | High-level architecture, components, decisions & rationale |
| `TECHNICAL.md` | Implementation details — code layout, endpoints, data model |
| `PROGRESS.md` | Done / in-progress / blocked, session log |
| `PENDING_TESTS.md` | Required tests, smoke tests, how to run them |
| `ROADMAP.md` | Immediate / short / medium / long-term goals, known limitations |
| `CHECKPOINT.md` | Latest session state + next steps (updated each session) |
| `README.md` | Index of this folder + template notice |

Splitarr now carries the full standard set. The legacy files
(`PROJECT_PLAN.md`, `TECHNICAL_SPECIFICATION.md`, `DATABASE_ENTITIES.md`,
`USER_FLOWS.md`) remain as the deep-dive reference; `DESIGN.md` and
`TECHNICAL.md` are the living, kept-current summaries.
