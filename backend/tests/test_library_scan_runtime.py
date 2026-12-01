"""Library scan runtime probing persists duration and the double flag."""
import os
import time
import uuid

import pytest
from fastapi.testclient import TestClient

import conftest

APP = conftest.APP


@pytest.fixture(autouse=True)
def no_tmdb_key(monkeypatch):
    monkeypatch.delenv("TMDB_KEY", raising=False)


@pytest.fixture()
def client():
    with TestClient(APP) as test_client:
        yield test_client


@pytest.fixture()
def probe_enabled(client):
    """Runtime probing is opt-in; these tests cover the probe itself."""
    assert client.put(
        "/api/v1/settings/probe_on_scan", json={"value": True}
    ).status_code == 200
    yield
    client.put("/api/v1/settings/probe_on_scan", json={"value": False})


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


def test_library_scan_probes_every_file_and_recomputes_flag(
    client, tmp_path, monkeypatch, probe_enabled
):
    from database import SessionLocal
    from models import EpisodeFile, Library, Setting
    from services import library_scan

    runtime_show = _unique("RuntimeProbe")
    plain_show = _unique("NoRuntimeProbe")
    tmdb_id = 8_000_000 + int(uuid.uuid4().int % 1_000_000)

    root = tmp_path / "runtime-media"
    root.mkdir()
    runtime_path = root / f"{runtime_show}.S01E01.mkv"
    plain_path = root / f"{plain_show}.S01E01.mkv"
    runtime_path.write_bytes(b"x" * 64)
    plain_path.write_bytes(b"x" * 64)

    details = {
        "id": tmdb_id,
        "name": runtime_show,
        "seasons": [
            {
                "season_number": 1,
                "id": 4242,
                "episodes": [
                    {
                        "season_number": 1,
                        "episode_number": 1,
                        "id": 5151,
                        "name": "Long Pilot",
                        "runtime": 20,
                    }
                ],
            }
        ],
        "episodes": [
            {
                "season_number": 1,
                "episode_number": 1,
                "id": 5151,
                "name": "Long Pilot",
                "runtime": 20,
            }
        ],
    }

    def fake_lookup(title, year, season_numbers=None):
        if runtime_show in title:
            return tmdb_id, details
        return None, None

    probe_calls = []
    probe_durations = {str(runtime_path): 2400.0, str(plain_path): 7200.0}

    def fake_probe(file_path):
        probe_calls.append(file_path)
        return {"format": {"duration": probe_durations[file_path]}, "streams": []}

    monkeypatch.setattr(library_scan, "_lookup_tmdb", fake_lookup)
    monkeypatch.setattr(library_scan, "probe_file_info", fake_probe)

    library = client.post("/api/v1/libraries", json={"name": _unique("RuntimeLib")}).json()
    client.post(
        f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)}
    )

    try:
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            runtime_file = (
                db.query(EpisodeFile)
                .filter(EpisodeFile.file_path == str(runtime_path))
                .one()
            )
            plain_file = (
                db.query(EpisodeFile)
                .filter(EpisodeFile.file_path == str(plain_path))
                .one()
            )
            assert runtime_file.duration_seconds == 2400.0
            assert runtime_file.last_probed_at is not None
            assert runtime_file.potential_double is True
            # Every mapped file is probed now, including episodes with no
            # TMDB runtime: the measured length is what the show page shows.
            assert plain_file.duration_seconds == 7200.0
            assert plain_file.last_probed_at is not None
            assert not plain_file.potential_double
        finally:
            db.close()

        assert sorted(probe_calls) == sorted([str(runtime_path), str(plain_path)])

        second = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, second["id"])["status"] == "completed"
        assert len(probe_calls) == 2, "unchanged file was re-probed"

        # A size/mtime change must invalidate the cached probe and duration.
        old_mtime = runtime_path.stat().st_mtime
        runtime_path.write_bytes(b"x" * 128)
        os.utime(runtime_path, (old_mtime + 10, old_mtime + 10))
        probe_durations[str(runtime_path)] = 2700.0
        changed = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, changed["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            runtime_file = (
                db.query(EpisodeFile)
                .filter(EpisodeFile.file_path == str(runtime_path))
                .one()
            )
            assert runtime_file.duration_seconds == 2700.0
            assert runtime_file.potential_double is True
        finally:
            db.close()
        assert probe_calls.count(str(runtime_path)) == 2
        assert probe_calls.count(str(plain_path)) == 1

        updated = client.put(
            "/api/v1/settings/runtime_min_delta_minutes", json={"value": 60.0}
        )
        assert updated.status_code == 200, updated.text
        threshold_scan = client.post(
            f"/api/v1/libraries/{library['id']}/scan"
        ).json()
        assert _wait_scan(client, threshold_scan["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            runtime_file = (
                db.query(EpisodeFile)
                .filter(EpisodeFile.file_path == str(runtime_path))
                .one()
            )
            assert runtime_file.potential_double is False
            assert len(probe_calls) == 3, "threshold change should not require a probe"
        finally:
            db.close()
    finally:
        db = SessionLocal()
        try:
            row = db.get(Setting, "runtime_min_delta_minutes")
            if row:
                db.delete(row)
                db.commit()
            libraries = db.query(Library).filter(Library.id == library["id"]).all()
            for row in libraries:
                db.delete(row)
            db.commit()
        finally:
            db.close()


def _details(show_name, tmdb_id, episode_numbers, runtime=20):
    episodes = [
        {
            "season_number": 1,
            "episode_number": number,
            "id": 5000 + number,
            "name": f"Episode {number}",
            "runtime": runtime,
        }
        for number in episode_numbers
    ]
    return {
        "id": tmdb_id,
        "name": show_name,
        "seasons": [{"season_number": 1, "id": 4242, "episodes": episodes}],
        "episodes": episodes,
    }


def _delete_library(client, library_id):
    from database import SessionLocal
    from models import Setting

    client.delete(f"/api/v1/libraries/{library_id}")
    db = SessionLocal()
    try:
        for key in ("runtime_multiplier", "runtime_min_delta_minutes"):
            row = db.get(Setting, key)
            if row:
                db.delete(row)
        db.commit()
    finally:
        db.close()


def _flag_for_path(db, path):
    from models import EpisodeFile

    return (
        db.query(EpisodeFile).filter(EpisodeFile.file_path == str(path)).one()
    )


def test_failed_probe_clears_stale_double_flag(
    client, tmp_path, monkeypatch, probe_enabled
):
    from database import SessionLocal
    from models import EpisodeFile
    from services import library_scan

    show_name = _unique("FailedProbe")
    tmdb_id = 8_000_000 + int(uuid.uuid4().int % 1_000_000)
    root = tmp_path / "failed-probe-media"
    root.mkdir()
    media = root / f"{show_name}.S01E01.mkv"
    media.write_bytes(b"x" * 64)

    details = _details(show_name, tmdb_id, [1])
    monkeypatch.setattr(
        library_scan,
        "_lookup_tmdb",
        lambda title, year, season_numbers=None: (
            (tmdb_id, details) if show_name in title else (None, None)
        ),
    )

    probe_calls = []

    def good_probe(path):
        probe_calls.append(path)
        return {"format": {"duration": 2400.0}, "streams": []}

    monkeypatch.setattr(library_scan, "probe_file_info", good_probe)

    library = client.post("/api/v1/libraries", json={"name": _unique("FailedLib")}).json()
    client.post(f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)})
    try:
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"
        db = SessionLocal()
        try:
            assert _flag_for_path(db, media).potential_double is True
        finally:
            db.close()

        # Change the file, then make probing fail. No stale flag may survive.
        old_mtime = media.stat().st_mtime
        media.write_bytes(b"x" * 128)
        os.utime(media, (old_mtime + 10, old_mtime + 10))

        def failing_probe(path):
            probe_calls.append(path)
            raise RuntimeError("probe unavailable")

        monkeypatch.setattr(library_scan, "probe_file_info", failing_probe)
        retry = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, retry["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            episode_file = (
                db.query(EpisodeFile)
                .filter(EpisodeFile.file_path == str(media))
                .one()
            )
            assert episode_file.duration_seconds is None
            assert episode_file.last_probed_at is None
            assert episode_file.potential_double is False
        finally:
            db.close()
        assert len(probe_calls) == 2
    finally:
        _delete_library(client, library["id"])


