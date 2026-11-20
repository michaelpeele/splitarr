"""Pure TMDB parsing and no-key behaviour. No network is used."""
import json

import conftest  # noqa: F401  (session-wide env setup)
import pytest

from services import tmdb


RAW = {
    "id": 7788,
    "name": "Example Show",
    "first_air_date": "2020-01-05",
    "overview": "A test show.",
    "poster_path": "/poster.jpg",
    "backdrop_path": "/backdrop.jpg",
    "vote_average": 8.4,
    "seasons": [
        {
            "season_number": 1,
            "id": 1001,
            "episodes": [
                {
                    "episode_number": 2,
                    "id": 2002,
                    "name": "Second",
                    "overview": "Episode two.",
                    "runtime": 43,
                    "air_date": "2020-01-12",
                }
            ],
        },
        {"season_number": 2, "id": 1002},
    ],
    "episodes": [
        {
            "season_number": 1,
            "episode_number": 1,
            "id": 2001,
            "name": "First",
            "overview": "Episode one.",
            "runtime": 41,
            "air_date": "2020-01-05",
        }
    ],
}


def test_parse_tv_details_core_fields():
    parsed = tmdb.parse_tv_details(RAW)

    assert parsed["series"] == {
        "tmdb_id": 7788,
        "title": "Example Show",
        "first_air_date": "2020-01-05",
        "overview": "A test show.",
        "poster_path": "/poster.jpg",
        "backdrop_path": "/backdrop.jpg",
        "vote_average": 8.4,
    }
    assert {s["season_number"]: s["tmdb_id"] for s in parsed["seasons"]} == {
        1: 1001,
        2: 1002,
    }
    episodes = {
        (e["season_number"], e["episode_number"]): e for e in parsed["episodes"]
    }
    assert set(episodes) == {(1, 1), (1, 2)}
    assert episodes[(1, 1)]["title"] == "First"
    assert episodes[(1, 1)]["runtime_minutes"] == 41
    assert episodes[(1, 2)]["tmdb_id"] == 2002
    assert episodes[(1, 2)]["air_date"] == "2020-01-12"


def test_parse_tv_details_accepts_json_string_and_invalid_input():
    parsed = tmdb.parse_tv_details(json.dumps(RAW))
    assert parsed["series"]["tmdb_id"] == 7788

    empty = tmdb.parse_tv_details("not json")
    assert empty["series"]["tmdb_id"] is None
    assert empty["seasons"] == []
    assert empty["episodes"] == []

    empty_object = tmdb.parse_tv_details(None)
    assert empty_object["seasons"] == []


def test_search_tv_passes_year_to_tmdb(monkeypatch):
    monkeypatch.setenv("TMDB_KEY", "test-key")
    seen = {}

    def fake_get(path, params=None):
        seen["path"] = path
        seen["params"] = params
        return {"results": []}

    monkeypatch.setattr(tmdb, "_get", fake_get)
    tmdb.search_tv("Example Show", year=2020)
    assert seen["path"] == "/search/tv"
    assert seen["params"]["first_air_date_year"] == "2020"


def test_get_tv_details_merges_season_episodes(monkeypatch):
    monkeypatch.setenv("TMDB_KEY", "test-key")
    calls = []

    def fake_get(path, params=None):
        calls.append(path)
        if path == "/tv/99":
            return {
                "id": 99,
                "name": "Season Show",
                "seasons": [{"season_number": 1, "id": 500}],
            }
        if path == "/tv/99/season/1":
            return {
                "episodes": [
                    {"episode_number": 1, "id": 600, "name": "Pilot", "runtime": 22}
                ]
            }
        raise AssertionError(f"unexpected path: {path}")

    monkeypatch.setattr(tmdb, "_get", fake_get)
    details = tmdb.get_tv_details(99)
    parsed = tmdb.parse_tv_details(details)

    assert calls == ["/tv/99", "/tv/99/season/1"]
    assert parsed["seasons"][0]["tmdb_id"] == 500
    assert parsed["episodes"][0]["title"] == "Pilot"
    assert parsed["episodes"][0]["runtime_minutes"] == 22


def test_no_key_mode_never_calls_network(monkeypatch):
    monkeypatch.delenv("TMDB_KEY", raising=False)

    def fail(*args, **kwargs):
        raise AssertionError("no network call expected without TMDB_KEY")

    monkeypatch.setattr(tmdb.urllib.request, "urlopen", fail)

    assert tmdb.tmdb_key() == ""
    assert tmdb.has_key() is False
    assert tmdb.search_tv("Example Show") is None
    assert tmdb.get_tv_details(7788) is None
    assert tmdb.image_url("/poster.jpg") is None
