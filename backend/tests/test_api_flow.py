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

    out = Path(OUTPUT_DIR)
    names = sorted(p.name for p in out.iterdir())
    assert "UniqueShow.S03E05.mkv" in names, names
    assert "UniqueShow.S03E06.mkv" in names, names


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

        out = Path(OUTPUT_DIR)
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
