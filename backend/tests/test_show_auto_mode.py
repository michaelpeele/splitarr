"""Tests for show-based automatic split mode after accepted history."""
import json
import uuid

import pytest

import services.scanner as scanner


@pytest.fixture(autouse=True)
def scanner_stubs(monkeypatch):
    """Stub probing, detection, and split workers for scanner tests."""
    monkeypatch.setattr(
        scanner,
        "probe_file_info",
        lambda _path: {"format": {"duration": "2400.0"}},
    )
    monkeypatch.setattr(
        scanner,
        "detect_split_points",
        lambda _path, _duration: {
            "method": "blackframe",
            "points": [1200.0],
        },
    )

    started = []

    class FakeThread:
        def __init__(self, target=None, daemon=None, args=None, kwargs=None):
            self.target = target
            self.daemon = daemon
            self.args = args or ()
            self.kwargs = kwargs or {}

        def start(self):
            started.append(self)

    monkeypatch.setattr(scanner.threading, "Thread", FakeThread)
    return started


@pytest.fixture(autouse=True)
def clean_auto_settings():
    """Keep global, season, and show thresholds isolated between tests."""
    from database import SessionLocal
    from models import Setting

    keys = ["auto_split", "season_auto_threshold", "show_auto_threshold"]

    def clear():
        with SessionLocal() as db:
            db.query(Setting).filter(Setting.key.in_(keys)).delete(
                synchronize_session=False
            )
            db.commit()

    clear()
    yield
    clear()


def set_setting(key, value):
    from database import SessionLocal
    from models import Setting

    with SessionLocal() as db:
        db.add(Setting(key=key, value=json.dumps({"value": value})))
        db.commit()


def make_series(db, tmp_path, season_number=1):
    from models import Episode, EpisodeFile, Season, Series

    title = f"ShowAuto-{uuid.uuid4().hex[:8]}"
    series = Series(title=title)
    db.add(series)
    db.flush()

    season = Season(series_id=series.id, season_number=season_number)
    db.add(season)
    db.flush()

    episode = Episode(
        season_id=season.id,
        episode_number=1,
        title="Show Auto Pilot",
        runtime_minutes=20,
    )
    db.add(episode)
    db.flush()

    file_path = str(tmp_path / f"{title}.S{season_number:02d}E01E02.mkv")
    episode_file = EpisodeFile(
        episode_id=episode.id,
        file_path=file_path,
        file_size=4096,
        duration_seconds=2400.0,
        potential_double=True,
    )
    db.add(episode_file)
    db.commit()

    return {
        "show_id": series.id,
        "season_id": season.id,
        "season_number": season_number,
        "episode_id": episode.id,
        "file_id": episode_file.id,
        "file_path": file_path,
    }


def add_season_file(db, tmp_path, show_id, season_number, link_episode=True):
    from models import Episode, EpisodeFile, Season

    season = (
        db.query(Season)
        .filter(
            Season.series_id == show_id,
            Season.season_number == season_number,
        )
        .one_or_none()
    )
    if season is None:
        season = Season(series_id=show_id, season_number=season_number)
        db.add(season)
        db.flush()

    episode = Episode(
        season_id=season.id,
        episode_number=1,
        title="Show Auto Candidate",
        runtime_minutes=20,
    )
    db.add(episode)
    db.flush()

    file_path = str(
        tmp_path / f"show-auto-{uuid.uuid4().hex[:8]}-s{season_number}.mkv"
    )
    episode_file = EpisodeFile(
        episode_id=episode.id if link_episode else None,
        file_path=file_path,
        file_size=4096,
        duration_seconds=2400.0,
        potential_double=True,
    )
    db.add(episode_file)
    db.commit()

    return {
        "show_id": show_id,
        "season_id": season.id,
        "season_number": season_number,
        "episode_id": episode.id,
        "file_id": episode_file.id,
        "file_path": file_path,
    }