def test_stop_during_probe_breaks_promptly(
    client, tmp_path, monkeypatch, probe_enabled
):
    from database import SessionLocal
    from models import ScanTask
    from services import library_scan

    show_name = _unique("StopProbe")
    tmdb_id = 8_000_000 + int(uuid.uuid4().int % 1_000_000)
    root = tmp_path / "stop-probe-media"
    root.mkdir()
    for number in (1, 2, 3):
        (root / f"{show_name}.S01E0{number}.mkv").write_bytes(b"x" * 64)

    details = _details(show_name, tmdb_id, [1, 2, 3])
    monkeypatch.setattr(
        library_scan,
        "_lookup_tmdb",
        lambda title, year, season_numbers=None: (
            (tmdb_id, details) if show_name in title else (None, None)
        ),
    )

    library = client.post("/api/v1/libraries", json={"name": _unique("StopLib")}).json()
    client.post(f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)})
    db = SessionLocal()
    try:
        task = ScanTask(scope="library", scope_id=library["id"], status="pending")
        db.add(task)
        db.commit()
        task_id = task.id
    finally:
        db.close()

    probe_calls = []
    probe_progress = []

    def cancel_on_first_probe(path):
        probe_calls.append(path)
        stop_db = SessionLocal()
        try:
            live_task = stop_db.get(ScanTask, task_id)
            probe_progress.append((live_task.current_file, live_task.heartbeat_at))
            live_task.status = "cancelled"
            stop_db.commit()
        finally:
            stop_db.close()
        return {"format": {"duration": 2400.0}, "streams": []}

    monkeypatch.setattr(library_scan, "probe_file_info", cancel_on_first_probe)

    try:
        db = SessionLocal()
        try:
            library_scan.run_library_scan(db, db.get(ScanTask, task_id))
        finally:
            db.close()

        progress = client.get(f"/api/v1/library-scans/{task_id}").json()
        assert progress["status"] == "cancelled"
        assert len(probe_calls) == 1, probe_calls
        assert probe_progress[0][0], "probe did not publish current_file"
        assert probe_progress[0][1] is not None, "probe did not refresh heartbeat"
    finally:
        db = SessionLocal()
        try:
            task = db.get(ScanTask, task_id)
            if task:
                db.delete(task)
                db.commit()
        finally:
            db.close()
        _delete_library(client, library["id"])


