# PLAN — Page persistence on refresh and the duplicate hidden panel

> Context for the two small layout/navigation fixes below.

## 1. Refresh keeps the current page (hash routing)

- Splitarr used `BrowserRouter`, so the URL was `/queue`, `/settings`, …
  A hard refresh there depended on the server serving `index.html` for the
  path; behind the Tailscale/reverse-proxy setup the user landed back on the
  Library.
- Curatarr solves the same problem with hash URLs (`https://host/#sources`).
  Splitarr now uses `HashRouter` (`frontend/src/App.tsx`), so the current page
  lives in the fragment (`/#queue`) and survives a refresh with no server
  rewrite. Routes, `NavLink`s and `navigate()` calls are unchanged, and
  in-hash query strings still work (`#/shows/977?match=1` opens the metadata
  picker).
- The backend catch-all in `main.py` stays: it still serves `index.html` for
  old non-hash links.

## 2. Hidden view showed every show twice

- `Library.tsx` rendered the normal poster grid for the Hidden filter **and**
  an extra `aside` (`.library-columns.has-hidden-panel` → `.hidden-grid`) with
  a "HIDDEN ONLY" heading. That pushed the letter rolodex left and gave the
  same show a second, slightly larger card on the right.
- The aside, the `has-hidden-panel` class and the `.hidden-grid` rules are
  removed. The Hidden view is the same grid and card size as every other
  filter, with the existing dashed border marking hidden cards.
