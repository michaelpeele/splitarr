# PLAN — Poster card labels: season count and centred titles

> Context for the two poster-card fixes in `plan.md`.

## 1. Every card read "YYYY · 0 seasons"

- `adaptShow()` built the card's season count from the show's `seasons` array,
  but `GET /shows` (the list the Library page renders) never sends seasons —
  only `GET /shows/{id}` does. The count therefore fell back to `0` on every
  card, and the card printed it unconditionally.
- Fix: `ShowOut.season_count`, filled in `list_shows` from one grouped query
  (`SELECT series_id, COUNT(*) FROM seasons GROUP BY series_id`) so the list
  stays a single pass for 1,100+ shows; `_show_out` falls back to
  `len(show.seasons)` for the detail response.
- Frontend: `BackendShow.season_count`, `adaptShow` prefers it, and the card
  renders ` · N season(s)` (correct plural) and omits the count when it is 0
  instead of showing "0 seasons".

## 2. Title was left-aligned while the facts were centred

- `.poster-title` is a `<button>`; form controls shrink-wrap and default to
  left-aligned text, so it sat at the left of the card while `.poster-facts`
  (year · seasons) was centred underneath.
- Fix: `.poster-title { width: 100%; text-align: center; }` so the title is
  centred in the same column as the facts. Ellipsis truncation is unchanged,
  and the element is the same click target for opening the show.

## Verification

- `pytest` (212 tests) includes `test_show_list_reports_a_season_count`; the
  live list returns real counts (`12 Monkeys` 4, `1883` 1, `1923` 2,
  `Mayfair Witches` 2) with no missing field.
- `tsc --noEmit` clean; image rebuilt and deployed.
- Not visually inspected in a browser: the centring is a CSS-only change, so
  check one card (1883/1923/Ahsoka) at desktop and mobile widths.
