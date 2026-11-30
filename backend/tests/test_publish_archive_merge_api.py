"""Post-split publishing: output placement, the archive, and merge-then-resplit."""
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from test_api_flow import (
    _find_awaiting_job,
    _make_media,
    _register_folder,
    _start_scan,
    _wait_for_job,
    _wait_for_scan,
    client,  # noqa: F401  (pytest fixture)
)
from services.detector import probe_duration


def _set_setting(client, key, value):
    resp = client.put(f"/api/v1/settings/{key}", json={"value": value})
    assert resp.status_code == 200, resp.text


def _approve(client, job_id, point=2.0):
    resp = client.post(
        f"/api/v1/queue/{job_id}/approve", json={"selected_time": point}
    )
    assert resp.status_code == 200, resp.text
    finished = _wait_for_job(client, job_id)
    assert finished["status"] == "completed", finished
    return finished


def _dual_media(tmp_path, name):
    media = _make_media(tmp_path, name)
    _register_folder(client=client, media_dir=media.parent)
    _wait_for_scan(client, _start_scan(client))
    job = _find_awaiting_job(client, str(media))
    assert job is not None, "no awaiting_review job was created"
    return media, job


def _split_media(client, tmp_path, prefix="PublishShow"):
    title = f"{prefix}{uuid.uuid4().hex[:8]}"
    media = _make_media(tmp_path, f"{title}.S01E01E02.mkv")
    _register_folder(client, media.parent)
    _wait_for_scan(client, _start_scan(client))
    job = _find_awaiting_job(client, str(media))
    assert job is not None, "no awaiting_review job was created"
    finished = _approve(client, job["id"])
    return media, job, finished, title


def test_split_writes_beside_source_and_archives_original(client, tmp_path):
    media, _job, finished, title = _split_media(client, tmp_path, "ArchiveShow")

    assert (media.parent / f"{title}.S01E01.mkv").exists()
    assert (media.parent / f"{title}.S01E02.mkv").exists()
    assert not media.exists(), "the pre-split original should leave the library folder"

    archive_dir = media.parent / ".splitarr-archive"
    assert archive_dir.is_dir()
    assert [path.name for path in archive_dir.iterdir()] == [media.name]
    assert "archived" in (finished["publish_status"] or "")

    rows = client.get("/api/v1/archive").json()
    row = next(item for item in rows if item["original_path"] == str(media))
    assert row["exists"] is True
    assert row["split_job_id"] == _job["id"]


def test_output_folder_mode_keeps_outputs_out_of_the_library(client, tmp_path):
    target = tmp_path / "split-output"
    _set_setting(client, "output_mode", "folder")
    _set_setting(client, "output_folder", str(target))
    try:
        media, _job, _finished, title = _split_media(client, tmp_path, "FolderMode")
        assert (target / f"{title}.S01E01.mkv").exists()
        assert not (media.parent / f"{title}.S01E01.mkv").exists()
        # The original is still archived beside its source.
        assert not media.exists()
        assert (media.parent / ".splitarr-archive" / media.name).exists()
    finally:
        _set_setting(client, "output_mode", "source")
        _set_setting(client, "output_folder", "")


def test_archive_folder_setting_places_and_purges_originals(client, tmp_path):
    archive_dir = tmp_path / "central-archive"
    _set_setting(client, "archive_folder", str(archive_dir))
    try:
        media, _job, _finished, _title = _split_media(client, tmp_path, "CentralArc")
        assert (archive_dir / media.name).exists()
        assert not media.exists()

        from database import SessionLocal
        from models import ArchivedFile

        old_path = archive_dir / "OldShow.S01E01E02.mkv"
        old_path.write_bytes(b"old")
        fresh_path = archive_dir / "NewShow.S01E01E02.mkv"
        fresh_path.write_bytes(b"new")
        with SessionLocal() as db:
            db.add(
                ArchivedFile(
                    original_path="/media/OldShow.S01E01E02.mkv",
                    archive_path=str(old_path),
                    archived_at=datetime.utcnow() - timedelta(days=8),
                )
            )
            db.add(
                ArchivedFile(
                    original_path="/media/NewShow.S01E01E02.mkv",
                    archive_path=str(fresh_path),
                    archived_at=datetime.utcnow(),
                )
            )
            db.commit()

        resp = client.post("/api/v1/archive/purge")
        assert resp.status_code == 200, resp.text
        assert resp.json()["deleted"] >= 1
        assert not old_path.exists(), "a file past the 7-day window is purged"
        assert fresh_path.exists(), "a recent archive file is kept"
    finally:
        _set_setting(client, "archive_folder", "")


