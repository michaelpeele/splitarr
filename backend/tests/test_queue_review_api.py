"""Queue split review jobs for an episode, a season, or a whole show."""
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
def show_fixture(tmp_path, monkeypatch):
    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series
    import services.scanner as scanner

    def fake_analysis(job, db):
        job.status = "awaiting_review"
        db.commit()

    # Analysis is ffprobe + blackdetect on real media; the queue endpoint only
    # has to leave a job behind for the review page to pick up.
    monkeypatch.setattr(scanner, "run_analysis", fake_analysis)

    title = f"QueueShow-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        series = Series(title=title)
        db.add(series)
        db.flush()
        season = Season(series_id=series.id, season_number=1)
        db.add(season)
        db.flush()

        files = {}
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
            files[number] = {
                "episode_id": episode.id,
                "file_id": episode_file.id,
                "path": str(path),
            }
        db.commit()
        ids = {"show_id": series.id, "season_id": season.id, "files": files}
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


def _jobs_for(file_ids):
    from database import SessionLocal
    from models import SplitJob

    db = SessionLocal()
    try:
        return (
            db.query(SplitJob)
            .filter(SplitJob.episode_file_id.in_(file_ids))
            .order_by(SplitJob.id)
            .all()
        )
    finally:
        db.close()


def test_episode_scope_queues_one_job(client, show_fixture):
    target = show_fixture["files"][1]
    response = client.post(
        "/api/v1/queue/review",
        json={"scope": "episode", "id": target["episode_id"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["queued"] == 1
    assert body["skipped"] == 0

    jobs = _jobs_for([target["file_id"]])
    assert len(jobs) == 1
    assert jobs[0].expected_episodes == 2
    assert jobs[0].status == "awaiting_review"
    assert jobs[0].original_filename.endswith(".S01E01E02.mkv")


def test_season_scope_queues_only_dual_files(client, show_fixture):
    response = client.post(
        "/api/v1/queue/review",
        json={"scope": "season", "id": show_fixture["season_id"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["queued"] == 2
    assert body["skipped"] == 1


def test_show_scope_does_not_duplicate_live_jobs(client, show_fixture):
    first = client.post(
        "/api/v1/queue/review",
        json={"scope": "show", "id": show_fixture["show_id"]},
    )
    assert first.status_code == 200, first.text
    assert first.json()["queued"] == 2

    second = client.post(
        "/api/v1/queue/review",
        json={"scope": "show", "id": show_fixture["show_id"]},
    )
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["queued"] == 0
    assert body["skipped"] == 3


def test_status_all_returns_every_job(client, show_fixture):
    target = show_fixture["files"][1]
    created = client.post(
        "/api/v1/queue/review",
        json={"scope": "episode", "id": target["episode_id"]},
    )
    assert created.status_code == 200, created.text
    job_id = created.json()["job_ids"][0]

    rows = client.get("/api/v1/queue?status=all").json()
    assert any(row["id"] == job_id for row in rows)

    pending = client.get("/api/v1/queue?status=pending").json()
    assert all(row["id"] != job_id for row in pending)


def test_unknown_target_is_404(client):
    response = client.post(
        "/api/v1/queue/review",
        json={"scope": "episode", "id": 99999999},
    )
    assert response.status_code == 404
