"""
Targeted tests for resplit-via-concat reconstruction.

Media is generated with a keyframe every second so stream-copy cuts stay
accurate. Fixtures and helpers come from test_api_flow.
"""
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

import conftest
from database import SessionLocal
from models import MediaFile, SplitJob
from services.detector import probe_duration
from services import splitter
from test_api_flow import (
    OUTPUT_DIR,
    _find_awaiting_job,
    _register_folder,
    _start_scan,
    _wait_for_job,
    _wait_for_scan,
    client,
)


def _make_resplit_media(tmp_path, name):
    """Create a 4s MKV with keyframes at 1s boundaries for lossless cuts."""
    media_dir = tmp_path / "media"
    media_dir.mkdir(exist_ok=True)
    path = media_dir / name
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "nullsrc=s=64x64:r=30:d=4",
            "-c:v", "libvpx-vp9", "-row-mt", "1", "-g", "30", "-t", "4",
            str(path),
        ],
        check=True,
    )
    return path


def _completed_parent(client, tmp_path):
    """Scan and approve a fresh dual-episode file at the 2s midpoint."""
    title = f"Resplit{uuid.uuid4().hex[:8]}"
    media = _make_resplit_media(tmp_path, f"{title}.S01E01E02.mkv")
    _register_folder(client, media.parent)
    scan_id = _start_scan(client)
    _wait_for_scan(client, scan_id)

    job = _find_awaiting_job(client, str(media))
    assert job is not None, "no awaiting_review job was created"

    resp = client.post(f"/api/v1/queue/{job['id']}/approve", json={"selected_time": 2.0})
    assert resp.status_code == 200, resp.text
    finished = _wait_for_job(client, job["id"])
    assert finished["status"] == "completed", finished
    return job["id"], media, title


def _children(parent_id):
    with SessionLocal() as db:
        return [
            row.id
            for row in db.query(SplitJob)
            .filter(SplitJob.parent_job_id == parent_id)
            .order_by(SplitJob.id)
            .all()
        ]


def _media_snapshot(job_id):
    with SessionLocal() as db:
        rows = (
            db.query(MediaFile)
            .filter(MediaFile.split_job_id == job_id)
            .order_by(MediaFile.id)
            .all()
        )
        return {
            "ids": [row.id for row in rows],
            "paths": [row.final_path for row in rows],
            "durations": [row.duration_seconds for row in rows],
            "bytes": [Path(row.final_path).read_bytes() for row in rows],
        }


def _assert_paths_exist(paths):
    assert all(path and Path(path).exists() for path in paths), paths


def test_resplit_p1_after_p0_rebuilds_durations_and_keeps_parent(client, tmp_path):
    parent_id, _media, title = _completed_parent(client, tmp_path)
    parent_before = _media_snapshot(parent_id)

    resp = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": 3.0})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "processing"
    assert body["parent_job_id"] == parent_id
    assert body["selected_point"] == 3.0
    child_id = body["job_id"]

    child = _wait_for_job(client, child_id)
    assert child["status"] == "completed", child
    assert child["parent_job_id"] == parent_id
    assert child["selected_point"] == 3.0
    assert child["error_message"] is None

    part1 = Path(OUTPUT_DIR) / f"{title}.S01E01.mkv"
    part2 = Path(OUTPUT_DIR) / f"{title}.S01E02.mkv"
    assert part1.exists() and part2.exists()
    assert abs(probe_duration(str(part1)) - 3.0) <= 0.5
    assert abs(probe_duration(str(part2)) - 1.0) <= 0.5

    with SessionLocal() as db:
        parent = db.get(SplitJob, parent_id)
        assert parent is not None
        assert parent.status == "completed"
        assert parent.selected_point == 2.0
        parent_rows = (
            db.query(MediaFile)
            .filter(MediaFile.split_job_id == parent_id)
            .order_by(MediaFile.id)
            .all()
        )
        assert [row.id for row in parent_rows] == parent_before["ids"]
        assert [row.final_path for row in parent_rows] == parent_before["paths"]
        child_rows = (
            db.query(MediaFile)
            .filter(MediaFile.split_job_id == child_id)
            .order_by(MediaFile.id)
            .all()
        )
        assert len(child_rows) == 2
        assert [row.final_path for row in child_rows] == parent_before["paths"]
        assert abs(child_rows[0].duration_seconds - 3.0) <= 0.5
        assert abs(child_rows[1].duration_seconds - 1.0) <= 0.5

    # A second resplit of the same parent is rejected; no duplicate child.
    again = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": 2.5})
    assert again.status_code == 400, again.text
    assert _children(parent_id) == [child_id]


def test_resplit_p1_before_p0_rebuilds_durations(client, tmp_path):
    parent_id, _media, title = _completed_parent(client, tmp_path)

    resp = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": 1.0})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    child_id = body["job_id"]
    assert body["parent_job_id"] == parent_id

    child = _wait_for_job(client, child_id)
    assert child["status"] == "completed", child
    assert child["selected_point"] == 1.0

    part1 = Path(OUTPUT_DIR) / f"{title}.S01E01.mkv"
    part2 = Path(OUTPUT_DIR) / f"{title}.S01E02.mkv"
    assert abs(probe_duration(str(part1)) - 1.0) <= 0.5
    assert abs(probe_duration(str(part2)) - 3.0) <= 0.5

    with SessionLocal() as db:
        assert db.get(SplitJob, parent_id).status == "completed"
        child_rows = (
            db.query(MediaFile)
            .filter(MediaFile.split_job_id == child_id)
            .order_by(MediaFile.id)
            .all()
        )
        assert len(child_rows) == 2
        assert abs(child_rows[0].duration_seconds - 1.0) <= 0.5
        assert abs(child_rows[1].duration_seconds - 3.0) <= 0.5


