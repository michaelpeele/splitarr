"""Library metadata slice: CRUD, roots, scan, cache, hide/Sync, approval."""
import re
import threading
import time
import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import conftest

APP = conftest.APP


@pytest.fixture(autouse=True)
def no_tmdb_key(monkeypatch):
    monkeypatch.delenv("TMDB_KEY", raising=False)


@pytest.fixture()
def client():
    with TestClient(APP) as c:
        yield c


def _unique(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _create_library(client):
    resp = client.post("/api/v1/libraries", json={"name": _unique("Library")})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _add_root(client, library_id, path):
    resp = client.post(
        f"/api/v1/libraries/{library_id}/roots", json={"path": str(path)}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _wait_scan(client, scan_id, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/api/v1/library-scans/{scan_id}").json()
        if body["status"] not in ("pending", "running"):
            return body
        time.sleep(0.05)
    raise TimeoutError(f"Library scan {scan_id} did not finish")


def _delete_task(scan_id):
    from database import SessionLocal
    from models import ScanTask

    db = SessionLocal()
    try:
        task = db.get(ScanTask, scan_id)
        if task:
            db.delete(task)
            db.commit()
    finally:
        db.close()


def test_library_crud_and_root_filtering(client, tmp_path):
    library = _create_library(client)
    library_id = library["id"]

    duplicate = client.post(
        "/api/v1/libraries", json={"name": library["name"]}
    )
    assert duplicate.status_code == 409

    root_path = tmp_path / "media"
    root_path.mkdir()
    root = _add_root(client, library_id, root_path)
    assert root["library_id"] == library_id

    roots = client.get(f"/api/v1/libraries/{library_id}/roots").json()
    assert [r["id"] for r in roots] == [root["id"]]

    duplicate_root = client.post(
        f"/api/v1/libraries/{library_id}/roots", json={"path": str(root_path)}
    )
    assert duplicate_root.status_code == 409

    renamed = client.put(
        f"/api/v1/libraries/{library_id}", json={"name": _unique("Renamed")}
    )
    assert renamed.status_code == 200
    assert renamed.json()["id"] == library_id

    assert client.delete(
        f"/api/v1/libraries/{library_id}/roots/{root['id']}"
    ).status_code == 200
    assert client.delete(f"/api/v1/libraries/{library_id}").status_code == 200
    assert client.get(f"/api/v1/libraries/{library_id}").status_code == 404


def test_scan_creates_metadata_only_from_included_existing_roots(client, tmp_path):
    show_name = _unique("ScanMeta")
    root_a = tmp_path / "included"
    root_a.mkdir()
    (root_a / f"{show_name}.S01E01.mkv").write_bytes(b"x" * 128)
    root_b = tmp_path / "other"
    root_b.mkdir()
    (root_b / f"{_unique('OtherMeta')}.S01E02.mkv").write_bytes(b"x" * 128)

    lib_a = _create_library(client)
    _add_root(client, lib_a["id"], root_a)
    _add_root(client, lib_a["id"], tmp_path / "does-not-exist")
    lib_b = _create_library(client)
    _add_root(client, lib_b["id"], root_b)

    started = client.post(f"/api/v1/libraries/{lib_a['id']}/scan")
    assert started.status_code == 200, started.text
    task = started.json()
    assert task["scope"] == "library"
    assert task["scope_id"] == lib_a["id"]

    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "completed", progress
    assert progress["total_files"] == 1
    assert progress["processed_files"] == 1

    shows = client.get(f"/api/v1/shows?library_id={lib_a['id']}").json()
    assert [s["title"] for s in shows] == [show_name]

    other_shows = client.get(f"/api/v1/shows?library_id={lib_b['id']}").json()
    assert other_shows == []

    show = shows[0]
    assert show["approved"] is False
    assert show["hidden"] is False
    assert show["pending_hide"] is False
    assert show["candidate_state"] == "off"

    detail = client.get(f"/api/v1/shows/{show['id']}").json()
    assert len(detail["seasons"]) == 1
    assert detail["seasons"][0]["season_number"] == 1
    episodes = detail["seasons"][0]["episodes"]
    assert [e["episode_number"] for e in episodes] == [1]
    assert len(episodes[0]["files"]) == 1
    file_row = episodes[0]["files"][0]
    assert file_row["file_path"].endswith(f"{show_name}.S01E01.mkv")
    assert re.match(r"^\d+:", file_row["source_key"])


def test_rescan_skips_unchanged_files_and_reads_changed_ones(
    client, tmp_path, monkeypatch
):
    """A restarted scan should not re-read the files it already finished."""
    show_name = _unique("ResumeMeta")
    media_root = tmp_path / "resume-media"
    media_root.mkdir()
    first = media_root / f"{show_name}.S01E01.mkv"
    second = media_root / f"{show_name}.S01E02.mkv"
    first.write_bytes(b"x" * 64)
    second.write_bytes(b"x" * 64)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    from services import library_scan

    read_paths = []
    real_process = library_scan._process_file

    def counting_process(db, file_path, stable_key, lookup_cache):
        read_paths.append(file_path)
        return real_process(db, file_path, stable_key, lookup_cache)

    monkeypatch.setattr(library_scan, "_process_file", counting_process)

    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "completed", progress
    assert progress["total_files"] == 2
    assert progress["unchanged_files"] == 2
    assert read_paths == [], "unchanged files were read again"

    # Only the file that changed is re-read; its neighbour stays skipped.
    second.write_bytes(b"y" * 128)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"
    assert read_paths == [str(second)], read_paths


def test_rescan_reads_a_brand_new_season_folder(client, tmp_path, monkeypatch):
    """A new season folder has no fingerprint yet, so it is crawled normally."""
    show_name = _unique("NewSeason")
    media_root = tmp_path / "new-season-media"
    season_one = media_root / "Season 1"
    season_two = media_root / "Season 2"
    season_one.mkdir(parents=True)
    (season_one / f"{show_name} - S01E01.mkv").write_bytes(b"x" * 64)
    (season_one / f"{show_name} - S01E02.mkv").write_bytes(b"x" * 64)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    season_two.mkdir()
    new_episode = season_two / f"{show_name} - S02E01.mkv"
    new_episode.write_bytes(b"y" * 64)

    from services import library_scan

    read_paths = []
    real_process = library_scan._process_file

    def counting_process(db_, file_path, stable_key, lookup_cache):
        read_paths.append(file_path)
        return real_process(db_, file_path, stable_key, lookup_cache)

    monkeypatch.setattr(library_scan, "_process_file", counting_process)

    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "completed", progress
    assert read_paths == [str(new_episode)], read_paths
    assert progress["unchanged_files"] == 2


def test_rescan_skips_a_season_folder_without_listing_it(client, tmp_path, monkeypatch):
    """An untouched season folder is skipped from its directory mtime alone."""
    show_name = _unique("FolderSkip")
    media_root = tmp_path / "folder-skip"
    season = media_root / "Season 1"
    season.mkdir(parents=True)
    (season / f"{show_name} - S01E01.mkv").write_bytes(b"x" * 32)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    import os as os_module

    from services import library_scan

    listed = []
    real_scandir = os_module.scandir

    def counting_scandir(path="."):
        listed.append(os_module.fspath(path))
        return real_scandir(path)

    monkeypatch.setattr(library_scan.os, "scandir", counting_scandir)

    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "completed", progress
    assert progress["unchanged_files"] == 1
    assert str(season) not in listed, "untouched season folder was listed again"


def test_folder_with_episodes_and_subfolders_is_never_skipped(client, tmp_path):
    """A season with an Extras subfolder keeps counting the nested files."""
    show_name = _unique("NestedFolder")
    media_root = tmp_path / "nested-folder"
    season = media_root / "Season 1"
    extras = season / "Extras"
    extras.mkdir(parents=True)
    (season / f"{show_name} - S01E01.mkv").write_bytes(b"x" * 32)
    (extras / f"{show_name} - Behind the Scenes.mkv").write_bytes(b"x" * 32)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    for _ in range(2):
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        progress = _wait_scan(client, task["id"])
        assert progress["status"] == "completed", progress
        assert progress["total_files"] == 2, progress


def test_in_place_change_is_skipped_until_a_full_scan(client, tmp_path, monkeypatch):
    """Directory mtime is the fast path; a full scan is the recovery."""
    show_name = _unique("InPlace")
    media_root = tmp_path / "in-place"
    season = media_root / "Season 1"
    season.mkdir(parents=True)
    episode = season / f"{show_name} - S01E01.mkv"
    episode.write_bytes(b"x" * 32)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    from services import library_scan

    read_paths = []
    real_process = library_scan._process_file

    def counting_process(db_, file_path, stable_key, lookup_cache):
        read_paths.append(file_path)
        return real_process(db_, file_path, stable_key, lookup_cache)

    monkeypatch.setattr(library_scan, "_process_file", counting_process)

    # Rewriting the file changes its bytes but not the directory entry.
    episode.write_bytes(b"y" * 64)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "completed", progress
    assert progress["unchanged_files"] == 1
    assert read_paths == []

    task = client.post(
        f"/api/v1/libraries/{library['id']}/scan", params={"full": "true"}
    ).json()
    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "completed", progress
    assert read_paths == [str(episode)], "full scan did not re-read the file"


def test_rescan_retries_show_whose_tmdb_details_never_stored(client, tmp_path, monkeypatch):
    """A show with a TMDB id but no cached details must not stay skipped.

    A failed lookup (transient network error) used to leave the show posterless
    forever: the files were mapped, so every later scan skipped them.
    """
    show_name = _unique("PosterRetry")
    media_root = tmp_path / "poster-retry"
    media_root.mkdir()
    episode = media_root / f"{show_name}.S01E01.mkv"
    episode.write_bytes(b"x" * 64)

    from services import library_scan

    monkeypatch.setattr(library_scan.tmdb, "has_key", lambda: True)
    monkeypatch.setattr(library_scan.tmdb, "search_tv", lambda *args, **kwargs: [])
    monkeypatch.setattr(library_scan.tmdb, "get_tv_details", lambda *args, **kwargs: None)
    # The keyless fallback would otherwise reach for the real TVmaze API.
    monkeypatch.setattr(library_scan, "_lookup_tvmaze", lambda *args, **kwargs: None)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    from database import SessionLocal
    from models import Series

    db = SessionLocal()
    try:
        show = db.query(Series).filter(Series.title == show_name).one()
        show.tmdb_id = 424242
        # A failed lookup is retried after the retry window; expire the stamp
        # so this rescan behaves like the one a day later.
        show.metadata_checked_at = datetime.utcnow() - timedelta(days=2)
        db.commit()
        assert show.poster_path is None
    finally:
        db.close()

    read_paths = []
    real_process = library_scan._process_file

    def counting_process(db_, file_path, stable_key, lookup_cache):
        read_paths.append(file_path)
        return real_process(db_, file_path, stable_key, lookup_cache)

    monkeypatch.setattr(library_scan, "_process_file", counting_process)

    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "completed", progress
    assert read_paths == [str(episode)], "show without stored details was skipped"


def test_rescan_does_not_index_a_split_output_as_a_source(client, tmp_path):
    """A part written by a split job is tracked as MediaFile, not EpisodeFile."""
    show_name = _unique("SplitOutputScan")
    media_root = tmp_path / "split-output-media"
    media_root.mkdir()
    source = media_root / f"{show_name}.S01E01E02.mkv"
    source.write_bytes(b"x" * 64)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    parts = [media_root / f"{show_name}.S01E01.mkv", media_root / f"{show_name}.S01E02.mkv"]
    from database import SessionLocal
    from models import EpisodeFile, MediaFile

    db = SessionLocal()
    try:
        source_row = (
            db.query(EpisodeFile).filter(EpisodeFile.file_path == str(source)).one()
        )
        for part in parts:
            part.write_bytes(b"y" * 32)
            db.add(
                MediaFile(
                    episode_file_id=source_row.id,
                    final_path=str(part),
                    file_size=32,
                    duration_seconds=700.0,
                )
            )
        db.commit()
    finally:
        db.close()

    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    db = SessionLocal()
    try:
        indexed = (
            db.query(EpisodeFile)
            .filter(EpisodeFile.file_path.in_([str(part) for part in parts]))
            .count()
        )
    finally:
        db.close()
    assert indexed == 0, "split outputs were indexed as source files"

    show = client.get(f"/api/v1/shows?library_id={library['id']}").json()[0]
    detail = client.get(f"/api/v1/shows/{show['id']}").json()
    episode = detail["seasons"][0]["episodes"][0]
    assert [file["file_path"] for file in episode["files"]] == [str(source)]
    assert len(episode["split_outputs"]) == 1


def test_two_phase_hide_sync_and_approval(client, tmp_path):
    show_name = _unique("StateMeta")
    media_root = tmp_path / "state-media"
    media_root.mkdir()
    (media_root / f"{show_name}.S02E03.mkv").write_bytes(b"x" * 64)

    library = _create_library(client)
    _add_root(client, library["id"], media_root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"
    show = client.get(f"/api/v1/shows?library_id={library['id']}").json()[0]
    show_id = show["id"]

    state = client.put(
        f"/api/v1/shows/{show_id}/state", json={"candidate_state": "ready"}
    )
    assert state.status_code == 200
    assert state.json()["candidate_state"] == "ready"

    invalid = client.put(
        f"/api/v1/shows/{show_id}/state", json={"candidate_state": "candidate"}
    )
    assert invalid.status_code == 422

    hidden = client.post(f"/api/v1/shows/{show_id}/hide")
    assert hidden.status_code == 200
    body = hidden.json()
    assert body["hidden"] is False
    assert body["pending_hide"] is True
    assert body["candidate_state"] == "off"

    still_visible = client.get(f"/api/v1/shows/{show_id}").json()
    assert still_visible["hidden"] is False
    assert still_visible["pending_hide"] is True
    assert still_visible["candidate_state"] == "off"

    synced = client.post(f"/api/v1/libraries/{library['id']}/sync")
    assert synced.status_code == 200
    assert synced.json()["synced"] >= 1
    assert synced.json()["hidden"] >= 1

    after_sync = client.get(f"/api/v1/shows/{show_id}").json()
    assert after_sync["hidden"] is True
    assert after_sync["pending_hide"] is False
    assert after_sync["candidate_state"] == "off"
    assert after_sync["synced_at"] is not None

    rejected_state = client.put(
        f"/api/v1/shows/{show_id}/state", json={"candidate_state": "pending"}
    )
    assert rejected_state.status_code == 400

    unhidden = client.post(f"/api/v1/shows/{show_id}/unhide").json()
    assert unhidden["hidden"] is False
    assert unhidden["pending_hide"] is False

    approved = client.post(f"/api/v1/shows/{show_id}/approve").json()
    assert approved["approved"] is True
    unapproved = client.post(f"/api/v1/shows/{show_id}/unapprove").json()
    assert unapproved["approved"] is False


def test_ambiguous_tmdb_search_does_not_pick_a_wrong_show():
    from services.library_scan import _pick_result

    ambiguous = [
        {"id": 1, "name": "Other A", "first_air_date": "2020-01-01"},
        {"id": 2, "name": "Other B", "first_air_date": "2020-01-01"},
    ]
    assert _pick_result(ambiguous, "Wanted Show", 2020) is None

    unrelated = [{"id": 9, "name": "Totally Different", "first_air_date": "2020-01-01"}]
    assert _pick_result(unrelated, "Wanted Show", 2020) is None

    exact = [{"id": 3, "name": "Wanted Show", "first_air_date": "2020-01-01"}]
    assert _pick_result(exact, "Wanted Show", 2020) == 3


def test_duplicate_titles_use_popularity_as_the_only_tiebreak():
    from services.library_scan import _pick_result

    # Two shows really do share a title (Curious George: 1980 and 2006).
    duplicates = [
        {
            "id": 117658,
            "name": "Curious George",
            "first_air_date": "1980-01-01",
            "popularity": 2.4,
        },
        {
            "id": 656,
            "name": "Curious George",
            "first_air_date": "2006-09-04",
            "popularity": 41.7,
        },
    ]
    assert _pick_result(duplicates, "Curious George", None) == 656
    # A year in the filename still wins over popularity.
    assert _pick_result(duplicates, "Curious George", 1980) == 117658
    # Indistinguishable popularity still refuses to guess.
    assert (
        _pick_result(
            [
                {"id": 1, "name": "Twin Show", "popularity": 5.0},
                {"id": 2, "name": "Twin Show", "popularity": 5.0},
            ],
            "Twin Show",
            None,
        )
        is None
    )
    # A more popular unrelated result must never beat the exact title.
    assert (
        _pick_result(
            [
                {"id": 1, "name": "Wanted Show", "popularity": 1.0},
                {"id": 2, "name": "Popular Other", "popularity": 99.0},
            ],
            "Wanted Show",
            None,
        )
        == 1
    )


def test_raw_cache_marks_invalid_json_and_applies_parsed_fields():
    from database import SessionLocal
    from models import Episode, Season, Series, TmdbRaw
    from services.tmdb_cache import parse_pending, store_tv_details

    db = SessionLocal()
    try:
        broken_key = f"broken:{uuid.uuid4().hex}"
        db.add(
            TmdbRaw(
                key=broken_key,
                media_type="tv",
                tmdb_id=None,
                json_text="not json",
                requested_with="test",
                parsed_at=None,
            )
        )
        db.commit()

        assert parse_pending(db) >= 1
        assert db.get(TmdbRaw, broken_key).parsed_at is not None

        tmdb_id = 9_000_000 + int(uuid.uuid4().int % 1_000_000)
        series = Series(title="Cache Show", tmdb_id=tmdb_id)
        db.add(series)
        db.flush()
        season = Season(series_id=series.id, season_number=1)
        db.add(season)
        db.flush()
        episode = Episode(season_id=season.id, episode_number=1)
        db.add(episode)
        db.flush()

        raw = {
            "id": tmdb_id,
            "name": "Parsed Cache Show",
            "overview": "From cache.",
            "vote_average": 7.5,
            "seasons": [{"season_number": 1, "id": 4242}],
            "episodes": [
                {
                    "season_number": 1,
                    "episode_number": 1,
                    "id": 5151,
                    "name": "Cached Episode",
                    "runtime": 22,
                }
            ],
        }
        store_tv_details(db, tmdb_id, raw)

        db.refresh(series)
        db.refresh(episode)
        # Filename title is the identity key; TMDB name stays only in raw JSON.
        assert series.title == "Cache Show"
        assert series.overview == "From cache."
        assert series.vote_average == 7.5
        assert season.tmdb_id == 4242
        assert episode.title == "Cached Episode"
        assert episode.runtime_minutes == 22
        cached = db.get(TmdbRaw, f"tv:{tmdb_id}")
        assert cached.json_text
        assert cached.parsed_at is not None

        # Source identity now lives in episode_file_sources; EpisodeFile keeps
        # a legacy, non-unique source_key for older readers.
        indexes = db.execute(text("PRAGMA index_list(episode_files)")).fetchall()
        assert not any(
            row[2] == 1
            and [
                info[2]
                for info in db.execute(text(f"PRAGMA index_info({row[1]})")).fetchall()
            ]
            == ["source_key"]
            for row in indexes
        ), indexes
        mapping_columns = {
            row[1]
            for row in db.execute(text("PRAGMA table_info(episode_file_sources)")).fetchall()
        }
        assert {"source_key", "episode_file_id", "library_root_id"} <= mapping_columns
    finally:
        db.close()


def test_one_library_scan_at_a_time(client):
    from database import SessionLocal
    from models import ScanTask

    library = _create_library(client)
    db = SessionLocal()
    try:
        blocker = ScanTask(
            scope="library", scope_id=library["id"], status="running"
        )
        db.add(blocker)
        db.commit()
        blocker_id = blocker.id
    finally:
        db.close()

    try:
        blocked = client.post(f"/api/v1/libraries/{library['id']}/scan")
        assert blocked.status_code == 409
    finally:
        _delete_task(blocker_id)


def test_stale_running_scan_is_reclaimed(client):
    from database import SessionLocal
    from models import ScanTask
    from services import library_scan

    library = _create_library(client)
    old = datetime.utcnow() - timedelta(
        seconds=library_scan.STALE_SCAN_SECONDS + 60
    )
    db = SessionLocal()
    try:
        stale = ScanTask(
            scope="library",
            scope_id=library["id"],
            status="running",
            created_at=old,
            updated_at=old,
        )
        db.add(stale)
        db.commit()
        stale_id = stale.id
    finally:
        db.close()

    started = None
    try:
        started = client.post(f"/api/v1/libraries/{library['id']}/scan")
        assert started.status_code == 200, started.text
        assert _wait_scan(client, started.json()["id"])["status"] == "completed"
        reclaimed = client.get(f"/api/v1/library-scans/{stale_id}").json()
        assert reclaimed["status"] == "cancelled"
        assert "stale" in reclaimed["error_message"]
    finally:
        _delete_task(stale_id)
        if started:
            _delete_task(started.json()["id"])


def test_concurrent_scan_starts_only_one_wins(client, monkeypatch):
    from services import library_scan

    library = _create_library(client)
    entered = threading.Event()
    release = threading.Event()

    def blocking_scan(db, task):
        entered.set()
        assert release.wait(timeout=10)

    monkeypatch.setattr(library_scan, "run_library_scan", blocking_scan)

    result = {}

    def first_start():
        result["response"] = client.post(
            f"/api/v1/libraries/{library['id']}/scan"
        )

    thread = threading.Thread(target=first_start)
    thread.start()
    assert entered.wait(timeout=10), "first scan worker never started"

    try:
        with TestClient(APP) as second_client:
            second = second_client.post(f"/api/v1/libraries/{library['id']}/scan")
    finally:
        release.set()
        thread.join(timeout=10)

    assert not thread.is_alive()
    assert result["response"].status_code == 200
    assert second.status_code == 409
    _delete_task(result["response"].json()["id"])


def test_worker_stop_keeps_completed_items(client, tmp_path, monkeypatch):
    from database import SessionLocal
    from models import ScanTask
    from services import library_scan

    show_name = _unique("StopMeta")
    root = tmp_path / "stop-media"
    root.mkdir()
    for episode in (1, 2, 3):
        (root / f"{show_name}.S01E0{episode}.mkv").write_bytes(b"x" * 32)

    library = _create_library(client)
    _add_root(client, library["id"], root)
    db = SessionLocal()
    try:
        task = ScanTask(
            scope="library", scope_id=library["id"], status="pending"
        )
        db.add(task)
        db.commit()
        task_id = task.id
    finally:
        db.close()

    original = library_scan._process_file

    def cancel_after_first(worker_db, file_path, stable_key, lookup_cache):
        original(worker_db, file_path, stable_key, lookup_cache)
        worker_db.commit()
        stop_db = SessionLocal()
        try:
            stop_task = stop_db.get(ScanTask, task_id)
            stop_task.status = "cancelled"
            stop_db.commit()
        finally:
            stop_db.close()

    monkeypatch.setattr(library_scan, "_process_file", cancel_after_first)

    db = SessionLocal()
    try:
        library_scan.run_library_scan(db, db.get(ScanTask, task_id))
    finally:
        db.close()

    progress = client.get(f"/api/v1/library-scans/{task_id}").json()
    assert progress["status"] == "cancelled", progress
    assert progress["processed_files"] == 1

    shows = client.get(f"/api/v1/shows?library_id={library['id']}").json()
    assert len(shows) == 1
    detail = client.get(f"/api/v1/shows/{shows[0]['id']}").json()
    assert [e["episode_number"] for e in detail["seasons"][0]["episodes"]] == [1]


def test_scan_applies_show_metadata_before_the_walk_ends(client, tmp_path, monkeypatch):
    from database import SessionLocal
    from models import ScanTask
    from services import library_scan

    show_name = _unique("ProgressiveMeta")
    root = tmp_path / "progressive-media"
    root.mkdir()
    for episode in (1, 2):
        (root / f"{show_name}.S01E0{episode}.mkv").write_bytes(b"x" * 32)

    library = _create_library(client)
    _add_root(client, library["id"], root)

    tmdb_id = 7_000_000 + int(uuid.uuid4().int % 1_000_000)
    details = {
        "id": tmdb_id,
        "name": show_name,
        "overview": "Progressive overview",
        "poster_path": "/progressive.jpg",
        "seasons": [{"season_number": 1, "id": 11}],
        "episodes": [
            {
                "season_number": 1,
                "episode_number": 1,
                "id": 12,
                "name": "One",
                "runtime": 22,
            },
            {
                "season_number": 1,
                "episode_number": 2,
                "id": 13,
                "name": "Two",
                "runtime": 23,
            },
        ],
    }
    monkeypatch.setattr(
        library_scan,
        "_lookup_tmdb",
        lambda title, year, season_numbers=None: (tmdb_id, details),
    )

    progress_at_apply = []
    original_store = library_scan.store_tv_details

    def record_progress(db, show_tmdb_id, raw, **kwargs):
        task = (
            db.query(ScanTask)
            .filter(ScanTask.scope == "library", ScanTask.status == "running")
            .first()
        )
        if task is not None:
            progress_at_apply.append((task.processed_files, task.total_files))
        return original_store(db, show_tmdb_id, raw, **kwargs)

    monkeypatch.setattr(library_scan, "store_tv_details", record_progress)

    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    # The first write happens on the first file, not after the whole walk.
    assert progress_at_apply
    processed, total = progress_at_apply[0]
    assert total == 2
    assert processed == 1

    show = client.get(f"/api/v1/shows?library_id={library['id']}").json()[0]
    assert show["overview"] == "Progressive overview"
    assert show["poster_path"] == "/progressive.jpg"

    db = SessionLocal()
    try:
        assert db.get(ScanTask, task["id"]).status == "completed"
    finally:
        db.close()


def test_partial_scan_marks_partial_and_keeps_good_items(client, tmp_path):
    root = tmp_path / "partial-media"
    root.mkdir()
    good = _unique("GoodMeta")
    broken = _unique("BrokenMeta")
    (root / f"{good}.S01E01.mkv").write_bytes(b"x" * 32)
    (root / f"{broken}.S01E01.mkv").symlink_to(root / "missing-source.bin")

    library = _create_library(client)
    _add_root(client, library["id"], root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    progress = _wait_scan(client, task["id"])
    assert progress["status"] == "partial", progress
    assert broken in progress["error_message"]

    shows = client.get(f"/api/v1/shows?library_id={library['id']}").json()
    assert [s["title"] for s in shows] == [good]


def test_keyed_scan_and_no_key_rescan_preserves_show_identity(
    client, tmp_path, monkeypatch
):
    from database import SessionLocal
    from models import TmdbRaw
    from services import tmdb

    show_name = _unique("KeyedMeta")
    root = tmp_path / "keyed-media"
    root.mkdir()
    for episode in (1, 2):
        (root / f"{show_name}.2020.S01E0{episode}.mkv").write_bytes(b"x" * 32)

    library = _create_library(client)
    _add_root(client, library["id"], root)

    calls = []

    def fake_get(path, params=None):
        calls.append((path, params))
        if path == "/search/tv":
            return {
                "results": [
                    {
                        "id": 111,
                        "name": show_name,
                        "first_air_date": "1999-01-01",
                    },
                    {
                        "id": 222,
                        "name": show_name,
                        "first_air_date": "2020-05-01",
                    },
                ]
            }
        if path == "/tv/222":
            return {
                "id": 222,
                "name": "Different TMDB Name",
                "overview": "TMDB overview",
                "first_air_date": "2020-05-01",
                "vote_average": 8.1,
                "poster_path": "/p.jpg",
                "seasons": [{"season_number": 1, "id": 333}],
            }
        if path == "/tv/222/season/1":
            return {
                "episodes": [
                    {
                        "episode_number": 1,
                        "id": 444,
                        "name": "TMDB Ep One",
                        "runtime": 24,
                    },
                    {
                        "episode_number": 2,
                        "id": 445,
                        "name": "TMDB Ep Two",
                        "runtime": 25,
                    },
                ]
            }
        raise AssertionError(f"unexpected path: {path}")

    monkeypatch.setenv("TMDB_KEY", "test-key")
    monkeypatch.setattr(tmdb, "_get", fake_get)

    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed", task
    assert len([path for path, _ in calls if path == "/search/tv"]) == 1
    assert len([path for path, _ in calls if path == "/tv/222"]) == 1
    assert len([path for path, _ in calls if path == "/tv/222/season/1"]) == 1
    search_params = next(params for path, params in calls if path == "/search/tv")
    assert search_params["first_air_date_year"] == "2020"

    shows = client.get(f"/api/v1/shows?library_id={library['id']}").json()
    assert len(shows) == 1
    show = shows[0]
    assert show["title"] == show_name
    assert show["tmdb_id"] == 222
    assert show["overview"] == "TMDB overview"

    detail = client.get(f"/api/v1/shows/{show['id']}").json()
    episodes = detail["seasons"][0]["episodes"]
    assert [e["title"] for e in episodes] == ["TMDB Ep One", "TMDB Ep Two"]
    assert [e["runtime_minutes"] for e in episodes] == [24, 25]

    db = SessionLocal()
    try:
        assert db.get(TmdbRaw, "tv:222") is not None
    finally:
        db.close()

    monkeypatch.delenv("TMDB_KEY")
    second = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, second["id"])["status"] == "completed"
    shows_after = client.get(f"/api/v1/shows?library_id={library['id']}").json()
    assert [s["id"] for s in shows_after] == [show["id"]]
    assert shows_after[0]["title"] == show_name
    assert shows_after[0]["tmdb_id"] == 222


def test_db_enforces_one_active_library_scan(client):
    from database import SessionLocal
    from models import ScanTask
    from sqlalchemy.exc import IntegrityError

    library = _create_library(client)
    db = SessionLocal()
    first_id = None
    try:
        first = ScanTask(
            scope="library", scope_id=library["id"], status="running"
        )
        db.add(first)
        db.commit()
        first_id = first.id

        db.add(ScanTask(scope="library", scope_id=library["id"], status="pending"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()
    if first_id:
        _delete_task(first_id)


def test_live_worker_survives_stale_timestamp(client):
    from database import SessionLocal
    from models import ScanTask
    from services import library_scan

    library = _create_library(client)
    old = datetime.utcnow() - timedelta(seconds=library_scan.STALE_SCAN_SECONDS + 60)
    token = f"live-test:{uuid.uuid4().hex}"
    library_scan._live_workers.add(token)

    db = SessionLocal()
    try:
        task = ScanTask(
            scope="library",
            scope_id=library["id"],
            status="running",
            worker_id=token,
            heartbeat_at=old,
            created_at=old,
            updated_at=old,
        )
        db.add(task)
        db.commit()
        task_id = task.id
    finally:
        db.close()

    try:
        db = SessionLocal()
        try:
            assert library_scan.reclaim_stale_library_scans(db, timeout_seconds=1) == 0
            assert db.get(ScanTask, task_id).status == "running"
        finally:
            db.close()

        library_scan._live_workers.discard(token)
        db = SessionLocal()
        try:
            assert library_scan.reclaim_stale_library_scans(db, timeout_seconds=1) == 1
            assert db.get(ScanTask, task_id).status == "cancelled"
        finally:
            db.close()
    finally:
        library_scan._live_workers.discard(token)
        _delete_task(task_id)


def test_overlapping_roots_keep_one_file_with_two_source_keys(client, tmp_path):
    show_name = _unique("OverlapMeta")
    parent = tmp_path / "overlap"
    nested = parent / "nested"
    nested.mkdir(parents=True)
    filename = f"{show_name}.S01E01.mkv"
    (nested / filename).write_bytes(b"x" * 32)

    lib_a = _create_library(client)
    root_a = _add_root(client, lib_a["id"], parent)
    lib_b = _create_library(client)
    root_b = _add_root(client, lib_b["id"], nested)

    for library in (lib_a, lib_b):
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"

    shows_a = client.get(f"/api/v1/shows?library_id={lib_a['id']}").json()
    shows_b = client.get(f"/api/v1/shows?library_id={lib_b['id']}").json()
    assert [s["title"] for s in shows_a] == [show_name]
    assert [s["id"] for s in shows_b] == [s["id"] for s in shows_a]

    detail = client.get(f"/api/v1/shows/{shows_a[0]['id']}").json()
    files = detail["seasons"][0]["episodes"][0]["files"]
    assert len(files) == 1
    assert set(files[0]["source_keys"]) == {
        f"{root_a['id']}:nested/{filename}",
        f"{root_b['id']}:{filename}",
    }


def test_library_delete_cleans_metadata_and_blocks_orphan_hide(client, tmp_path):
    from database import SessionLocal
    from models import Series

    show_name = _unique("DeleteMeta")
    root = tmp_path / "delete-media"
    root.mkdir()
    (root / f"{show_name}.S01E01.mkv").write_bytes(b"x" * 32)
    library = _create_library(client)
    _add_root(client, library["id"], root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"
    show = client.get(f"/api/v1/shows?library_id={library['id']}").json()[0]

    db = SessionLocal()
    try:
        orphan = Series(title=_unique("OrphanMeta"))
        db.add(orphan)
        db.commit()
        orphan_id = orphan.id
    finally:
        db.close()
    assert client.post(f"/api/v1/shows/{orphan_id}/hide").status_code == 409

    assert client.delete(f"/api/v1/libraries/{library['id']}").status_code == 200
    assert client.get(f"/api/v1/shows/{show['id']}").status_code == 404


def test_show_detail_lists_one_file_under_every_covered_episode(client, tmp_path):
    """A SxxEyy-Ezz file is shown for both episodes it holds."""
    from database import SessionLocal
    from models import Series

    show_name = _unique("CoverageShow")
    root = tmp_path / "coverage-media"
    root.mkdir()
    (root / f"{show_name}.S01E01-E02.mkv").write_bytes(b"x" * 64)
    (root / f"{show_name}.S01E03.mkv").write_bytes(b"x" * 64)

    library = _create_library(client)
    _add_root(client, library["id"], root)
    try:
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            show_id = db.query(Series).filter(Series.title == show_name).one().id
        finally:
            db.close()

        detail = client.get(f"/api/v1/shows/{show_id}").json()
        episodes = {
            episode["episode_number"]: episode
            for episode in detail["seasons"][0]["episodes"]
        }
        assert sorted(episodes) == [1, 2, 3]
        assert [file["covered_episodes"] for file in episodes[1]["files"]] == [[1, 2]]
        assert [file["covered_episodes"] for file in episodes[2]["files"]] == [[1, 2]]
        assert [file["covered_episodes"] for file in episodes[3]["files"]] == [[3]]
    finally:
        client.delete(f"/api/v1/libraries/{library['id']}")


def test_ensure_schema_backfills_old_database(tmp_path, monkeypatch):
    import sqlite3

    from sqlalchemy import create_engine

    import database as db_module

    old_path = tmp_path / "old-schema.db"
    conn = sqlite3.connect(old_path)
    conn.executescript(
        """
        CREATE TABLE series (
            id INTEGER PRIMARY KEY, tmdb_id INTEGER, title VARCHAR,
            created_at DATETIME
        );
        CREATE TABLE episodes (
            id INTEGER PRIMARY KEY, season_id INTEGER, episode_number INTEGER,
            title VARCHAR
        );
        CREATE TABLE episode_files (
            id INTEGER PRIMARY KEY, episode_id INTEGER, file_path VARCHAR NOT NULL,
            source_key VARCHAR, file_size INTEGER
        );
        CREATE UNIQUE INDEX ix_episode_files_source_key
            ON episode_files(source_key);
        CREATE TABLE scan_tasks (
            id INTEGER PRIMARY KEY, scope VARCHAR, scope_id INTEGER,
            status VARCHAR, total_files INTEGER DEFAULT 0,
            processed_files INTEGER DEFAULT 0, current_file VARCHAR,
            error_message TEXT, created_at DATETIME, updated_at DATETIME
        );
        INSERT INTO episode_files (file_path, source_key)
            VALUES ('/media/Old.S01E01.mkv', '7:Old.S01E01.mkv');
        INSERT INTO scan_tasks (scope, scope_id, status)
            VALUES ('library', 1, 'running');
        INSERT INTO scan_tasks (scope, scope_id, status)
            VALUES ('library', 1, 'pending');
        """
    )
    conn.commit()
    conn.close()

    old_engine = create_engine(
        f"sqlite:///{old_path}", connect_args={"check_same_thread": False}
    )
    monkeypatch.setattr(db_module, "engine", old_engine)
    db_module.ensure_schema()

    conn = sqlite3.connect(old_path)
    try:
        series_columns = {row[1] for row in conn.execute("PRAGMA table_info(series)")}
        assert {
            "approved",
            "hidden",
            "pending_hide",
            "candidate_state",
            "synced_at",
        } <= series_columns

        episode_columns = {row[1] for row in conn.execute("PRAGMA table_info(episodes)")}
        assert {
            "approved_as_is",
            "override_point",
            "reviewed_at",
        } <= episode_columns

        scan_columns = {row[1] for row in conn.execute("PRAGMA table_info(scan_tasks)")}
        assert {"worker_id", "heartbeat_at"} <= scan_columns

        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "episode_file_sources" in tables

        mappings = conn.execute(
            "SELECT source_key, episode_file_id, library_root_id "
            "FROM episode_file_sources"
        ).fetchall()
        assert mappings == [("7:Old.S01E01.mkv", 1, 7)]

        indexes = conn.execute("PRAGMA index_list(episode_files)").fetchall()
        assert not any(row[1] == "ix_episode_files_source_key" for row in indexes)
        active_indexes = {row[1] for row in conn.execute("PRAGMA index_list(scan_tasks)")}
        assert "uq_one_active_library_scan" in active_indexes

        statuses = [
            row[0]
            for row in conn.execute("SELECT status FROM scan_tasks ORDER BY id")
        ]
        assert statuses == ["running", "cancelled"]
    finally:
        conn.close()
    old_engine.dispose()


def test_title_normalization_drops_punctuation_and_country_markers():
    from services.library_scan import normalize_title

    assert normalize_title("Grey's Anatomy") == normalize_title("Greys Anatomy")
    assert normalize_title("Schitt's Creek") == normalize_title("Schitts Creek")
    assert normalize_title("Law & Order") == normalize_title("Law and Order")
    assert normalize_title("Shōgun") == "shogun"
    assert normalize_title("Euphoria (US)") == "euphoria"
    # A trailing word must not be mistaken for a country marker.
    assert normalize_title("The Last of Us") == "the last of us"


def test_a_title_that_is_only_a_year_is_not_used_as_a_year_filter():
    from services.library_scan import _title_and_year

    # "1923" is the show's name; filtering on first_air_date_year found nothing.
    assert _title_and_year("1923 - S01E01 - 1923.mkv", "1923") == ("1923", None)
    assert _title_and_year("The Show.2022.S01E01.mkv", "The Show 2022") == (
        "The Show",
        2022,
    )


def test_unique_containment_resolves_a_longer_provider_title():
    from services.library_scan import _pick_result

    results = [
        {
            "id": 7,
            "name": "Frank Herbert's Children of Dune",
            "first_air_date": "2003-03-16",
        }
    ]
    assert _pick_result(results, "Children of Dune", None) == 7

    # Two shows containing the wanted title stay ambiguous: never guess.
    ambiguous = [
        {"id": 1, "name": "Children of Dune: Part One"},
        {"id": 2, "name": "Children of Dune: Part Two"},
    ]
    assert _pick_result(ambiguous, "Children of Dune", None) is None


def test_tvmaze_parser_strips_html_and_picks_exact_titles():
    from services import tvmaze

    parsed = tvmaze.parse_show(
        {
            "id": 42,
            "name": "The Backrooms",
            "premiered": "2022-06-01",
            "summary": "<p>Explore the <b>endless</b> rooms.</p>",
            "image": {"original": "https://static.tvmaze.com/backrooms.jpg"},
            "rating": {"average": 6.5},
        }
    )
    assert parsed["tvmaze_id"] == 42
    assert parsed["year"] == 2022
    assert parsed["overview"] == "Explore the endless rooms."
    assert parsed["poster_url"] == "https://static.tvmaze.com/backrooms.jpg"

    exact = tvmaze.pick_show(
        [{"id": 42, "name": "The Backrooms"}], "The Backrooms", 2022
    )
    assert exact and exact["tvmaze_id"] == 42
    assert tvmaze.pick_show([{"id": 1, "name": "Other"}], "The Backrooms") is None


def test_scan_falls_back_to_tvmaze_when_tmdb_finds_nothing(client, tmp_path, monkeypatch):
    from database import SessionLocal
    from models import Series
    from services import library_scan

    show_name = _unique("BackroomsFallback")
    root = tmp_path / "fallback-media"
    root.mkdir()
    (root / f"{show_name}.S01E01.mkv").write_bytes(b"x" * 64)

    monkeypatch.setattr(library_scan.tmdb, "has_key", lambda: True)
    monkeypatch.setattr(library_scan, "_lookup_tmdb", lambda *a, **k: (None, None))
    monkeypatch.setattr(
        library_scan,
        "_lookup_tvmaze",
        lambda title, year: {
            "tvmaze_id": 4242,
            "title": show_name,
            "year": 2022,
            "first_air_date": "2022-06-01",
            "overview": "Explore the endless rooms.",
            "poster_url": "https://static.tvmaze.com/backrooms.jpg",
            "vote_average": 6.5,
        },
    )

    library = _create_library(client)
    _add_root(client, library["id"], root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    db = SessionLocal()
    try:
        series = db.query(Series).filter(Series.title == show_name).one()
        assert series.tvmaze_id == 4242
        assert series.tmdb_id is None
        assert series.metadata_source == "tvmaze"
        assert series.poster_url == "https://static.tvmaze.com/backrooms.jpg"
        assert series.overview == "Explore the endless rooms."
    finally:
        db.close()

    shows = client.get(f"/api/v1/shows?library_id={library['id']}").json()
    listed = next(show for show in shows if show["title"] == show_name)
    assert listed["poster_url"] == "https://static.tvmaze.com/backrooms.jpg"
    assert listed["metadata_source"] == "tvmaze"


def test_unmatched_show_is_not_relooked_up_until_the_retry_window(
    client, tmp_path, monkeypatch
):
    from services import library_scan

    show_name = _unique("NoMetaRetry")
    root = tmp_path / "no-meta-retry"
    root.mkdir()
    (root / f"{show_name}.S01E01.mkv").write_bytes(b"x" * 64)

    monkeypatch.setattr(library_scan.tmdb, "has_key", lambda: True)
    monkeypatch.setattr(library_scan, "_lookup_tmdb", lambda *a, **k: (None, None))
    monkeypatch.setattr(library_scan, "_lookup_tvmaze", lambda title, year: None)

    lookups = []
    real_lookup = library_scan._lookup_series

    def counting_lookup(title, year, season_numbers=None):
        lookups.append(title)
        return real_lookup(title, year, season_numbers)

    monkeypatch.setattr(library_scan, "_lookup_series", counting_lookup)

    library = _create_library(client)
    _add_root(client, library["id"], root)

    first = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, first["id"])["status"] == "completed"
    assert len(lookups) == 1

    second = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, second["id"])["status"] == "completed"
    assert len(lookups) == 1, "failed lookup was retried before the retry window"

    third = client.post(f"/api/v1/libraries/{library['id']}/scan?full=true").json()
    assert _wait_scan(client, third["id"])["status"] == "completed"
    assert len(lookups) == 2, "a full scan must retry the failed lookup"


def test_manual_metadata_match_attaches_and_clears(client, tmp_path, monkeypatch):
    from database import SessionLocal
    from models import Series
    from services import tvmaze

    show_name = _unique("ManualMatch")
    root = tmp_path / "manual-match"
    root.mkdir()
    (root / f"{show_name}.S01E01.mkv").write_bytes(b"x" * 64)

    library = _create_library(client)
    _add_root(client, library["id"], root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    db = SessionLocal()
    try:
        show_id = db.query(Series.id).filter(Series.title == show_name).scalar()
    finally:
        db.close()

    payload = {
        "id": 77,
        "name": "Fushigi Yuugi",
        "premiered": "1995-04-06",
        "image": {"original": "https://static.tvmaze.com/fushigi.jpg"},
        "summary": "<p>A girl is pulled into a book.</p>",
    }
    monkeypatch.setattr(tvmaze, "search_shows", lambda query: [payload])
    monkeypatch.setattr(tvmaze, "get_show", lambda show_id_: payload)

    found = client.get(f"/api/v1/shows/{show_id}/metadata/search?query=Fushigi")
    assert found.status_code == 200, found.text
    candidates = found.json()["results"]
    assert [(row["provider"], row["id"]) for row in candidates] == [("tvmaze", 77)]

    attached = client.put(
        f"/api/v1/shows/{show_id}/metadata", json={"provider": "tvmaze", "id": 77}
    )
    assert attached.status_code == 200, attached.text
    body = attached.json()
    assert body["metadata_source"] == "tvmaze"
    assert body["tvmaze_id"] == 77
    assert body["poster_url"] == "https://static.tvmaze.com/fushigi.jpg"
    assert body["overview"] == "A girl is pulled into a book."

    cleared = client.put(f"/api/v1/shows/{show_id}/metadata", json={"provider": None})
    assert cleared.status_code == 200
    assert cleared.json()["metadata_source"] is None
    assert cleared.json()["poster_url"] is None


def test_leading_article_matches_without_guessing():
    from services import tvmaze
    from services.library_scan import _pick_result

    tmdb_results = [
        {"id": 11, "name": "The Backrooms"},
        {"id": 12, "name": "Into the Backrooms"},
    ]
    assert _pick_result(tmdb_results, "Backrooms", None) == 11

    tvmaze_results = [
        {"id": 1, "name": "The Backrooms"},
        {"id": 2, "name": "Into the Backrooms"},
    ]
    picked = tvmaze.pick_show(tvmaze_results, "Backrooms")
    assert picked and picked["tvmaze_id"] == 1

    # Two different article variants remain ambiguous.
    assert (
        _pick_result(
            [{"id": 1, "name": "The Show"}, {"id": 2, "name": "A Show"}], "Show", None
        )
        is None
    )


def test_details_apply_to_every_series_row_sharing_a_tmdb_id(client):
    from database import SessionLocal
    from models import Series, TmdbRaw
    from services.tmdb_cache import store_tv_details

    db = SessionLocal()
    try:
        first = Series(title=_unique("DupShowA"), tmdb_id=990001)
        second = Series(title=_unique("DupShowB"), tmdb_id=990001)
        db.add_all([first, second])
        db.commit()
        first_id, second_id = first.id, second.id
    finally:
        db.close()

    raw = {
        "id": 990001,
        "name": "Dup Show",
        "overview": "Two rows, one show.",
        "poster_path": "/dup.jpg",
        "first_air_date": "2023-01-01",
    }
    db = SessionLocal()
    try:
        store_tv_details(db, 990001, raw)
    finally:
        db.close()

    db = SessionLocal()
    try:
        for show_id in (first_id, second_id):
            row = db.get(Series, show_id)
            assert row.poster_path == "/dup.jpg", row.title
            assert row.overview == "Two rows, one show."
            assert row.metadata_source == "tmdb"
        db.query(Series).filter(Series.id.in_([first_id, second_id])).delete(
            synchronize_session=False
        )
        db.query(TmdbRaw).filter(TmdbRaw.key == "tv:990001").delete()
        db.commit()
    finally:
        db.close()


def test_duplicate_series_with_one_tmdb_id_are_merged(client):
    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series
    from services.library_scan import merge_duplicate_series

    db = SessionLocal()
    try:
        keep = Series(title=_unique("MergeKeep"), tmdb_id=990002)
        duplicate = Series(
            title=_unique("MergeDup"), tmdb_id=990002, overview="From TMDB"
        )
        db.add_all([keep, duplicate])
        db.flush()
        season_one = Season(series_id=keep.id, season_number=1)
        season_two = Season(series_id=duplicate.id, season_number=2)
        db.add_all([season_one, season_two])
        db.flush()
        episode_two = Episode(season_id=season_two.id, episode_number=1)
        db.add(episode_two)
        db.flush()
        episode_file = EpisodeFile(
            file_path=f"/tmp/{keep.id}-merge-s02e01.mkv", episode_id=episode_two.id
        )
        db.add(episode_file)
        db.commit()
        keep_id, duplicate_id, file_id = keep.id, duplicate.id, episode_file.id
    finally:
        db.close()

    db = SessionLocal()
    try:
        assert merge_duplicate_series(db) >= 1
        assert db.get(Series, duplicate_id) is None
        kept = db.get(Series, keep_id)
        assert kept.overview == "From TMDB"
        moved = db.get(EpisodeFile, file_id)
        assert moved is not None
        assert moved.episode.season.series_id == keep_id
        assert moved.episode.season.season_number == 2

        episode_id = moved.episode_id
        db.delete(moved)
        db.flush()
        db.query(Episode).filter(Episode.id == episode_id).delete()
        db.query(Season).filter(Season.series_id == keep_id).delete()
        db.query(Series).filter(Series.id == keep_id).delete()
        db.commit()
    finally:
        db.close()


def test_show_list_reports_a_season_count(client, tmp_path):
    show_name = _unique("SeasonCount")
    root = tmp_path / "season-count"
    for season in (1, 2):
        folder = root / show_name / f"Season 0{season}"
        folder.mkdir(parents=True)
        (folder / f"{show_name} - S0{season}E01.mkv").write_bytes(b"x" * 64)

    library = _create_library(client)
    _add_root(client, library["id"], root)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"

    shows = client.get(f"/api/v1/shows?library_id={library['id']}").json()
    listed = next(show for show in shows if show["title"] == show_name)
    assert listed["season_count"] == 2
