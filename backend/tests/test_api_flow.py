"""
API smoke tests for the queue -> analyze -> approve -> split flow.

conftest.py pins DATA_DIR / OUTPUT_DIR and imports `main` once for the whole
session, so every test shares a single app + SQLite engine. Each test creates
its own media file under a unique watched-folder path, so there are no ID
collisions between tests.

Media is generated with ffmpeg (present in the test container) so the real
split pipeline runs end-to-end. Media filenames use proper dual-episode
naming so the scanner creates a review job for them.
"""
import time
from pathlib import Path

import pytest


# Shared app + engine, set up by conftest.py (pins DATA_DIR / OUTPUT_DIR and
# imports main exactly once for the session).
import conftest

APP = conftest.APP
OUTPUT_DIR = conftest.OUTPUT_DIR


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    with TestClient(APP) as c:
        yield c


def _make_media(tmp_path, name):
    """Create a small real MKV (4s) with ffmpeg under a fresh watched folder."""
    media_dir = tmp_path / "media"
    media_dir.mkdir(exist_ok=True)
    path = media_dir / name
    import subprocess

    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "nullsrc=s=64x64:r=30:d=4",
            "-c:v", "libvpx-vp9", "-row-mt", "1", "-t", "4",
            str(path),
        ],
        check=True,
    )
    return path


def _register_folder(client, media_dir):
    resp = client.post(
        "/api/v1/folders",
        json={"path": str(media_dir), "recursive": True, "enabled": True},
    )
    assert resp.status_code == 200, resp.text
    return resp


def _start_scan(client):
    resp = client.post("/api/v1/queue/scan")
    assert resp.status_code == 200, resp.text
    return resp.json()["scan_id"]