def test_override_precedence_recomputes_flag_on_rescan(
    client, tmp_path, monkeypatch, probe_enabled
):
    from database import SessionLocal
    from models import Season, Series
    from services import library_scan

    show_name = _unique("OverrideProbe")
    tmdb_id = 8_000_000 + int(uuid.uuid4().int % 1_000_000)
    root = tmp_path / "override-probe-media"
    root.mkdir()
    media = root / f"{show_name}.S01E01.mkv"
    media.write_bytes(b"x" * 64)

    details = _details(show_name, tmdb_id, [1])
    monkeypatch.setattr(
        library_scan,
        "_lookup_tmdb",
        lambda title, year, season_numbers=None: (
            (tmdb_id, details) if show_name in title else (None, None)
        ),
    )
    monkeypatch.setattr(
        library_scan,
        "probe_file_info",
        lambda path: {"format": {"duration": 2400.0}, "streams": []},
    )

    library = client.post("/api/v1/libraries", json={"name": _unique("OverrideLib")}).json()
    client.post(f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)})

    def rescan():
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"
        db = SessionLocal()
        try:
            return _flag_for_path(db, media).potential_double
        finally:
            db.close()

    try:
        assert rescan() is True

        db = SessionLocal()
        try:
            series = db.query(Series).filter(Series.title == show_name).one()
            show_id = series.id
            season_id = db.query(Season).filter(Season.series_id == show_id).one().id
        finally:
            db.close()

        assert client.put(
            "/api/v1/settings/runtime_multiplier", json={"value": 3.0}
        ).status_code == 200
        assert rescan() is False

        assert client.put(
            f"/api/v1/shows/{show_id}/runtime-threshold",
            json={"runtime_multiplier": 1.5},
        ).status_code == 200
        assert rescan() is True

        assert client.put(
            f"/api/v1/seasons/{season_id}/runtime-threshold",
            json={"runtime_multiplier": 4.0},
        ).status_code == 200
        assert rescan() is False

        assert client.put(
            f"/api/v1/seasons/{season_id}/runtime-threshold",
            json={"runtime_multiplier": None},
        ).status_code == 200
        assert rescan() is True

        assert client.put(
            f"/api/v1/shows/{show_id}/runtime-threshold",
            json={"runtime_multiplier": None},
        ).status_code == 200
        assert rescan() is False
    finally:
        _delete_library(client, library["id"])