@pytest.mark.parametrize("point", [0, -1, 3.5])
def test_resplit_rejects_invalid_boundaries(client, tmp_path, point):
    parent_id, _media, _title = _completed_parent(client, tmp_path)

    resp = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": point})
    assert resp.status_code == 400, resp.text
    assert _children(parent_id) == []


def test_resplit_rejects_non_completed_parent(client, tmp_path):
    media = _make_resplit_media(tmp_path, f"Pending{uuid.uuid4().hex[:8]}.S01E01E02.mkv")
    _register_folder(client, media.parent)
    scan_id = _start_scan(client)
    _wait_for_scan(client, scan_id)
    job = _find_awaiting_job(client, str(media))
    assert job is not None

    resp = client.post(f"/api/v1/queue/{job['id']}/resplit", json={"selected_point": 2.0})
    assert resp.status_code == 400, resp.text
    assert _children(job["id"]) == []


def test_resplit_rejects_movie_filename(client, tmp_path):
    parent_id, media, _title = _completed_parent(client, tmp_path)
    movie = media.parent / "Movie.2024.mkv"
    shutil.copy2(media, movie)

    with SessionLocal() as db:
        parent = db.get(SplitJob, parent_id)
        original = (parent.original_filename, parent.source_path)
        parent.original_filename = "Movie.2024.mkv"
        parent.source_path = str(movie)
        db.commit()

    try:
        resp = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": 3.0})
        assert resp.status_code == 400, resp.text
        assert _children(parent_id) == []
    finally:
        with SessionLocal() as db:
            parent = db.get(SplitJob, parent_id)
            parent.original_filename, parent.source_path = original
            db.commit()


def test_resplit_uses_concat_demuxer_with_stream_copy(client, tmp_path, monkeypatch):
    parent_id, _media, _title = _completed_parent(client, tmp_path)
    real_run = splitter.subprocess.run
    commands = []
    concat_lists = []

    def tracking_run(cmd, *args, **kwargs):
        cmd = [str(arg) for arg in cmd]
        commands.append(cmd)
        if "-f" in cmd and "concat" in cmd:
            list_index = cmd.index("-i") + 1
            with open(cmd[list_index], encoding="utf-8") as handle:
                concat_lists.append(handle.read())
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(splitter.subprocess, "run", tracking_run)

    resp = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": 3.0})
    assert resp.status_code == 200, resp.text
    child_id = resp.json()["job_id"]
    child = _wait_for_job(client, child_id)
    assert child["status"] == "completed", child

    concat_commands = [cmd for cmd in commands if "-f" in cmd and "concat" in cmd]
    assert concat_commands, commands
    assert all("-c" in cmd and "copy" in cmd for cmd in concat_commands)
    assert all("-f" in cmd and "-safe" in cmd and "0" in cmd for cmd in concat_commands)
    assert concat_lists and all("file '" in text for text in concat_lists)


def test_resplit_concat_failure_restores_parent_outputs(client, tmp_path, monkeypatch):
    parent_id, _media, _title = _completed_parent(client, tmp_path)
    before = _media_snapshot(parent_id)
    _assert_paths_exist(before["paths"])

    def fail_concat(*_args, **_kwargs):
        raise RuntimeError("forced concat failure")

    monkeypatch.setattr(splitter, "_concat_stream_copy", fail_concat)

    resp = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": 3.0})
    assert resp.status_code == 200, resp.text
    child_id = resp.json()["job_id"]

    child = _wait_for_job(client, child_id)
    assert child["status"] == "failed", child
    assert "forced concat failure" in child["error_message"]

    after = _media_snapshot(parent_id)
    assert after == before
    with SessionLocal() as db:
        assert db.get(SplitJob, parent_id).status == "completed"
        assert (
            db.query(MediaFile).filter(MediaFile.split_job_id == child_id).count() == 0
        )
    assert not list(Path(OUTPUT_DIR).glob(f".resplit_{child_id}_*"))


def test_resplit_duration_failure_restores_parent_outputs(client, tmp_path, monkeypatch):
    parent_id, _media, _title = _completed_parent(client, tmp_path)
    before = _media_snapshot(parent_id)

    real_probe = splitter.probe_duration

    def bad_probe(path):
        value = real_probe(path)
        if ".resplit_" in os.path.basename(str(path)):
            return 99.0
        return value

    monkeypatch.setattr(splitter, "probe_duration", bad_probe)

    resp = client.post(f"/api/v1/queue/{parent_id}/resplit", json={"selected_point": 3.0})
    assert resp.status_code == 200, resp.text
    child_id = resp.json()["job_id"]

    child = _wait_for_job(client, child_id)
    assert child["status"] == "failed", child
    assert "differs" in child["error_message"]

    assert _media_snapshot(parent_id) == before
    with SessionLocal() as db:
        assert db.get(SplitJob, parent_id).status == "completed"
        assert (
            db.query(MediaFile).filter(MediaFile.split_job_id == child_id).count() == 0
        )
    assert not list(Path(OUTPUT_DIR).glob(f".resplit_{child_id}_*"))
