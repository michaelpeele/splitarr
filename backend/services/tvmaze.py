"""Keyless TVmaze client, used when TMDB cannot resolve a show.

TVmaze covers web/YouTube series and anime that TMDB lists under a different
name, and needs no API key. Matching rules mirror the TMDB picker: exact
normalized title first, then a unique containment match, otherwise nothing.
Metadata here only feeds the UI; splitting never depends on it.
"""
import html
import json
import re
import urllib.parse
import urllib.request
from typing import Any, Optional

from services.titles import (
    normalize_title,
    title_contains,
    without_leading_article,
    year_from_date,
)

API_BASE = "https://api.tvmaze.com"
REQUEST_TIMEOUT = 15

_TAG_RE = re.compile(r"<[^>]+>")
_CACHE: dict[str, Any] = {}


def _get(path: str, params: Optional[dict[str, Any]] = None) -> Any:
    query = urllib.parse.urlencode(params or {})
    url = f"{API_BASE}{path}{'?' + query if query else ''}"
    if url in _CACHE:
        return _CACHE[url]
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            body = response.read().decode("utf-8")
        data = json.loads(body)
    except Exception:
        return None
    _CACHE[url] = data
    return data


def search_shows(query: str) -> Optional[list[dict]]:
    """Search TVmaze, returning the raw `show` objects from its results."""
    if not (query or "").strip():
        return []
    data = _get("/search/shows", {"q": query})
    if not isinstance(data, list):
        return None
    shows = []
    for item in data:
        show = item.get("show") if isinstance(item, dict) else None
        if isinstance(show, dict):
            shows.append(show)
    return shows


def get_show(show_id: int) -> Optional[dict]:
    data = _get(f"/shows/{int(show_id)}")
    return data if isinstance(data, dict) else None


def _clean_summary(summary: Optional[str]) -> Optional[str]:
    if not summary:
        return None
    text = html.unescape(_TAG_RE.sub(" ", summary))
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def parse_show(raw: Any) -> Optional[dict]:
    """Parse one TVmaze show into the fields Splitarr stores."""
    if not isinstance(raw, dict):
        return None
    try:
        show_id = int(raw.get("id"))
    except (TypeError, ValueError):
        return None
    image = raw.get("image") if isinstance(raw.get("image"), dict) else {}
    rating = raw.get("rating") if isinstance(raw.get("rating"), dict) else {}
    try:
        vote_average = float(rating.get("average")) if rating.get("average") is not None else None
    except (TypeError, ValueError):
        vote_average = None
    premiered = raw.get("premiered") if isinstance(raw.get("premiered"), str) else None
    return {
        "tvmaze_id": show_id,
        "title": raw.get("name"),
        "first_air_date": premiered,
        "year": year_from_date(premiered),
        "overview": _clean_summary(raw.get("summary")),
        "poster_url": image.get("original") or image.get("medium"),
        "vote_average": vote_average,
    }


def pick_show(
    results: Optional[list[dict]], title: str, year: Optional[int] = None
) -> Optional[dict]:
    """Pick one TVmaze show; ambiguous or unrelated results pick nothing."""
    wanted = normalize_title(title)
    if not wanted:
        return None
    candidates = []
    for raw in results or []:
        parsed = parse_show(raw)
        if parsed is None:
            continue
        candidates.append((parsed, normalize_title(parsed.get("title") or "")))

    exact = [item for item in candidates if item[1] == wanted]
    if len(exact) == 1:
        return exact[0][0]
    if len(exact) > 1:
        if year is not None:
            dated = [item for item in exact if item[0]["year"] == year]
            if len(dated) == 1:
                return dated[0][0]
        return None

    # "The Backrooms" is the same title as "Backrooms"; still require one hit,
    # otherwise "Into the Backrooms" would make the search ambiguous.
    bare_wanted = without_leading_article(wanted)
    articleless = [
        item
        for item in candidates
        if item[1] != wanted and without_leading_article(item[1]) == bare_wanted
    ]
    if len(articleless) == 1:
        return articleless[0][0]

    contained = [item for item in candidates if title_contains(item[1], wanted)]
    if len(contained) == 1:
        return contained[0][0]
    if year is not None and contained:
        dated = [item for item in contained if item[0]["year"] == year]
        if len(dated) == 1:
            return dated[0][0]
    return None


def lookup_show(title: str, year: Optional[int] = None) -> Optional[dict]:
    """Search and parse the best match, or None when nothing is certain."""
    return pick_show(search_shows(title) or [], title, year)


def poster_for(show: dict) -> Optional[str]:
    return show.get("poster_url") if isinstance(show, dict) else None
