"""Small TMDB client.

The API key comes only from the TMDB_KEY environment variable. No key means
no network: search/details return None and image helpers return None. Parsing
lives in a pure function so cached raw JSON can be re-parsed offline.
"""
import json
import os
import urllib.parse
import urllib.request
from typing import Any, Optional

API_BASE = "https://api.themoviedb.org/3"
IMAGE_BASE = "https://image.tmdb.org/t/p"
REQUEST_TIMEOUT = 10


def tmdb_key() -> str:
    return os.getenv("TMDB_KEY", "").strip()


def has_key() -> bool:
    return bool(tmdb_key())


def _get(path: str, params: Optional[dict[str, Any]] = None) -> Optional[dict]:
    key = tmdb_key()
    if not key:
        return None

    query = {"api_key": key}
    if params:
        query.update(params)
    url = f"{API_BASE}{path}?{urllib.parse.urlencode(query)}"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            body = response.read().decode("utf-8")
        data = json.loads(body)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def search_tv(query: str, year: Optional[int] = None) -> Optional[list[dict]]:
    """Return TMDB search results. Year narrows results server-side."""
    params = {"query": query, "include_adult": "false"}
    if year is not None:
        params["first_air_date_year"] = str(year)
    data = _get("/search/tv", params)
    if data is None:
        return None
    results = data.get("results")
    return results if isinstance(results, list) else []


def get_tv_details(
    tmdb_id: int, *, season_numbers: Optional[set[int]] = None
) -> Optional[dict]:
    """Fetch one TV show, then merge each season's episodes into the result.

    TMDB does not return full episode lists from /tv/{id}; episode data lives
    on /tv/{id}/season/{n}. Cached raw JSON keeps the merged shape so future
    parsing needs no refetch.

    `season_numbers` restricts the per-season requests to the seasons the
    library actually has on disk. A long-running show can have 50+ seasons on
    TMDB, and fetching each one could stall a scan for minutes on a slow link.
    """
    tv_id = int(tmdb_id)
    details = _get(f"/tv/{tv_id}", {"append_to_response": "seasons"})
    if details is None:
        return None

    seasons = details.get("seasons")
    if not isinstance(seasons, list):
        return details

    wanted = {int(number) for number in season_numbers} if season_numbers is not None else None
    merged_episodes = []
    for season in seasons:
        if not isinstance(season, dict):
            continue
        number = _int(season.get("season_number"))
        if number is None:
            continue
        if wanted is not None and number not in wanted:
            continue
        season_data = _get(f"/tv/{tv_id}/season/{number}")
        if not season_data:
            continue
        episodes = season_data.get("episodes")
        if not isinstance(episodes, list):
            continue
        season["episodes"] = episodes
        merged_episodes.extend(episodes)

    if merged_episodes:
        details["episodes"] = merged_episodes
    return details


def image_url(path: Optional[str], size: str = "w500") -> Optional[str]:
    """Build an image URL. No key or no path returns None (fake path mode)."""
    if not has_key() or not path:
        return None
    return f"{IMAGE_BASE}/{size}{path.lstrip('/')}"


def _int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_tv_details(raw: Any) -> dict:
    """Parse raw TMDB TV JSON into the fields Splitarr needs now.

    Pure function: never touches the network or the database. Empty or invalid
    input produces empty collections, so callers can still mark the cache row
    as parsed.
    """
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            raw = {}
    if not isinstance(raw, dict):
        raw = {}

    series = {
        "tmdb_id": _int(raw.get("id")),
        "title": raw.get("name") or raw.get("title") or None,
        "first_air_date": raw.get("first_air_date"),
        "overview": raw.get("overview"),
        "poster_path": raw.get("poster_path"),
        "backdrop_path": raw.get("backdrop_path"),
        "vote_average": raw.get("vote_average"),
    }
    if series["vote_average"] is not None:
        try:
            series["vote_average"] = float(series["vote_average"])
        except (TypeError, ValueError):
            series["vote_average"] = None

    seasons: dict[Optional[int], dict] = {}
    raw_seasons = raw.get("seasons")
    if isinstance(raw_seasons, list):
        for item in raw_seasons:
            if not isinstance(item, dict):
                continue
            number = _int(item.get("season_number"))
            if number is None:
                continue
            seasons[number] = {
                "season_number": number,
                "tmdb_id": _int(item.get("id")),
            }
            _add_nested_episodes(seasons, item.get("episodes"), number)

    episodes: dict[tuple[Optional[int], Optional[int]], dict] = {}
    for season in seasons.values():
        for episode in season.pop("_episodes", []):
            key = (episode["season_number"], episode["episode_number"])
            episodes.setdefault(key, episode)

    raw_episodes = raw.get("episodes")
    if isinstance(raw_episodes, list):
        for item in raw_episodes:
            if not isinstance(item, dict):
                continue
            episode = _parse_episode(item, _int(item.get("season_number")))
            if episode["episode_number"] is None:
                continue
            key = (episode["season_number"], episode["episode_number"])
            episodes.setdefault(key, episode)

    return {
        "series": series,
        "seasons": list(seasons.values()),
        "episodes": list(episodes.values()),
    }


def _add_nested_episodes(
    seasons: dict[Optional[int], dict], raw_episodes: Any, season_number: int
) -> None:
    if not isinstance(raw_episodes, list):
        return
    parsed = []
    for item in raw_episodes:
        if not isinstance(item, dict):
            continue
        episode = _parse_episode(item, season_number)
        if episode["episode_number"] is not None:
            parsed.append(episode)
    seasons[season_number]["_episodes"] = parsed


def _parse_episode(item: dict, season_number: Optional[int]) -> dict:
    return {
        "season_number": season_number,
        "episode_number": _int(item.get("episode_number")),
        "tmdb_id": _int(item.get("id")),
        "title": item.get("name") or None,
        "overview": item.get("overview"),
        "runtime_minutes": _int(item.get("runtime")),
        "air_date": item.get("air_date"),
    }
