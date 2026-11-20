# Splitarr Phase 2 mockups

Static mockups for the UI-first pass. These are review boards, not React screens.

## Boards

- `library.svg` — TV poster grid, Candidates/All/Hidden dropdown, candidate states, per-show hide, hidden-only unhide.
- `show-detail.svg` — backdrop, show info, season tabs, episode list placeholders.
- `episode-review.svg` — episode list plus frame review with seven frames, selected frame, `<<` / `>>`, `<-` back.
- `settings.svg` — Settings shell with Plex OAuth, Updates, Activity, Log.
- `updates.svg` — Updates shell with current version, check action, release notes.
- `activity.svg` — Activity shell with live badge, scan progress, event rows.
- `log.svg` — Log shell with toolbar, level warning, log table, exception row.

## Visual rules

Keep Splitarr dark palette:

- page `#0d0d0d`
- panel `#1a1a1a`
- surface `#222`
- border `#333`
- text `#e0e0e0`
- muted `#999`
- primary `#2e7d32`
- warning `#ff9800`
- danger `#c62828`

Use Curatarr initial format as layout guide only:

- fixed left nav
- compact spacing and smaller type
- sticky action/filter strip
- 2:3 poster grid
- one card per show
- icon actions
- fixed bottom action bar
- book icon for Library nav and TV Library action, matching Curatarr

Do not use Curatarr gold/sage/walnut colors.

## Temporary preview viewer (future use)

Used on 2026-11-20 for mobile review. From the repo root, run:

```bash
python3 -m http.server 8013 --bind 0.0.0.0 --directory .project_documents/mockups
```

Then open:

- LAN: `http://192.168.1.200:8013/`
- Tailnet: `http://splitarr.tail0307d.ts.net:8013/`
- SVG boards: `/library.svg`, `/show-detail.svg`, `/episode-review.svg`, `/settings.svg`, `/updates.svg`, `/activity.svg`, `/log.svg`
- PNG previews: `/screenshots/`

Add a cache-bust query such as `?v=rev4` after regenerating previews. Stop with
`Ctrl+C` in the shell, or kill the recorded PID. Check with `curl -I
http://127.0.0.1:8013/`. This serves only `.project_documents/mockups/`. It does
not touch app ports `:8010`, `:8011`, or `:8012`. The viewer was taken down after
approval.

## Library filters and actions

- Default view is `Candidates`.
- Filter control is a Curatarr-style dropdown: `Candidates`, `All`, `Hidden`.
- `Candidates` shows candidate shows and excludes hidden shows.
- `All` shows every library show except hidden shows; candidates may also appear here.
- `Hidden` shows only hidden shows.
- Hidden shows never appear in `Candidates` or `All`.
- Candidate and hidden states are mutually exclusive.
- Eye action is hide-only and clears candidate state. Hidden view uses eye-off with a slash.
- Candidate icon is two overlapping frames: gray off, yellow pending metadata build, green ready.

## Responsive intent

- mobile: drawer nav, fixed bottom bar, three poster columns
- tablet: narrow sidebar or drawer, four to six poster columns
- desktop: fixed sidebar, wider poster grid

## Scope

TV shows only. No movies. Anime remains a later candidate review.

All titles, posters, frames, versions, logs, and status values are placeholders.
No backend, TMDB, Plex OAuth, Curatarr wiring, update client, activity feed, log API,
Phase 3 learning, auto-split, confidence, mark-wrong, re-split, or lineage.

Scope text on these boards is review annotation only. It does not ship in the final UI.
The Settings shell stays in the deliverable as UI only; backend actions stay out of scope.
