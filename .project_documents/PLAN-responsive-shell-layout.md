# PLAN — Responsive shell: full-width pages and desktop bottom bar

> Context for the `Full-width pages and desktop bottom-bar removal` task in
> `plan.md`.

## Problem

- `.page` is capped at `max-width: 1400px` and centred, so on a wide desktop the
  content sits in the middle with empty gutters on both sides on every page.
- `BottomBar` is always rendered. It is useful on mobile (hidden sidebar plus a
  bottom button row), but on desktop it duplicates the sidebar, occupies the
  bottom of the viewport and forces extra bottom padding on `.app-main`.

## Goal

Use the full width of the viewport on desktop, keep the existing mobile shell
exactly as it is (drawer sidebar + bottom button row), and remove the bottom bar
from desktop layouts.

## Design

- `frontend/src/styles.css`:
  - `.page { width: 100%; max-width: none; margin: 0; }` (keep `min-width: 0`
    on the flex child).
  - `.app-main { padding: 20px 24px; }` on desktop (the 68px bottom padding
    existed only for the fixed bottom bar).
  - `.bottom-bar { display: none; }` by default.
  - Inside `@media (max-width: 720px)`: `.bottom-bar { display: flex; }` and
    restore `.app-main { padding: 54px 12px 74px; }`. All existing mobile
    bottom-bar rules stay unchanged.
  - Keep inner text blocks that are deliberately narrow (`.detail-overview`,
    `.review-overview` at 720px) as they are; they are prose, not layout.
- No React change is required if the bar is hidden by CSS; `BottomBar` can keep
  rendering its markup. If its status polling is expensive, that is unchanged
  from today.
- Check other fixed max-widths that would still leave gutters: `.search-field`
  and `.library-select` are controls and stay as they are.

## File map

- `frontend/src/styles.css` — `.page`, `.app-main`, `.bottom-bar`, the 720px
  media query.
- `frontend/src/components/organisms/Layout.tsx` — only if a conditional render
  is preferred over CSS.
- `frontend/src/components/molecules/BottomBar.tsx` — no change expected.

## Ordered steps

1. Remove the page cap and reduce desktop bottom padding.
2. Hide `.bottom-bar` above 720px and restore it inside the mobile query.
3. Scan the pages for any remaining fixed-width wrappers that still centre
   content (`.library-columns`, `.admin-grid`, `.poster-grid`).
4. `tsc --noEmit` and a visual check at 1440, 1920 and 390 widths.

## Tests

- Build/type-check: `npx tsc --noEmit`.
- Visual: every page fills the area right of the sidebar at 1440 and 1920; no
  horizontal scrollbar appears; at 390 the drawer and bottom bar behave exactly
  as before; no bottom bar at desktop widths; no page content under the mobile
  bar.

## Implemented (2026-11-30)

- `.page` is full width (`width: 100%; max-width: none; margin: 0`).
- `.app-main` uses `padding: 20px 24px` on desktop; the mobile query still
  restores `54px 12px 74px` below the bottom row.
- `.bottom-bar` is `display: none` by default and `display: flex` only inside
  `@media (max-width: 720px)`, so `Layout` markup is unchanged and the mobile
  shell (drawer plus bottom buttons) behaves exactly as before.

## Acceptance criteria

- No centred letterboxing on desktop pages; tables and cards use the available
  width.
- Desktop has no bottom row; mobile keeps the hidden sidebar and bottom row.
- Mobile layout is unchanged otherwise.

## Risks

- Full-width tables can become hard to scan; rely on existing ellipsis and
  compact columns rather than re-introducing a cap.
- Removing the bottom-bar padding on desktop must not clip page footers.
- The 720px breakpoint is shared by the sidebar drawer; change only the
  bottom-bar rules, not the drawer rules.
