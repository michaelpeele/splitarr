"""Scoped library scan API: show, season and episode targets."""
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import conftest
from services import library_scan

APP = conftest.APP


@pytest.fixture(autouse=True)
def no_tmdb_key(monkeypatch):
    monkeypatch.delenv("TMDB_KEY", raising=False)
    monkeypatch.setattr(library_scan, "_lookup_tmdb", lambda title, year, season_numbers=None: (None, None))


@pytest.fixture()
def client():
    with TestClient(APP) as c:
        yield c


def _unique(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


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


@pytest.fixture()
def seeded(client, tmp_path):
    root = tmp_path / _unique("root")
    root.mkdir()
    for name in (
        "Alpha.Show.S01E01.mkv",
        "Alpha.Show.S01E02.mkv",
        "Beta.Show.S01E01.mkv",
    ):
        (root / name).write_bytes(b"video")

    library = client.post(
        "/api/v1/libraries", json={"name": _unique("Library")}
    ).json()
    client.post(
        f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)}
    )

    scan = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
    done = _wait_scan(client, scan["id"])
    assert done["status"] == "completed", done
    _delete_task(scan["id"])

    from database import SessionLocal
    from models import Series

    db = SessionLocal()
    try:
        alpha = db.query(Series).filter(Series.title.like("Alpha%")).first()
        assert alpha is not None
        season = alpha.seasons[0]
        ordered = sorted(season.episodes, key=lambda item: item.episode_number)
        assert len(ordered) == 2
        ids = {
            "show_id": alpha.id,
            "season_id": season.id,
            "episode_id": ordered[0].id,
            "series_ids": [row[0] for row in db.query(Series.id).all()],
            "root": str(root),
        }
    finally:
        db.close()

    yield ids, library["id"]

    db = SessionLocal()
    try:
        for series in db.query(Series).filter(Series.id.in_(ids["series_ids"])).all():
            db.delete(series)
        from models import Library

        library_row = db.get(Library, library["id"])
        if library_row:
            db.delete(library_row)
        db.commit()
    finally:
        db.close()


def _start(client, url, library_id):
    response = client.post(url, json={"library_id": library_id})
    assert response.status_code == 200, response.text
    scan = response.json()
    done = _wait_scan(client, scan["id"])
    _delete_task(scan["id"])
    return done


def test_show_scan_visits_only_show_files(client, seeded):
    ids, library_id = seeded
    done = _start(client, f"/api/v1/shows/{ids['show_id']}/scan", library_id)
    assert done["status"] == "completed", done
    assert done["total_files"] == 2, done


def test_season_scan_visits_only_season_files(client, seeded):
    ids, library_id = seeded
    done = _start(client, f"/api/v1/seasons/{ids['season_id']}/scan", library_id)
    assert done["status"] == "completed", done
    assert done["total_files"] == 2, done


def test_episode_scan_visits_only_episode_file(client, seeded):
    ids, library_id = seeded
    done = _start(client, f"/api/v1/episodes/{ids['episode_id']}/scan", library_id)
    assert done["status"] == "completed", done
    assert done["total_files"] == 1, done


def test_scoped_scan_requires_library_id(client, seeded):
    ids, _ = seeded
    response = client.post(f"/api/v1/episodes/{ids['episode_id']}/scan", json={})
    assert response.status_code == 422, response.text


def test_scoped_scan_rejects_unknown_library(client, seeded):
    ids, _ = seeded
    response = client.post(
        f"/api/v1/shows/{ids['show_id']}/scan", json={"library_id": 987654321}
    )
    assert response.status_code == 404, response.text


def test_scoped_scan_rejects_library_without_target_files(client, seeded):
    ids, _ = seeded
    library = client.post(
        "/api/v1/libraries", json={"name": _unique("EmptyLibrary")}
    ).json()
    try:
        response = client.post(
            f"/api/v1/shows/{ids['show_id']}/scan",
            json={"library_id": library["id"]},
        )
        assert response.status_code == 400, response.text
    finally:
        from database import SessionLocal
        from models import Library

        db = SessionLocal()
        try:
            row = db.get(Library, library["id"])
            if row:
                db.delete(row)
                db.commit()
        finally:
            db.close()


def test_scoped_scan_respects_one_active_scan(client, seeded, monkeypatch):
    from routers import scoped_scans

    ids, library_id = seeded
    started = []
    monkeypatch.setattr(
        scoped_scans, "launch_scan", lambda background_tasks, task_id: started.append(task_id)
    )
    url = f"/api/v1/shows/{ids['show_id']}/scan"
    first = client.post(url, json={"library_id": library_id})
    assert first.status_code == 200, first.text
    second = client.post(url, json={"library_id": library_id})
    assert second.status_code == 409, second.text
    for task_id in started:
        _delete_task(task_id)


def test_scoped_scan_includes_new_unscanned_file(client, seeded):
    ids, library_id = seeded
    (Path(ids["root"]) / "Alpha.Show.S01E03.mkv").write_bytes(b"video")
    done = _start(client, f"/api/v1/shows/{ids['show_id']}/scan", library_id)
    assert done["status"] == "completed", done
    assert done["total_files"] == 3, done


def test_scoped_scan_stop_keeps_completed_items(client, seeded, monkeypatch):
    from database import SessionLocal
    from models import ScanTask

    ids, library_id = seeded
    db = SessionLocal()
    try:
        task = ScanTask(
            scope="library",
            scope_id=library_id,
            library_id=library_id,
            target_scope="show",
            target_id=ids["show_id"],
            status="pending",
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
    # The seeded files are already mapped and unchanged, so the rescan skip
    # would leave _process_file uncalled and the stop would never land. This
    # test is about stop semantics, so force every file through processing.
    monkeypatch.setattr(
        library_scan, "_is_unchanged_mapped", lambda *args, **kwargs: False
    )

    db = SessionLocal()
    try:
        library_scan.run_library_scan(db, db.get(ScanTask, task_id))
    finally:
        db.close()

    progress = client.get(f"/api/v1/library-scans/{task_id}").json()
    assert progress["status"] == "cancelled", progress
    assert progress["processed_files"] == 1, progress
    _delete_task(task_id)
