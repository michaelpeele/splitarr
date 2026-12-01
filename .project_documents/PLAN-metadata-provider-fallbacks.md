# PLAN — Metadata matching fixes and provider fallbacks

> Context for the `Metadata fallback chain: TMDB title fixes and TVmaze` task in
> `plan.md`.

## Goal

Every show in the library should end up with a poster and an overview, even when
TMDB cannot resolve it: a title that looks like a year (`1923`), a YouTube/web
series (`Backrooms`), or an anime whose TMDB name differs (`Fushigi Yuugi`).
Splitting never depends on this metadata; it only feeds the UI and the renamer.

## What is failing today (measured 2026-11-30)

Library: 1,122 series, 76 without `tmdb_id`, 77 without `poster_path`/`overview`.
Three separate causes:

1. **A title that is a year gets a bogus year filter.** `_title_and_year()` runs
   the year regex over the parsed title, so `1923 - S01E01 - ...` yields
   `("1923", 1923)`. `tmdb.search_tv("1923", year=1923)` sets
   `first_air_date_year=1923` and returns **0 results**. The same search without
   the year returns `1923` (id 157744, 2022-12-18). Four more unresolved titles
   resolve exactly once the year filter is dropped.
2. **Exact-title-only matching is too strict.** `_pick_result()` accepts only a
   normalized equality. TMDB lists "Fushigi Yugi: The Mysterious Play" but not
   "Fushigi Yuugi", so nothing is picked. Eight of the 76 resolve as a unique
   containment match ("Children of Dune" → "Frank Herbert's Children of Dune",
   "Super Pumped" → "Super Pumped: The Battle for Uber").
3. **Normalization loses punctuation that matters.** `normalize_title()` turns
   every non-alphanumeric into a space, so `Grey's Anatomy` → `grey s anatomy`
   and never equals TMDB's `Greys Anatomy`; `Law & Order` → `law order` vs
   `Law and Order`; `Shōgun` vs `Shogun`; `Euphoria (US)` vs `Euphoria`. Most of
   the 76 misses are this class: `Greys Anatomy`, `Schitts Creek`,
   `RuPauls Drag Race`, `Its Always Sunny In Philadelphia`,
   `Daniel Tigers Neighborhood`, `Youre the Worst`, `Law And Order SVU`.

Genuinely absent from TMDB TV search: `Backrooms` (0 results) and a handful of
personal-collection names (`D0ct0r Wh0`, `gua-lioness`, `movieddl me ...`).

## Provider options checked (live, from the app container)

| Provider | Key | Cost | Backrooms | Fushigi Yuugi | Notes |
| --- | --- | --- | --- | --- | --- |
| TMDB | `TMDB_KEY` | free | no hit | wrong/shorter title | already integrated; best posters |
| TVmaze | none | free | **The Backrooms** (2022, 5 seasons, poster, summary) | **Fushigi Yuugi** (1995, 3 seasons, poster, summary) | no key at all; includes web series; `externals.imdb`/`thetvdb` ids |
| AniList (GraphQL) | none | free | – | anime-first, romaji+english titles | blocked from this host (HTTP 403) — verify egress before relying on it |
| Jikan (MyAnimeList) | none | free | – | anime-first | unreachable from this host (`Network is unreachable`) |
| TheTVDB | API key | free tier | likely | likely | strongest long-tail TV/anime catalogue; key + pin needed |
| OMDb (IMDb data) | API key | free tier | **The Backrooms** (tt20863294) | **Fushigi Yûgi** (tt0111973) | IMDb ids via `https://v2.sg.media-imdb.com/suggestion` also work without a key, but that endpoint is unofficial |

TVmaze answers all three problem cases with one keyless API, so it is the
recommended fallback. AniList/Jikan add anime-specific episode data we do not
need (splitting uses filenames), so they stay optional.

## Design

### 1. Better TMDB matching (no new provider)

- `_title_and_year()`: if stripping the year leaves an empty title, keep the
  title and return `year=None` (`1923`, `1883`).
- `_lookup_tmdb()`: when the year-filtered search returns no pick, retry once
  without the year. This covers titles released in a different year than the
  filename claims without guessing.
- `normalize_title()`: fold diacritics (`NFKD`), drop apostrophes instead of
  spacing them, map `&` to `and`, and compare with a trailing
  `(US)`/`(UK)`/`(AU)` marker removed. Keep the existing exact-first rule.
- `_pick_result()`: after exact equality fails, accept a **unique** result whose
  normalized title contains the wanted title as whole words (or vice versa).
  Ambiguous containment still returns `None`; never guess.

These changes are pure functions and are covered by tests; they should resolve
most of the 76 without a second network call.

### 2. TVmaze fallback

