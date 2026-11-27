"""Tests for show profiles and split-point history."""
import uuid

import pytest

import conftest

APP = conftest.APP


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    with TestClient(APP) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _no_split_worker(monkeypatch):
    """Keep approvals fast and avoid real ffprobe for missing durations."""
    monkeypatch.setattr("services.splitter.run_split", lambda *args, **kwargs: None)

    def _no_probe(_path):
        raise RuntimeError("duration probing disabled in profile tests")

    monkeypatch.setattr("services.split_review.probe_duration", _no_probe)


@pytest.fixture()
def episode_fixture(tmp_path):
    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series

    db = SessionLocal()
    try:
        title = f"ReviewShow-{uuid.uuid4().hex[:8]}"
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


def _add_job(ids, *, episode_file_id=True, status="awaiting_review"):
    from database import SessionLocal
    from models import SplitJob

    with SessionLocal() as db:
        job = SplitJob(
            source_path=ids["file_path"],
            original_filename=ids["file_path"].rsplit("/", 1)[-1],
            episode_file_id=ids.get("file_id") if episode_file_id else None,
            status=status,
            expected_episodes=2,
            split_points_json="[1200.0]",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job.id


def _set_duration(ids, value):
    from database import SessionLocal
    from models import EpisodeFile

    with SessionLocal() as db:
        episode_file = (
            db.query(EpisodeFile).filter(EpisodeFile.file_path == ids["file_path"]).one()
        )
        episode_file.duration_seconds = value
        db.commit()
        ids["file_id"] = episode_file.id


def _profile(client, series_id):
    response = client.get(f"/api/v1/shows/{series_id}/profile")
    assert response.status_code == 200, response.text
    return response.json()


def _history_count(series_id):
    from database import SessionLocal
    from models import ShowProfile, SplitPointHistory

    with SessionLocal() as db:
        return (
            db.query(SplitPointHistory)
            .join(ShowProfile, SplitPointHistory.show_profile_id == ShowProfile.id)
            .filter(ShowProfile.series_id == series_id)
            .count()
        )


def _profile_count(series_id):
    from database import SessionLocal
    from models import ShowProfile

    with SessionLocal() as db:
        return db.query(ShowProfile).filter(ShowProfile.series_id == series_id).count()


def test_get_profile_creates_defaults_once(client, episode_fixture):
    series_id = episode_fixture["show_id"]
    assert _profile_count(series_id) == 0

    first = _profile(client, series_id)
    second = _profile(client, series_id)

    for profile in (first, second):
        assert profile["auto_split_enabled"] == 0
        assert profile["preference"] == "review_first"
        assert profile["median_fraction"] is None
        assert profile["fraction_count"] == 0
        assert profile["history"] == []
    assert _profile_count(series_id) == 1


def test_approve_appends_history(client, episode_fixture):
    _set_duration(episode_fixture, 2400.0)
    job_id = _add_job(episode_fixture)

    response = client.post(
        f"/api/v1/queue/{job_id}/approve", json={"selected_time": 1200.0}
    )
    assert response.status_code == 200, response.text

    history = _profile(client, episode_fixture["show_id"])["history"]
    assert len(history) == 1
    row = history[0]
    assert row["split_job_id"] == job_id
    assert row["selected_time"] == 1200.0
    assert row["total_duration"] == 2400.0
    assert row["fraction"] == 0.5
    assert row["method"] == "approve"
    assert row["was_correct"] is True


def test_override_appends_history(client, episode_fixture):
    _set_duration(episode_fixture, 2400.0)
    job_id = _add_job(episode_fixture)

    response = client.post(
        f"/api/v1/episodes/{episode_fixture['episode_id']}/override",
        json={"selected_time": 1200.0},
    )
    assert response.status_code == 200, response.text

    history = _profile(client, episode_fixture["show_id"])["history"]
    assert len(history) == 1
    row = history[0]
    assert row["split_job_id"] == job_id
    assert row["fraction"] == 0.5
    assert row["method"] == "override"
    assert row["was_correct"] is True


def test_fraction_math_is_exact():
    from services.profiles import fraction

    assert fraction(1200.0, 2400.0) == 0.5
    assert fraction(600.0, 2400.0) == 0.25
    assert fraction(None, 2400.0) is None
    assert fraction(1200.0, None) is None
    assert fraction(1200.0, 0) is None
    assert fraction(True, 2400.0) is None


@pytest.mark.parametrize(
    ("method", "duration"),
    [
        ("approve", None),
        ("approve", 0),
        ("override", None),
        ("override", 0),
    ],
)
def test_missing_or_zero_duration_keeps_null_fraction(
    client, episode_fixture, method, duration
):
    _set_duration(episode_fixture, duration)
    job_id = _add_job(episode_fixture)

    if method == "approve":
        response = client.post(
            f"/api/v1/queue/{job_id}/approve", json={"selected_time": 1200.0}
        )
    else:
        response = client.post(
            f"/api/v1/episodes/{episode_fixture['episode_id']}/override",
            json={"selected_time": 1200.0},
        )
    assert response.status_code == 200, response.text

    history = _profile(client, episode_fixture["show_id"])["history"]
    assert len(history) == 1
    assert history[0]["method"] == method
    assert history[0]["total_duration"] == duration
    assert history[0]["fraction"] is None


def test_job_without_series_link_writes_no_history(client, episode_fixture):
    job_id = _add_job(episode_fixture, episode_file_id=False)

    response = client.post(
        f"/api/v1/queue/{job_id}/approve", json={"selected_time": 1200.0}
    )
    assert response.status_code == 200, response.text
    assert _history_count(episode_fixture["show_id"]) == 0


def test_unknown_show_returns_404(client):
    response = client.get("/api/v1/shows/999999/profile")
    assert response.status_code == 404


def test_override_without_awaiting_job_returns_409(client, episode_fixture):
    assert _history_count(episode_fixture["show_id"]) == 0

    response = client.post(
        f"/api/v1/episodes/{episode_fixture['episode_id']}/override",
        json={"selected_time": 1200.0},
    )
    assert response.status_code == 409
    assert _history_count(episode_fixture["show_id"]) == 0


def test_profile_is_single_and_history_accumulates(client, episode_fixture):
    _set_duration(episode_fixture, 2400.0)
    series_id = episode_fixture["show_id"]
    assert _profile(client, series_id)["history"] == []
    assert _profile(client, series_id)["history"] == []

    first_job = _add_job(episode_fixture)
    second_job = _add_job(episode_fixture)
    for job_id, selected_time in ((first_job, 600.0), (second_job, 1200.0)):
        response = client.post(
            f"/api/v1/queue/{job_id}/approve", json={"selected_time": selected_time}
        )
        assert response.status_code == 200, response.text

    profile = _profile(client, series_id)
    assert _profile_count(series_id) == 1
    assert [row["split_job_id"] for row in profile["history"]] == [
        first_job,
        second_job,
    ]
    assert [row["fraction"] for row in profile["history"]] == [0.25, 0.5]


def _put_profile(client, series_id, auto_split_enabled, preference):
    response = client.put(
        f"/api/v1/shows/{series_id}/profile",
        json={
            "auto_split_enabled": auto_split_enabled,
            "preference": preference,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(
    ("auto_split_enabled", "preference"),
    [
        (1, "split_always"),
        (-1, "split_never"),
        (0, "review_first"),
    ],
)
def test_put_profile_persists_values(
    client, episode_fixture, auto_split_enabled, preference
):
    series_id = episode_fixture["show_id"]

    updated = _put_profile(client, series_id, auto_split_enabled, preference)
    fetched = _profile(client, series_id)

    for profile in (updated, fetched):
        assert profile["series_id"] == series_id
        assert profile["auto_split_enabled"] == auto_split_enabled
        assert profile["preference"] == preference
        assert profile["history"] == []
    assert _profile_count(series_id) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"auto_split_enabled": 2, "preference": "review_first"},
        {"auto_split_enabled": -2, "preference": "review_first"},
        {"auto_split_enabled": 0, "preference": "bogus"},
        {"auto_split_enabled": 0},
        {"preference": "split_never"},
    ],
)
def test_put_profile_rejects_invalid_body(client, episode_fixture, body):
    series_id = episode_fixture["show_id"]

    response = client.put(f"/api/v1/shows/{series_id}/profile", json=body)

    assert response.status_code == 422, response.text
    assert _profile_count(series_id) == 0


def test_put_unknown_show_returns_404(client):
    response = client.put(
        "/api/v1/shows/999999/profile",
        json={"auto_split_enabled": 1, "preference": "split_always"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Show not found"
