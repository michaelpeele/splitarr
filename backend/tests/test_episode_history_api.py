"""Tests for the episode split lineage history endpoint."""
import uuid

import pytest

import conftest

APP = conftest.APP


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    with TestClient(APP) as test_client:
        yield test_client


@pytest.fixture()
def episode_fixture(tmp_path):
    """A series/season/episode with one dual-episode file and no jobs."""
    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series

    db = SessionLocal()
    try:
        title = f"LineageShow-{uuid.uuid4().hex[:8]}"
        series = Series(title=title)
        db.add(series)
        db.flush()

        season = Season(series_id=series.id, season_number=1)
        db.add(season)
        db.flush()

        episode = Episode(season_id=season.id, episode_number=1, title="Lineage Pilot")
        db.add(episode)
        db.flush()

        file_path = str(tmp_path / f"{title}.S01E01E02.mkv")
        episode_file = EpisodeFile(
            episode_id=episode.id,
            file_path=file_path,
            file_size=4096,
            duration_seconds=2400.0,
        )
        db.add(episode_file)
        db.commit()

        ids = {
            "show_id": series.id,
            "episode_id": episode.id,
            "file_id": episode_file.id,
            "file_path": file_path,
        }
        yield ids
    finally:
        db.close()

    cleanup = SessionLocal()
    try:
        series = cleanup.get(Series, ids["show_id"])
        if series is not None:
            cleanup.delete(series)
            cleanup.commit()
    finally:
        cleanup.close()


def _add_job(ids, *, parent_job_id=None, status="completed", point=1200.0):
    from database import SessionLocal
    from models import SplitJob

    with SessionLocal() as db:
        job = SplitJob(
            source_path=ids["file_path"],
            original_filename=ids["file_path"].rsplit("/", 1)[-1],
            episode_file_id=ids["file_id"],
            status=status,
            expected_episodes=2,
            split_points_json="[1200.0]",
            selected_point=point,
            parent_job_id=parent_job_id,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job.id


def test_history_links_a_resplit_child_to_its_parent(client, episode_fixture):
    parent_id = _add_job(episode_fixture)
    child_id = _add_job(episode_fixture, parent_job_id=parent_id, point=1300.0)

    response = client.get(f"/api/v1/episodes/{episode_fixture['episode_id']}/history")
    assert response.status_code == 200, response.text
    body = response.json()

    assert [row["id"] for row in body] == [parent_id, child_id]
    assert body[0]["parent_job_id"] is None
    assert body[1]["parent_job_id"] == parent_id
    assert body[1]["selected_point"] == 1300.0


def test_history_is_empty_without_jobs(client, episode_fixture):
    response = client.get(f"/api/v1/episodes/{episode_fixture['episode_id']}/history")
    assert response.status_code == 200, response.text
    assert response.json() == []


def test_history_ignores_jobs_for_other_files(client, episode_fixture, tmp_path):
    from database import SessionLocal
    from models import SplitJob

    with SessionLocal() as db:
        other = SplitJob(
            source_path=str(tmp_path / "other.S01E01E02.mkv"),
            original_filename="other.S01E01E02.mkv",
            status="completed",
            expected_episodes=2,
            split_points_json="[]",
            selected_point=100.0,
        )
        db.add(other)
        db.commit()
        db.refresh(other)
        other_id = other.id

    try:
        response = client.get(f"/api/v1/episodes/{episode_fixture['episode_id']}/history")
        assert response.status_code == 200, response.text
        assert response.json() == []
    finally:
        with SessionLocal() as db:
            row = db.get(SplitJob, other_id)
            if row is not None:
                db.delete(row)
                db.commit()


def test_history_404_for_unknown_episode(client):
    response = client.get("/api/v1/episodes/999999999/history")
    assert response.status_code == 404