def test_probing_is_opt_in_and_probe_endpoint_always_runs(client, tmp_path, monkeypatch):
    """A metadata scan skips probing unless probe_on_scan is set; /probe bypasses it."""
    from services import library_scan

    root = tmp_path / "opt-in-media"
    root.mkdir()
    (root / f"{_unique('OptIn')}.S01E01.mkv").write_bytes(b"x" * 64)

    library = client.post(
        "/api/v1/libraries", json={"name": _unique("OptInLib")}
    ).json()
    client.post(
        f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)}
    )

    calls = []
    monkeypatch.setattr(
        library_scan, "_probe_runtime_files", lambda *args, **kwargs: calls.append(args)
    )

    try:
        plain = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, plain["id"])["status"] == "completed"
        assert calls == [], "metadata scan must not probe when the setting is off"

        client.put("/api/v1/settings/probe_on_scan", json={"value": True})
        enabled = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, enabled["id"])["status"] == "completed"
        assert len(calls) == 1

        client.put("/api/v1/settings/probe_on_scan", json={"value": False})
        probe = client.post(f"/api/v1/libraries/{library['id']}/probe").json()
        assert _wait_scan(client, probe["id"])["status"] == "completed"
        assert len(calls) == 2, "the explicit probe endpoint works with the setting off"
        assert probe["probe_only"] is True
    finally:
        _delete_library(client, library["id"])


def test_consistent_runtime_sample_flags_episodes_without_tmdb_runtime(
    client, tmp_path, monkeypatch, probe_enabled
):
    """A tight season sample becomes the baseline for missing runtimes."""
    from database import SessionLocal
    from models import EpisodeFile, Series
    from services import library_scan

    show_name = _unique("SampleBaseline")
    tmdb_id = 8_000_000 + int(uuid.uuid4().int % 1_000_000)
    root = tmp_path / "sample-baseline-media"
    root.mkdir()
    durations = {1: 1380.0, 2: 2760.0, 3: 1380.0, 4: 1380.0, 5: 2760.0}
    for number in durations:
        (root / f"{show_name}.S01E0{number}.mkv").write_bytes(b"x" * 64)

    # TMDB knows only the first three lengths; episodes 4 and 5 must inherit
    # the 23-minute median instead of being skipped by the probe.
    details = _details(show_name, tmdb_id, [1, 2, 3], runtime=23)
    monkeypatch.setattr(
        library_scan,
        "_lookup_tmdb",
        lambda title, year, season_numbers=None: (
            (tmdb_id, details) if show_name in title else (None, None)
        ),
    )

    def fake_probe(path):
        number = int(os.path.basename(path).split("E0")[1].split(".")[0])
        return {"format": {"duration": durations[number]}, "streams": []}

    monkeypatch.setattr(library_scan, "probe_file_info", fake_probe)

    library = client.post("/api/v1/libraries", json={"name": _unique("SampleLib")}).json()
    client.post(f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)})
    try:
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            flags = {}
            for number in durations:
                row = (
                    db.query(EpisodeFile)
                    .filter(
                        EpisodeFile.file_path
                        == str(root / f"{show_name}.S01E0{number}.mkv")
                    )
                    .one()
                )
                assert row.duration_seconds == durations[number]
                flags[number] = row.potential_double
            show_id = db.query(Series).filter(Series.title == show_name).one().id
        finally:
            db.close()

        assert flags == {1: False, 2: True, 3: False, 4: False, 5: True}

        detail = client.get(f"/api/v1/shows/{show_id}").json()
        assert detail["seasons"][0]["runtime_baseline_minutes"] == 23.0
        assert detail["seasons"][0]["runtime_baseline_source"] == "tmdb"
    finally:
        _delete_library(client, library["id"])