def _wait_for_scan(client, scan_id, timeout=30.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get(f"/api/v1/queue/scans/{scan_id}").json()
        if body["status"] != "running":
            return body
        time.sleep(0.1)
    raise TimeoutError(f"Scan {scan_id} did not finish within {timeout}s")


def _find_awaiting_job(client, source_path):
    jobs = client.get("/api/v1/queue").json()
    for job in jobs:
        if job["source_path"] == source_path and job["status"] == "awaiting_review":
            return job
    return None


def _wait_for_job(client, job_id, timeout=30.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/v1/queue/{job_id}").json()
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.1)
    raise TimeoutError(f"Job {job_id} did not finish within {timeout}s")


def test_scan_creates_awaiting_review_job(client, tmp_path):
    media = _make_media(tmp_path, "ScanShow.S01E01E02.mkv")
    _register_folder(client, media.parent)
    scan_id = _start_scan(client)
    progress = _wait_for_scan(client, scan_id)

    assert progress["status"] == "completed", progress
    assert progress["processed_files"] >= 1

    job = _find_awaiting_job(client, str(media))
    assert job is not None, "no awaiting_review job was created for the media file"
    assert job["expected_episodes"] == 2
    assert job["created_at"] is not None  # datetime serializes now, not a 500


def test_approve_runs_split_and_writes_outputs(client, tmp_path):
    media = _make_media(tmp_path, "UniqueShow.S03E05E06.mkv")
    _register_folder(client, media.parent)
    scan_id = _start_scan(client)
    _wait_for_scan(client, scan_id)

    job = _find_awaiting_job(client, str(media))
    assert job is not None, "no awaiting_review job was created"

    resp = client.post(f"/api/v1/queue/{job['id']}/approve", json={"selected_time": 2.0})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "processing"

    finished = _wait_for_job(client, job["id"])
    assert finished["status"] == "completed", finished
    assert finished["error_message"] is None

    # Default output mode writes beside the source, so the library folder
    # Plex watches is the one that changes.
    out = media.parent
    names = sorted(p.name for p in out.iterdir())
    assert "UniqueShow.S03E05.mkv" in names, names
    assert "UniqueShow.S03E06.mkv" in names, names

    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, SplitJob

    with SessionLocal() as db:
        split_job = db.get(SplitJob, job["id"])
        series_id = None
        if split_job and split_job.episode_file_id:
            episode_file = db.get(EpisodeFile, split_job.episode_file_id)
            if episode_file and episode_file.episode_id:
                episode = db.get(Episode, episode_file.episode_id)
                if episode and episode.season_id:
                    season = db.get(Season, episode.season_id)
                    if season:
                        series_id = season.series_id

    if series_id is not None:
        profile = client.get(f"/api/v1/shows/{series_id}/profile")
        assert profile.status_code == 200, profile.text
        assert any(
            row["split_job_id"] == job["id"] for row in profile.json()["history"]
        ), profile.json()


def test_approve_rejects_out_of_range_point(client, tmp_path):
    media = _make_media(tmp_path, "RejectShow.S01E01E02.mkv")
    _register_folder(client, media.parent)
    scan_id = _start_scan(client)
    _wait_for_scan(client, scan_id)

    job = _find_awaiting_job(client, str(media))
    assert job is not None, "no awaiting_review job was created"

    resp = client.post(f"/api/v1/queue/{job['id']}/approve", json={"selected_time": 99999})
    assert resp.status_code == 400
    assert "outside the media duration" in resp.json()["detail"]

    # A rejected approval must not start a split: the job stays reviewable.
    job_after = client.get(f"/api/v1/queue/{job['id']}").json()
    assert job_after["status"] == "awaiting_review"


def _set_setting(client, key, value):
    resp = client.put(f"/api/v1/settings/{key}", json={"value": value})
    assert resp.status_code == 200, resp.text


def test_probe_on_scan_records_duration_for_single_episode(client, tmp_path):
    media = _make_media(tmp_path, "SingleEp.S01E03.mkv")
    _set_setting(client, "probe_on_scan", True)
    try:
        _register_folder(client, media.parent)
        scan_id = _start_scan(client)
        _wait_for_scan(client, scan_id)

        from database import SessionLocal
        from models import EpisodeFile, SplitJob

        db = SessionLocal()
        try:
            ep_file = db.query(EpisodeFile).filter(EpisodeFile.file_path == str(media)).one()
            assert ep_file.duration_seconds and ep_file.duration_seconds > 0, \
                "probe_on_scan should record the duration of single-episode files"
            # A single-episode file must NOT get a split job.
            assert db.query(SplitJob).filter(SplitJob.source_path == str(media)).count() == 0
        finally:
            db.close()
    finally:
        _set_setting(client, "probe_on_scan", False)


def test_auto_split_skips_review_and_completes(client, tmp_path):
    media = _make_media(tmp_path, "AutoShow.S02E07E08.mkv")
    _set_setting(client, "auto_split", True)
    try:
        _register_folder(client, media.parent)
        scan_id = _start_scan(client)
        _wait_for_scan(client, scan_id)

        jobs = client.get("/api/v1/queue").json()
        job = next((j for j in jobs if j["source_path"] == str(media)), None)
        assert job is not None, "no job created for the dual-episode file"

        # auto_split must skip review and complete the split on its own.
        finished = _wait_for_job(client, job["id"])
        assert finished["status"] == "completed", finished
        assert finished["error_message"] is None
        assert finished["selected_point"] is not None
        # The 4s clip's black-frame candidate sits at the midpoint (~2s).
        assert 1.0 <= finished["selected_point"] <= 3.0

        out = media.parent
        names = sorted(p.name for p in out.iterdir())
        assert "AutoShow.S02E07.mkv" in names, names
        assert "AutoShow.S02E08.mkv" in names, names
    finally:
        _set_setting(client, "auto_split", False)


def test_frames_endpoint_serves_review_strip(client, tmp_path):
    media = _make_media(tmp_path, "FrameShow.S05E11E12.mkv")
    _register_folder(client, media.parent)
    scan_id = _start_scan(client)
    _wait_for_scan(client, scan_id)

    job = _find_awaiting_job(client, str(media))
    assert job is not None, "no awaiting_review job was created"

    # The review endpoint returns a strip of frames around the candidate point.
    frames = client.get(f"/api/v1/queue/{job['id']}/frames").json()
    assert isinstance(frames, list) and len(frames) >= 1, frames
    for frame in frames:
        assert frame["url"].startswith("/api/v1/frames/")
        assert frame["timestamp"] >= 0

    # Fetch the first frame image directly.
    token = frames[0]["url"].rsplit("/", 1)[-1]
    resp = client.get(f"/api/v1/frames/{token}")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("image/")

    # A token that never existed must 404 (and path tricks are rejected).
    assert client.get("/api/v1/frames/job999_99.jpg").status_code == 404


@pytest.fixture()
def analysis_job(tmp_path):
    """Create a linked dual-episode job for deterministic gate tests."""
    import uuid

    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series, SplitJob

    db = SessionLocal()
    series_id = None
    try:
        title = f"GateShow-{uuid.uuid4().hex[:8]}"
        series = Series(title=title)
        db.add(series)
        db.flush()
        series_id = series.id

        season = Season(series_id=series.id, season_number=1)
        db.add(season)
        db.flush()

        episode = Episode(
            season_id=season.id,
            episode_number=1,
            title="Gate Pilot",
            runtime_minutes=20,
        )
        db.add(episode)
        db.flush()

        file_path = str(tmp_path / f"{title}.S01E01E02.mkv")
        episode_file = EpisodeFile(
            episode_id=episode.id,
            file_path=file_path,
            file_size=4096,
            duration_seconds=4.0,
            potential_double=True,
        )
        db.add(episode_file)
        db.flush()

        job = SplitJob(
            source_path=file_path,
            original_filename=file_path.rsplit("/", 1)[-1],
            episode_file_id=episode_file.id,
            status="pending",
            expected_episodes=2,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        yield {"job_id": job.id, "series_id": series.id}
    finally:
        db.close()

    cleanup = SessionLocal()
    try:
        if series_id is not None:
            series = cleanup.get(Series, series_id)
            if series is not None:
                cleanup.delete(series)
                cleanup.commit()
    finally:
        cleanup.close()


def _set_show_mode(client, series_id, auto_split_enabled, preference):
    response = client.put(
        f"/api/v1/shows/{series_id}/profile",
        json={
            "auto_split_enabled": auto_split_enabled,
            "preference": preference,
        },
    )
    assert response.status_code == 200, response.text


def _show_profile_count(series_id):
    from database import SessionLocal
    from models import ShowProfile

    with SessionLocal() as db:
        return db.query(ShowProfile).filter(ShowProfile.series_id == series_id).count()


def _patch_analysis(monkeypatch):
    from services import scanner

    class FakeThread:
        def __init__(self, target=None, daemon=None):
            self.target = target
            self.daemon = daemon

        def start(self):
            return None

    class FakeThreading:
        Thread = FakeThread

    monkeypatch.setattr(
        scanner, "probe_file_info", lambda _path: {"format": {"duration": "4.0"}}
    )
    monkeypatch.setattr(
        scanner,
        "detect_split_points",
        lambda _path, _duration: {"method": "test", "points": [2.0]},
    )
    monkeypatch.setattr(scanner, "run_split", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(scanner, "threading", FakeThreading)
    return scanner


def _run_analysis(monkeypatch, job_id):
    from database import SessionLocal
    from models import SplitJob

    scanner = _patch_analysis(monkeypatch)
    with SessionLocal() as db:
        job = db.get(SplitJob, job_id)
        assert job is not None
        scanner.run_analysis(job, db)
        db.refresh(job)
        return {
            "status": job.status,
            "selected_point": job.selected_point,
            "error_message": job.error_message,
        }


def test_auto_split_always_overrides_global_false(
    client, monkeypatch, analysis_job
):
    _set_setting(client, "auto_split", False)
    try:
        _set_show_mode(
            client, analysis_job["series_id"], 1, "split_always"
        )
        result = _run_analysis(monkeypatch, analysis_job["job_id"])
    finally:
        _set_setting(client, "auto_split", False)

    assert result["error_message"] is None
    assert result["status"] == "processing"
    assert result["selected_point"] == 2.0


def test_auto_split_never_overrides_global_true(client, monkeypatch, analysis_job):
    _set_setting(client, "auto_split", True)
    try:
        _set_show_mode(client, analysis_job["series_id"], -1, "split_never")
        result = _run_analysis(monkeypatch, analysis_job["job_id"])
    finally:
        _set_setting(client, "auto_split", False)

    assert result["error_message"] is None
    assert result["status"] == "awaiting_review"
    assert result["selected_point"] is None


@pytest.mark.parametrize(
    ("global_value", "expected_status", "expected_point"),
    [
        (True, "processing", 2.0),
        (False, "awaiting_review", None),
    ],
)
def test_auto_split_global_mode_defers_to_global_setting(
    client, monkeypatch, analysis_job, global_value, expected_status, expected_point
):
    series_id = analysis_job["series_id"]
    _set_setting(client, "auto_split", global_value)
    try:
        _set_show_mode(client, series_id, 0, "review_first")
        result = _run_analysis(monkeypatch, analysis_job["job_id"])
    finally:
        _set_setting(client, "auto_split", False)

    assert result["error_message"] is None
    assert result["status"] == expected_status
    assert result["selected_point"] == expected_point
    assert _show_profile_count(series_id) == 1


@pytest.mark.parametrize(
    ("global_value", "expected_status", "expected_point"),
    [
        (True, "processing", 2.0),
        (False, "awaiting_review", None),
    ],
)
def test_auto_split_without_profile_falls_back_to_global(
    client, monkeypatch, analysis_job, global_value, expected_status, expected_point
):
    series_id = analysis_job["series_id"]
    _set_setting(client, "auto_split", global_value)
    try:
        result = _run_analysis(monkeypatch, analysis_job["job_id"])
    finally:
        _set_setting(client, "auto_split", False)

    assert result["error_message"] is None
    assert result["status"] == expected_status
    assert result["selected_point"] == expected_point
    assert _show_profile_count(series_id) == 0
