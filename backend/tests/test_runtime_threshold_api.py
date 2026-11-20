"""Override endpoints and show/detail exposure for runtime thresholds."""
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import conftest

APP = conftest.APP
SETTING_KEYS = ("runtime_multiplier", "runtime_min_delta_minutes")


@pytest.fixture()
def client():
    with TestClient(APP) as test_client:
        yield test_client


@pytest.fixture()
def show_fixture(tmp_path):
    from database import SessionLocal
    from models import Episode, EpisodeFile, Season, Series

    title = f"ThresholdShow-{uuid.uuid4().hex[:8]}"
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
            title="Pilot",
            runtime_minutes=20,
        )
        db.add(episode)
        db.flush()
        episode_file = EpisodeFile(
            episode_id=episode.id,
            file_path=str(tmp_path / "runtime-episode.mkv"),
            file_size=4096,
            duration_seconds=2400.0,
            last_probed_at=datetime.utcnow(),
            potential_double=True,
        )
        db.add(episode_file)
        db.commit()
        ids = {
            "show_id": series.id,
            "season_id": season.id,
            "episode_id": episode.id,
            "file_id": episode_file.id,
        }
    finally:
        db.close()

    yield ids

    from database import SessionLocal as CleanupSession
    from models import Setting

    db = CleanupSession()
    try:
        series = db.get(Series, ids["show_id"])
        if series:
            db.delete(series)
        for key in SETTING_KEYS:
            row = db.get(Setting, key)
            if row:
                db.delete(row)
        db.commit()
    finally:
        db.close()


def test_show_and_season_overrides_inherit_and_clear(client, show_fixture):
    show_id = show_fixture["show_id"]
    season_id = show_fixture["season_id"]

    current = client.get(f"/api/v1/shows/{show_id}/runtime-threshold")
    assert current.status_code == 200, current.text
    body = current.json()
    assert body["runtime_multiplier"] == 1.5
    assert body["runtime_min_delta_minutes"] == 5.0
    assert body["runtime_multiplier_source"] == "global"
    assert body["runtime_min_delta_minutes_source"] == "global"
    assert body["runtime_multiplier_override"] is None

    invalid = client.put(
        f"/api/v1/shows/{show_id}/runtime-threshold",
        json={"runtime_multiplier": 0},
    )
    assert invalid.status_code == 422

    show_put = client.put(
        f"/api/v1/shows/{show_id}/runtime-threshold",
        json={"runtime_multiplier": 2.0},
    )
    assert show_put.status_code == 200, show_put.text
    body = show_put.json()
    assert body["runtime_multiplier"] == 2.0
    assert body["runtime_multiplier_source"] == "show"
    assert body["runtime_min_delta_minutes_source"] == "global"
    assert body["runtime_multiplier_override"] == 2.0

    season_put = client.put(
        f"/api/v1/seasons/{season_id}/runtime-threshold",
        json={"runtime_min_delta_minutes": 7.0},
    )
    assert season_put.status_code == 200, season_put.text
    body = season_put.json()
    assert body["runtime_multiplier"] == 2.0
    assert body["runtime_multiplier_source"] == "show"
    assert body["runtime_min_delta_minutes"] == 7.0
    assert body["runtime_min_delta_minutes_source"] == "season"
    assert body["show_runtime_multiplier_override"] == 2.0
    assert body["season_runtime_multiplier_override"] is None

    show_clear = client.put(
        f"/api/v1/shows/{show_id}/runtime-threshold",
        json={"runtime_multiplier": None},
    )
    assert show_clear.status_code == 200, show_clear.text
    body = show_clear.json()
    assert body["runtime_multiplier"] == 1.5
    assert body["runtime_multiplier_source"] == "global"
    assert body["runtime_multiplier_override"] is None

    season_still_set = client.get(
        f"/api/v1/seasons/{season_id}/runtime-threshold"
    ).json()
    assert season_still_set["runtime_min_delta_minutes"] == 7.0
    assert season_still_set["runtime_min_delta_minutes_source"] == "season"

    season_clear = client.put(
        f"/api/v1/seasons/{season_id}/runtime-threshold",
        json={"runtime_min_delta_minutes": None},
    )
    assert season_clear.status_code == 200, season_clear.text
    body = season_clear.json()
    assert body["runtime_min_delta_minutes"] == 5.0
    assert body["runtime_min_delta_minutes_source"] == "global"
    assert body["season_runtime_min_delta_minutes_override"] is None

    missing = client.get("/api/v1/seasons/999999/runtime-threshold")
    assert missing.status_code == 404


def test_global_settings_drive_default_threshold_and_validate(client, show_fixture):
    show_id = show_fixture["show_id"]

    invalid = client.put(
        "/api/v1/settings/runtime_multiplier", json={"value": -1}
    )
    assert invalid.status_code == 422

    valid = client.put(
        "/api/v1/settings/runtime_multiplier", json={"value": 1.8}
    )
    assert valid.status_code == 200, valid.text

    body = client.get(f"/api/v1/shows/{show_id}/runtime-threshold").json()
    assert body["runtime_multiplier"] == 1.8
    assert body["runtime_multiplier_source"] == "global"
    assert body["runtime_multiplier_override"] is None


def test_show_detail_exposes_effective_threshold_and_file_flags(client, show_fixture):
    show_id = show_fixture["show_id"]
    season_id = show_fixture["season_id"]

    assert client.put(
        f"/api/v1/shows/{show_id}/runtime-threshold",
        json={"runtime_multiplier": 2.0},
    ).status_code == 200
    assert client.put(
        f"/api/v1/seasons/{season_id}/runtime-threshold",
        json={"runtime_min_delta_minutes": 7.0},
    ).status_code == 200

    listed = client.get("/api/v1/shows").json()
    listed_show = next(item for item in listed if item["id"] == show_id)
    assert listed_show["runtime_multiplier"] == 2.0
    assert listed_show["runtime_multiplier_source"] == "show"

    detail = client.get(f"/api/v1/shows/{show_id}").json()
    assert detail["runtime_multiplier"] == 2.0
    assert detail["runtime_min_delta_minutes"] == 5.0
    assert detail["runtime_multiplier_source"] == "show"

    season = detail["seasons"][0]
    assert season["runtime_multiplier"] == 2.0
    assert season["runtime_multiplier_source"] == "show"
    assert season["runtime_min_delta_minutes"] == 7.0
    assert season["runtime_min_delta_minutes_source"] == "season"

    episode = season["episodes"][0]
    assert episode["potential_double"] is True
    file_row = episode["files"][0]
    assert file_row["duration_seconds"] == 2400.0
    assert file_row["last_probed_at"] is not None
    assert file_row["potential_double"] is True


def test_orphan_season_threshold_endpoints_do_not_500(client):
    from database import SessionLocal
    from models import Season

    db = SessionLocal()
    try:
        orphan = Season(series_id=999_999, season_number=1)
        db.add(orphan)
        db.commit()
        season_id = orphan.id
    finally:
        db.close()

    try:
        current = client.get(f"/api/v1/seasons/{season_id}/runtime-threshold")
        assert current.status_code == 200, current.text
        body = current.json()
        assert body["show_id"] is None
        assert body["runtime_multiplier"] == 1.5
        assert body["runtime_multiplier_source"] == "global"

        updated = client.put(
            f"/api/v1/seasons/{season_id}/runtime-threshold",
            json={"runtime_multiplier": 2.0},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["runtime_multiplier_source"] == "season"
    finally:
        db = SessionLocal()
        try:
            season = db.get(Season, season_id)
            if season:
                db.delete(season)
                db.commit()
        finally:
            db.close()