def test_measured_file_lengths_beat_sparse_wrong_tmdb_runtimes(
    client, tmp_path, monkeypatch, probe_enabled
):
    """A season of matching two-episode files is flagged from its own sample."""
    from database import SessionLocal
    from models import EpisodeFile, Series
    from services import library_scan

    show_name = _unique("MeasuredBaseline")
    tmdb_id = 8_000_000 + int(uuid.uuid4().int % 1_000_000)
    root = tmp_path / "measured-baseline-media"
    root.mkdir()
    files = [
        f"{show_name}.S01E01-E02.mkv",
        f"{show_name}.S01E03-E04.mkv",
        f"{show_name}.S01E05-E06.mkv",
        f"{show_name}.S01E07-E08.mkv",
    ]
    for name in files:
        (root / name).write_bytes(b"x" * 64)

    # TMDB has runtimes for only three episodes and they are wrong (28 min);
    # the files themselves agree on 23.7 min for two episodes.
    details = _details(show_name, tmdb_id, [1, 2, 3], runtime=28)
    monkeypatch.setattr(
        library_scan,
        "_lookup_tmdb",
        lambda title, year, season_numbers=None: (
            (tmdb_id, details) if show_name in title else (None, None)
        ),
    )
    monkeypatch.setattr(
        library_scan,
        "probe_file_info",
        lambda path: {"format": {"duration": 1420.0}, "streams": []},
    )

    library = client.post("/api/v1/libraries", json={"name": _unique("MeasuredLib")}).json()
    client.post(f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)})
    try:
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            flags = [
                _flag_for_path(db, root / name).potential_double for name in files
            ]
            show_id = db.query(Series).filter(Series.title == show_name).one().id
        finally:
            db.close()

        assert flags == [True, True, True, True]
        season = client.get(f"/api/v1/shows/{show_id}").json()["seasons"][0]
        assert season["runtime_baseline_minutes"] == pytest.approx(1420.0 / 120.0)
        assert season["runtime_baseline_source"] == "measured"
    finally:
        _delete_library(client, library["id"])


def test_two_episode_filename_flags_without_any_runtime(
    client, tmp_path, monkeypatch, probe_enabled
):
    """A SxxEyy-Ezz filename is enough on its own to need review."""
    from database import SessionLocal
    from models import EpisodeFile
    from services import library_scan

    # No TMDB key in these tests, so there is no runtime to compare against.
    show_name = _unique("NameFlag")
    root = tmp_path / "name-flag-media"
    root.mkdir()
    dual = root / f"{show_name}.S02E01-E02.mkv"
    single = root / f"{show_name}.S02E03.mkv"
    dual.write_bytes(b"x" * 64)
    single.write_bytes(b"x" * 64)
    monkeypatch.setattr(
        library_scan,
        "probe_file_info",
        lambda path: {"format": {"duration": 1420.0}, "streams": []},
    )

    library = client.post("/api/v1/libraries", json={"name": _unique("NameFlagLib")}).json()
    client.post(f"/api/v1/libraries/{library['id']}/roots", json={"path": str(root)})
    try:
        task = client.post(f"/api/v1/libraries/{library['id']}/scan").json()
        assert _wait_scan(client, task["id"])["status"] == "completed"

        db = SessionLocal()
        try:
            dual_row = db.query(EpisodeFile).filter(EpisodeFile.file_path == str(dual)).one()
            single_row = (
                db.query(EpisodeFile).filter(EpisodeFile.file_path == str(single)).one()
            )
            assert dual_row.duration_seconds == 1420.0
            assert dual_row.potential_double is True
            assert single_row.potential_double is False
        finally:
            db.close()
    finally:
        _delete_library(client, library["id"])
