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
    assert read_paths == [], "unchanged files were read again"

    # Only the file that changed is re-read; its neighbour stays skipped.
    second.write_bytes(b"y" * 128)
    task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    assert _wait_scan(client, task["id"])["status"] == "completed"
    assert read_paths == [str(second)], read_paths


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
        library_scan, "_lookup_tmdb", lambda title, year: (tmdb_id, details)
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