def add_job(db, file_info, status="pending"):
    from models import SplitJob

    job = SplitJob(
        source_path=file_info["file_path"],
        original_filename=file_info["file_path"].rsplit("/", 1)[-1],
        episode_file_id=file_info["file_id"],
        status=status,
        expected_episodes=2,
        split_points_json="[]",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def add_history(
    db, show_id, file_info, count, *, auto_split_enabled=0, was_correct=True
):
    from models import ShowProfile, SplitJob, SplitPointHistory

    profile = (
        db.query(ShowProfile).filter(ShowProfile.series_id == show_id).one_or_none()
    )
    if profile is None:
        profile = ShowProfile(
            series_id=show_id, auto_split_enabled=auto_split_enabled
        )
        db.add(profile)
    else:
        profile.auto_split_enabled = auto_split_enabled
    db.commit()

    for _ in range(count):
        job = add_job(db, file_info, status="completed")
        db.add(
            SplitPointHistory(
                show_profile_id=profile.id,
                split_job_id=job.id,
                selected_time=1200.0,
                total_duration=2400.0,
                fraction=0.5,
                method="manual",
                was_correct=was_correct,
            )
        )
    db.commit()
    return profile


def test_five_accepted_selections_stay_in_review_without_global_switch(
    tmp_path, scanner_stubs
):
    """Accepted history is advisory and never turns splitting on by itself."""
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        season_two = add_season_file(db, tmp_path, show["show_id"], season_number=2)
        season_three = add_season_file(db, tmp_path, show["show_id"], season_number=3)

        add_history(db, show["show_id"], show, 2)
        add_history(db, show["show_id"], season_two, 2)
        add_history(db, show["show_id"], season_three, 1)

        job = add_job(db, show)
        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "awaiting_review"
        assert job.selected_point is None

    assert scanner_stubs == []


def test_four_accepted_selections_stay_in_review(tmp_path, scanner_stubs):
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        season_two = add_season_file(db, tmp_path, show["show_id"], season_number=2)

        add_history(db, show["show_id"], show, 2)
        add_history(db, show["show_id"], season_two, 2)
        add_history(db, show["show_id"], show, 1, was_correct=False)

        job = add_job(db, show)
        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "awaiting_review"
        assert job.selected_point is None

    assert scanner_stubs == []


def test_single_season_below_show_threshold_stays_in_review(tmp_path, scanner_stubs):
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        add_history(db, show["show_id"], show, 4)

        job = add_job(db, show)
        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "awaiting_review"
        assert job.selected_point is None

    assert scanner_stubs == []


def test_show_threshold_never_turns_on_manual_mode(tmp_path, scanner_stubs):
    """Lowering a threshold cannot override the manual setting on its own."""
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)
    set_setting("show_auto_threshold", 4)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        season_two = add_season_file(db, tmp_path, show["show_id"], season_number=2)

        add_history(db, show["show_id"], show, 2)
        add_history(db, show["show_id"], season_two, 2)

        job = add_job(db, show)
        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "awaiting_review"
        assert job.selected_point is None

    assert scanner_stubs == []


@pytest.mark.parametrize("invalid_threshold", ["not-a-number", 0])
def test_invalid_show_threshold_uses_default_five(
    tmp_path, scanner_stubs, invalid_threshold
):
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)
    set_setting("show_auto_threshold", invalid_threshold)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        season_two = add_season_file(db, tmp_path, show["show_id"], season_number=2)

        add_history(db, show["show_id"], show, 2)
        add_history(db, show["show_id"], season_two, 2)

        job = add_job(db, show)
        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "awaiting_review"
        assert job.selected_point is None

    assert scanner_stubs == []


def test_profile_never_blocks_show_history(tmp_path, scanner_stubs):
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)
    set_setting("auto_split", True)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        season_two = add_season_file(db, tmp_path, show["show_id"], season_number=2)

        add_history(db, show["show_id"], show, 2, auto_split_enabled=-1)
        add_history(db, show["show_id"], season_two, 3, auto_split_enabled=-1)

        job = add_job(db, show)
        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "awaiting_review"
        assert job.selected_point is None

    assert scanner_stubs == []


def test_profile_always_ignores_show_threshold(tmp_path, scanner_stubs):
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        add_history(db, show["show_id"], show, 1, auto_split_enabled=1)

        job = add_job(db, show)
        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "processing"
        assert job.selected_point == 1200.0

    assert len(scanner_stubs) == 1


def test_global_fallback_still_applies(tmp_path, scanner_stubs):
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)
    set_setting("show_auto_threshold", 99)
    set_setting("auto_split", True)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        job = add_job(db, show)

        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "processing"
        assert job.selected_point == 1200.0

    assert len(scanner_stubs) == 1


def test_global_switch_starts_split_without_history(tmp_path, scanner_stubs):
    from database import SessionLocal

    set_setting("auto_split", True)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        job = add_job(db, show)

        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "processing"
        assert job.selected_point == 1200.0

    assert len(scanner_stubs) == 1


def test_missing_episode_link_stays_in_review(tmp_path, scanner_stubs):
    from database import SessionLocal

    set_setting("season_auto_threshold", 99)

    with SessionLocal() as db:
        show = make_series(db, tmp_path, season_number=1)
        add_history(db, show["show_id"], show, 5)

        unlinked = add_season_file(
            db, tmp_path, show["show_id"], season_number=1, link_episode=False
        )
        job = add_job(db, unlinked)

        scanner.run_analysis(job, db)
        db.refresh(job)

        assert job.status == "awaiting_review"
        assert job.selected_point is None

    assert scanner_stubs == []
