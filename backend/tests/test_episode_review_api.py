"""Per-episode approval, override, and clear-review API behavior."""
import threading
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
def episode_fixture(tmp_path):
    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series

    title = f"ReviewShow-{uuid.uuid4().hex[:8]}"
    db = SessionLocal()
    try:
        series = Series(title=title)
        db.add(series)
        db.flush()
        season = Season(series_id=series.id, season_number=1)
        db.add(season)
        db.flush()
        episode = Episode(
            season_id=season.id,
            episode_number=1,
            title="Review Pilot",
            runtime_minutes=20,
        )
        db.add(episode)
        db.flush()
        file_path = str(tmp_path / f"{title}.S01E01E02.mkv")
        episode_file = EpisodeFile(
            episode_id=episode.id,
            file_path=file_path,
            file_size=4096,
            duration_seconds=2400.0,
            potential_double=True,
        )
        db.add(episode_file)
        db.commit()
        ids = {
            "show_id": series.id,
            "season_id": season.id,
            "episode_id": episode.id,
            "file_id": episode_file.id,
            "file_path": file_path,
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


def _add_job(ids, status="awaiting_review"):
    from database import SessionLocal
    from models import SplitJob

    db = SessionLocal()
    try:
        job = SplitJob(
            source_path=ids["file_path"],
            original_filename=ids["file_path"].rsplit("/", 1)[-1],
            episode_file_id=ids["file_id"],
            status=status,
            expected_episodes=2,
            split_points_json="[1200.0]",
        )
        db.add(job)
        db.commit()
        return job.id
    finally:
        db.close()


def _episode_state(ids):
    from database import SessionLocal
    from models import Episode, EpisodeFile, SplitJob

    db = SessionLocal()
    try:
        episode = db.get(Episode, ids["episode_id"])
        episode_file = db.get(EpisodeFile, ids["file_id"])
        return {
            "approved_as_is": bool(episode.approved_as_is),
            "override_point": episode.override_point,
            "reviewed_at": episode.reviewed_at,
            "potential_double": bool(episode_file.potential_double),
            "job_count": db.query(SplitJob)
            .filter(SplitJob.episode_file_id == ids["file_id"])
            .count(),
        }
    finally:
        db.close()


def _job_state(job_id):
    from database import SessionLocal
    from models import SplitJob

    db = SessionLocal()
    try:
        job = db.get(SplitJob, job_id)
        return {"status": job.status, "selected_point": job.selected_point}
    finally:
        db.close()


def test_approve_as_is_sets_state_clears_flag_and_creates_no_job(
    client, episode_fixture, monkeypatch
):
    from services import splitter

    monkeypatch.setattr(
        splitter,
        "run_split",
        lambda job_id: pytest.fail("approve-as-is must not start a split"),
    )
    episode_id = episode_fixture["episode_id"]

    response = client.post(f"/api/v1/episodes/{episode_id}/approve-as-is")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == episode_id
    assert body["approved_as_is"] is True
    assert body["override_point"] is None
    assert body["reviewed_at"] is not None
    assert body["potential_double"] is False

    state = _episode_state(episode_fixture)
    assert state["approved_as_is"] is True
    assert state["override_point"] is None
    assert state["reviewed_at"] is not None
    assert state["potential_double"] is False
    assert state["job_count"] == 0


def test_override_reuses_queue_split_path_and_records_point(
    client, episode_fixture, monkeypatch
):
    from services import splitter

    split_calls = []
    monkeypatch.setattr(splitter, "run_split", split_calls.append)
    job_id = _add_job(episode_fixture, status="awaiting_review")

    response = client.post(
        f"/api/v1/episodes/{episode_fixture['episode_id']}/override",
        json={"selected_time": 1200.0},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["approved_as_is"] is False
    assert body["override_point"] == 1200.0
    assert body["reviewed_at"] is not None

    assert split_calls == [job_id], split_calls
    job = _job_state(job_id)
    assert job["status"] == "processing"
    assert job["selected_point"] == 1200.0

    state = _episode_state(episode_fixture)
    assert state["override_point"] == 1200.0
    assert state["reviewed_at"] is not None


def test_override_requires_awaiting_review_job(
    client, episode_fixture, monkeypatch
):
    from services import splitter

    split_calls = []
    monkeypatch.setattr(splitter, "run_split", split_calls.append)
    job_id = _add_job(episode_fixture, status="completed")

    response = client.post(
        f"/api/v1/episodes/{episode_fixture['episode_id']}/override",
        json={"selected_time": 1200.0},
    )
    assert response.status_code == 409, response.text
    assert "awaiting review" in response.json()["detail"]

    assert split_calls == [], split_calls
    assert _job_state(job_id) == {"status": "completed", "selected_point": None}
    state = _episode_state(episode_fixture)
    assert state["approved_as_is"] is False
    assert state["override_point"] is None
    assert state["reviewed_at"] is None


def test_clear_review_resets_state_without_restoring_double_flag(
    client, episode_fixture
):
    episode_id = episode_fixture["episode_id"]
    assert client.post(f"/api/v1/episodes/{episode_id}/approve-as-is").status_code == 200

    # Simulate a rescan that recomputes the runtime flag after approval.
    from database import SessionLocal
    from models import EpisodeFile

    db = SessionLocal()
    try:
        db.get(EpisodeFile, episode_fixture["file_id"]).potential_double = True
        db.commit()
    finally:
        db.close()

    response = client.post(f"/api/v1/episodes/{episode_id}/clear-review")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["approved_as_is"] is False
    assert body["override_point"] is None
    assert body["reviewed_at"] is None
    assert body["potential_double"] is True

    state = _episode_state(episode_fixture)
    assert state["approved_as_is"] is False
    assert state["override_point"] is None
    assert state["reviewed_at"] is None
    assert state["potential_double"] is True


def test_show_detail_exposes_episode_review_fields(client, episode_fixture):
    show_id = episode_fixture["show_id"]
    episode_id = episode_fixture["episode_id"]

    detail = client.get(f"/api/v1/shows/{show_id}").json()
    episode = detail["seasons"][0]["episodes"][0]
    assert episode["id"] == episode_id
    assert episode["approved_as_is"] is False
    assert episode["override_point"] is None
    assert episode["reviewed_at"] is None

    approved = client.post(f"/api/v1/episodes/{episode_id}/approve-as-is").json()
    detail = client.get(f"/api/v1/shows/{show_id}").json()
    episode = detail["seasons"][0]["episodes"][0]
    assert episode["approved_as_is"] is True
    assert episode["override_point"] is approved["override_point"]
    assert episode["reviewed_at"] == approved["reviewed_at"]


def test_concurrent_queue_approvals_schedule_one_split(
    client, episode_fixture, monkeypatch
):
    from fastapi.testclient import TestClient

    from services import split_review, splitter

    split_calls = []
    monkeypatch.setattr(splitter, "run_split", split_calls.append)
    job_id = _add_job(episode_fixture, status="awaiting_review")

    # Hold both requests after their stale status check, before the conditional
    # claim, so only the atomic UPDATE can decide the winner.
    both_validating = threading.Barrier(2)
    original_validate = split_review.validate_split_point

    def blocking_validate(db, job, selected_time):
        both_validating.wait(timeout=10)
        return original_validate(db, job, selected_time)

    monkeypatch.setattr(split_review, "validate_split_point", blocking_validate)

    responses = {}

    def approve_with(test_client, key):
        responses[key] = test_client.post(
            f"/api/v1/queue/{job_id}/approve",
            json={"selected_time": 1200.0},
        )

    with TestClient(APP) as second_client:
        threads = [
            threading.Thread(target=approve_with, args=(client, "first")),
            threading.Thread(target=approve_with, args=(second_client, "second")),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)

    assert not any(thread.is_alive() for thread in threads)
    statuses = sorted(response.status_code for response in responses.values())
    assert statuses == [200, 400], [response.text for response in responses.values()]
    assert "not awaiting review" in next(
        response.json()["detail"]
        for response in responses.values()
        if response.status_code == 400
    )

    assert split_calls == [job_id], split_calls
    assert _job_state(job_id) == {"status": "processing", "selected_point": 1200.0}


def test_manual_split_rejects_second_claim_without_second_split(
    client, episode_fixture, monkeypatch
):
    from services import splitter

    split_calls = []
    monkeypatch.setattr(splitter, "run_split", split_calls.append)
    job_id = _add_job(episode_fixture, status="awaiting_review")

    first = client.post(
        f"/api/v1/queue/{job_id}/manual", json={"selected_time": 1200.0}
    )
    assert first.status_code == 200, first.text

    second = client.post(
        f"/api/v1/queue/{job_id}/manual", json={"selected_time": 1200.0}
    )
    assert second.status_code == 400
    assert "Cannot split job in state" in second.json()["detail"]

    assert split_calls == [job_id], split_calls
    assert _job_state(job_id) == {"status": "processing", "selected_point": 1200.0}


def test_approve_as_is_cancels_awaiting_job_and_blocks_later_approval(
    client, episode_fixture, monkeypatch
):
    from services import splitter

    split_calls = []
    monkeypatch.setattr(splitter, "run_split", split_calls.append)
    job_id = _add_job(episode_fixture, status="awaiting_review")

    response = client.post(
        f"/api/v1/episodes/{episode_fixture['episode_id']}/approve-as-is"
    )
    assert response.status_code == 200, response.text
    assert response.json()["approved_as_is"] is True

    assert _job_state(job_id) == {"status": "cancelled", "selected_point": None}
    assert split_calls == [], split_calls

    state = _episode_state(episode_fixture)
    assert state["job_count"] == 1, "approve-as-is must not create a split job"

    later = client.post(
        f"/api/v1/queue/{job_id}/approve", json={"selected_time": 1200.0}
    )
    assert later.status_code == 400
    assert "not awaiting review" in later.json()["detail"]
    assert split_calls == [], split_calls
    assert _job_state(job_id)["status"] == "cancelled"
