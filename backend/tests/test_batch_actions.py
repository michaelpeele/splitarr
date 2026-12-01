"""Batch review actions share the single-file code paths."""
import uuid

import pytest
from fastapi.testclient import TestClient

import conftest

APP = conftest.APP


@pytest.fixture()
def client():
    with TestClient(APP) as test_client:
        yield test_client


@pytest.fixture()
def batch_fixture(tmp_path):
    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series

    title = f"BatchShow-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        series = Series(title=title)
        db.add(series)
        db.flush()
        season = Season(series_id=series.id, season_number=1)
        db.add(season)
        db.flush()

        episodes = {}
        for number, filename in (
            (1, f"{title}.S01E01E02.mkv"),
            (3, f"{title}.S01E03E04.mkv"),
            (5, f"{title}.S01E05.mkv"),
        ):
            episode = Episode(season_id=season.id, episode_number=number)
            db.add(episode)
            db.flush()
            path = tmp_path / filename
            path.write_bytes(b"stub")
            episode_file = EpisodeFile(
                episode_id=episode.id,
                file_path=str(path),
                file_size=4,
                duration_seconds=1420.0,
                potential_double=number != 5,
            )
            db.add(episode_file)
            db.flush()
            episodes[number] = {
                "episode_id": episode.id,
                "file_id": episode_file.id,
                "path": str(path),
            }
        db.commit()
        ids = {
            "show_id": series.id,
            "season_id": season.id,
            "episodes": episodes,
        }
    finally:
        db.close()

    yield ids

    from database import SessionLocal as CleanupSession
    from models import Series as CleanupSeries

    db = CleanupSession()
    try:
        series = db.get(CleanupSeries, ids["show_id"])
        if series:
            db.delete(series)
            db.commit()
    finally:
        db.close()


def _add_job(episode, status="awaiting_review", points="[700.0]"):
    from database import SessionLocal
    from models import SplitJob

    db = SessionLocal()
    try:
        job = SplitJob(
            source_path=episode["path"],
            original_filename=episode["path"].rsplit("/", 1)[-1],
            episode_file_id=episode["file_id"],
            status=status,
            expected_episodes=2,
            split_points_json=points,
        )
        db.add(job)
        db.commit()
        return job.id
    finally:
        db.close()


def _job_status(job_id):
    from database import SessionLocal
    from models import SplitJob

    db = SessionLocal()
    try:
        job = db.get(SplitJob, job_id)
        return None if job is None else (job.status, job.selected_point)
    finally:
        db.close()


def _episode_state(episode_id, file_id):
    from database import SessionLocal
    from models import Episode, EpisodeFile

    db = SessionLocal()
    try:
        episode = db.get(Episode, episode_id)
        episode_file = db.get(EpisodeFile, file_id)
        return {
            "approved_as_is": bool(episode.approved_as_is),
            "reviewed_at": episode.reviewed_at,
            "potential_double": bool(episode_file.potential_double),
        }
    finally:
        db.close()


def test_batch_queue_reviews_uses_episode_ids_and_skips_single(
    client, batch_fixture, monkeypatch
):
    from services import scanner

    monkeypatch.setattr(
        scanner,
        "run_analysis",
        lambda job, db: (setattr(job, "status", "awaiting_review"), db.commit()),
    )
    episode_ids = [
        batch_fixture["episodes"][number]["episode_id"]
        for number in (1, 3, 5)
    ]

    response = client.post(
        "/api/v1/queue/review-batch", json={"episode_ids": episode_ids}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["queued"] == 2
    assert body["skipped"] == 1
    assert len(body["job_ids"]) == 2

    again = client.post(
        "/api/v1/queue/review-batch", json={"episode_ids": episode_ids}
    )
    assert again.status_code == 200, again.text
    assert again.json()["queued"] == 0
    assert again.json()["skipped"] == 3


def test_batch_approve_splits_each_awaiting_job_once(
    client, batch_fixture, monkeypatch
):
    from services import splitter

    calls = []
    monkeypatch.setattr(splitter, "run_split", calls.append)

    first = _add_job(batch_fixture["episodes"][1])
    second = _add_job(batch_fixture["episodes"][3])
    completed = _add_job(batch_fixture["episodes"][5], status="completed")

    response = client.post(
        "/api/v1/queue/batch/approve",
        json={"job_ids": [first, second, completed, 99999999]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["updated"] == 2
    assert body["skipped"] == 2
    assert sorted(body["job_ids"]) == sorted([first, second])

    assert sorted(calls) == sorted([first, second])
    assert _job_status(first) == ("processing", 700.0)
    assert _job_status(second) == ("processing", 700.0)
    assert _job_status(completed) == ("completed", None)

    # A second batch cannot claim the same jobs again.
    again = client.post(
        "/api/v1/queue/batch/approve", json={"job_ids": [first, second]}
    )
    assert again.json() == {"updated": 0, "skipped": 2, "job_ids": []}


def test_batch_cancel_only_stops_unprocessed_jobs(client, batch_fixture):
    pending = _add_job(batch_fixture["episodes"][1], status="pending")
    analyzing = _add_job(batch_fixture["episodes"][3], status="analyzing")
    completed = _add_job(batch_fixture["episodes"][5], status="completed")

    response = client.post(
        "/api/v1/queue/batch/cancel",
        json={"job_ids": [pending, analyzing, completed]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["updated"] == 2
    assert body["skipped"] == 1

    assert _job_status(pending)[0] == "cancelled"
    assert _job_status(analyzing)[0] == "cancelled"
    assert _job_status(completed)[0] == "completed"


def test_batch_approve_as_is_keeps_files_and_cancels_review_jobs(
    client, batch_fixture, monkeypatch
):
    from services import splitter

    monkeypatch.setattr(
        splitter,
        "run_split",
        lambda job_id: pytest.fail("keeping files as-is must not split"),
    )

    first = batch_fixture["episodes"][1]
    third = batch_fixture["episodes"][3]
    job_id = _add_job(first, status="awaiting_review")

    response = client.post(
        "/api/v1/episodes/batch/approve-as-is",
        json={"episode_ids": [first["episode_id"], third["episode_id"], 99999999]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["updated"] == 2
    assert body["skipped"] == 1

    for episode in (first, third):
        state = _episode_state(episode["episode_id"], episode["file_id"])
        assert state["approved_as_is"] is True
        assert state["reviewed_at"] is not None
        assert state["potential_double"] is False
    assert _job_status(job_id)[0] == "cancelled"

    flagged = client.get("/api/v1/episodes/flagged").json()
    remaining = {row["id"] for row in flagged}
    assert first["episode_id"] not in remaining
    assert third["episode_id"] not in remaining