def test_merge_restores_the_original_and_queues_a_new_review(client, tmp_path):
    media, job, _finished, title = _split_media(client, tmp_path, "MergeShow")
    assert not media.exists(), "the original starts out archived"

    resp = client.post(f"/api/v1/queue/{job['id']}/merge")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["parent_job_id"] == job["id"]

    merge_job = _wait_for_job(client, body["job_id"])
    assert merge_job["status"] == "completed", merge_job["error_message"]
    assert merge_job["error_message"] is None
    assert merge_job["kind"] == "merge"

    # The archived original comes back untouched; the parts move aside.
    assert media.exists()
    assert abs(probe_duration(str(media)) - 4.0) <= 0.5
    assert not (media.parent / f"{title}.S01E01.mkv").exists()
    assert not (media.parent / f"{title}.S01E02.mkv").exists()

    parent = client.get(f"/api/v1/queue/{job['id']}").json()
    assert parent["status"] == "completed" or parent["status"] == "merged"

    new_job = _find_awaiting_job(client, str(media))
    assert new_job is not None, "merge should queue a job for a new split point"
    assert new_job["source_path"] == str(media)
    assert new_job["selected_point"] == 2.0

    # Re-splitting the merged file is the normal approve path.
    again = _approve(client, new_job["id"], point=2.5)
    assert again["status"] == "completed", again
    outputs = client.get(f"/api/v1/queue/{new_job['id']}/outputs").json()
    assert [round(row["duration_seconds"], 3) for row in outputs] == [2.5, 1.5]
    assert all((media.parent / Path(row["final_path"]).name).exists() for row in outputs)


def test_merge_joins_parts_when_no_archive_remains(client, tmp_path):
    """With the archived original gone, the two parts are concatenated."""
    # Dense keyframes so both stream-copied parts are readable media.
    from test_resplit_api import _make_resplit_media

    title = f"ConcatMerge{uuid.uuid4().hex[:8]}"
    media = _make_resplit_media(tmp_path, f"{title}.S01E01E02.mkv")
    _register_folder(client, media.parent)
    _wait_for_scan(client, _start_scan(client))
    job = _find_awaiting_job(client, str(media))
    assert job is not None

    _set_setting(client, "archive_original", False)
    try:
        _approve(client, job["id"], point=2.0)
    finally:
        _set_setting(client, "archive_original", True)
    assert media.exists(), "archive_original=false keeps the original in place"

    # Simulate the original being deleted after the split.
    media.unlink()

    resp = client.post(f"/api/v1/queue/{job['id']}/merge")
    assert resp.status_code == 200, resp.text
    merge_job = _wait_for_job(client, resp.json()["job_id"])
    assert merge_job["status"] == "completed", merge_job["error_message"]
    assert media.exists()
    assert abs(probe_duration(str(media)) - 4.0) <= 0.5
    assert "joined" in (merge_job["publish_status"] or "")


def test_merge_rejects_an_original_that_is_still_present(client, tmp_path):
    _set_setting(client, "archive_original", False)
    try:
        media, job, _finished, _title = _split_media(client, tmp_path, "StillHere")
    finally:
        _set_setting(client, "archive_original", True)
    assert media.exists()

    resp = client.post(f"/api/v1/queue/{job['id']}/merge")
    assert resp.status_code == 400, resp.text
    assert "still in place" in resp.json()["detail"]