- `services/tvmaze.py`: `search_shows(query)` and `show_details(id)` using
  `https://api.tvmaze.com`, no key, 15s timeout, same `_get` caching style as
  `services/tmdb.py`.
- Only called when TMDB produced no `tmdb_id`. Pick a TVmaze show only on an
  exact (or unique containment) normalized title match; otherwise leave the
  series unlinked, as today.
- `Series`: add `tvmaze_id` (Integer, nullable) and `metadata_source`
  (`"tmdb"` / `"tvmaze"`, nullable). `poster_path` keeps TMDB's relative path
  for TMDB rows; add `poster_url` for absolute URLs so TVmaze posters render
  without a TMDB image base. `overview` already exists.
- Scans store the provider result once per show, same place TMDB details are
  applied today. Episode/season numbering is untouched: filenames remain the
  authority.
- A show linked by TVmaze must count as metadata-complete for
  `_series_metadata_complete()` and the folder fast path, otherwise it is
  re-looked-up on every scan.
- **Negative cache.** A show with no match is currently retried forever:
  `_is_unchanged_mapped()` returns False while metadata is incomplete, so every
  rescan re-reads all of its episodes. That is 3,379 files on every 72k-file
  scan today (see the measurement in `PLAN-faster-library-walk.md`). Record the
  last failed lookup (`scan_lookups` table or a `metadata_checked_at` column on
  `Series`) and retry at most once a day, or when a scan is started with
  `full=true`.

### 3. Manual re-match (makes it "easy to load")

- Backend: `POST /api/v1/shows/{id}/metadata/search` (query string) returning
  candidate rows (`provider`, `id`, `title`, `year`, `poster`, `overview`), and
  `PUT /api/v1/shows/{id}/metadata` to attach one (`provider` + id) or clear it.
- Frontend: on the show page, a "Match metadata" action that searches TMDB then
  TVmaze, shows the candidates, and saves the pick. The library card keeps
  showing the existing poster; a small source badge (`TMDB` / `TVmaze`) marks
  where it came from.
- Frontend: a magnifying-glass button sits on every poster card that has no
  poster. It opens the same picker (`/shows/{id}?match=1`), so a show the fuzzy
  match missed is one click from a manual fix instead of a hunt through menus.

## Implemented (2026-11-30)

- `services/titles.py` (normalization, containment, year parsing) and
  `services/tvmaze.py` (keyless search/details/pick).
- `_title_and_year` keeps a title that is only a year; `_lookup_tmdb` retries
  once without the year; `_pick_result` accepts a unique containment match.
- `Series.tvmaze_id`, `metadata_source`, `poster_url`, `metadata_checked_at`
  (schema backfill included); the scan falls back to TVmaze and records a
  failed lookup so it is retried after a day or on `full=true`.
- `GET /shows/{id}/metadata/search` and `PUT /shows/{id}/metadata`;
  show page picker plus the missing-poster search icon on library cards.
- A leading article is ignored when it is the only difference ("Backrooms" →
  "The Backrooms"); two article variants stay ambiguous.
- TMDB details now apply to **every** Series row sharing a TMDB id. One show
  indexed under two titles ("Mayfair Witches" / "Anne Rice's Mayfair Witches")
  used to leave the second row posterless and "complete" forever, because the
  cached raw JSON alone counted as metadata.
- `merge_duplicate_series()` runs at the start of every scan: rows sharing a
  TMDB id fold into the oldest row (seasons/episodes/files/profile move across),
  so the duplicate card disappears instead of hiding half the seasons. Live
  check: `Mayfair Witches` is now one row with season 1 and season 2, and no
  episode file lost its episode.

### Measured (2026-11-30, library 1)

- Posterless/overview-less shows: 75 → 20 after one whole-library scan.
- Verified live: `1923` (TMDB 157744), `Backrooms` (TVmaze 64646),
  `Fushigi Yuugi` (TVmaze 19498), both `Mayfair Witches` rows (TMDB 207863).
- The remaining 20 are junk/personal filenames (`D0ct0r Wh0`, `gua-lioness`,
  `movieddl me ...`) or near-titles (`Law And Order SVU`, `The Magicians US`);
  the manual picker is the escape hatch for those.

## Risks

- Fuzzy matching can attach the wrong show. Mitigation: exact first, unique
  containment only, ambiguity returns nothing, manual pick is the escape hatch.
- Poster hotlinking from TVmaze (`static.tvmaze.com`) is allowed for display but
  not a long-term CDN guarantee; cache the URL, not the bytes, and fall back to
  the existing placeholder if it 404s.
- The old "no metadata" state must stay valid: unresolved shows keep working and
  are retried by later scans (no fingerprint lock on missing metadata).
