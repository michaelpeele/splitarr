"""Show-level split preference profiles and split-point history."""
import math
from numbers import Real

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import (
    Episode,
    EpisodeFile,
    Season,
    ShowProfile,
    SplitJob,
    SplitPointHistory,
)
from services.settings_store import get_setting


def season_identity_for_job(db: Session, job) -> tuple[int | None, int | None]:
    """Resolve the show and season for a job through its linked episode file."""
    if not job or not job.episode_file_id:
        return None, None

    episode_file = db.get(EpisodeFile, job.episode_file_id)
    if not episode_file or not episode_file.episode_id:
        return None, None

    episode = db.get(Episode, episode_file.episode_id)
    if not episode or not episode.season_id:
        return None, None

    season = db.get(Season, episode.season_id)
    if not season or not season.series_id:
        return None, None

    return season.series_id, season.season_number


def series_id_for_job(db: Session, job) -> int | None:
    """Resolve the show for a job through its linked episode file."""
    series_id, _ = season_identity_for_job(db, job)
    return series_id


def series_id_for_episode(episode) -> int | None:
    """Resolve the show for an episode, if its season link is present."""
    if not episode or not episode.season:
        return None
    return episode.season.series_id


def get_or_create_profile(db: Session, series_id: int) -> ShowProfile:
    """Return the single profile for a show, creating it on first use."""
    profile = db.query(ShowProfile).filter(ShowProfile.series_id == series_id).first()
    if profile is not None:
        return profile

    profile = ShowProfile(series_id=series_id)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def update_profile(
    db: Session, series_id: int, auto_split_enabled: int, preference: str
) -> ShowProfile:
    """Update the auto-split mode and preference for a show."""
    profile = get_or_create_profile(db, series_id)
    profile.auto_split_enabled = auto_split_enabled
    profile.preference = preference
    db.commit()
    db.refresh(profile)
    return profile


def resolve_auto_split(db: Session, series_id: int | None) -> bool:
    """Resolve auto-split from a show profile, falling back to the global setting."""
    if series_id is not None:
        profile = (
            db.query(ShowProfile)
            .filter(ShowProfile.series_id == series_id)
            .one_or_none()
        )
        if profile is not None:
            if profile.auto_split_enabled == 1:
                return True
            if profile.auto_split_enabled == -1:
                return False

    return bool(get_setting(db, "auto_split", False))


def is_season_auto_eligible(
    db: Session, series_id: int | None, season_number: int | None
) -> bool:
    """Return whether accepted selections meet the threshold for one season."""
    if series_id is None or season_number is None:
        return False

    try:
        threshold = int(get_setting(db, "season_auto_threshold", 3))
    except (TypeError, ValueError):
        threshold = 3
    if threshold < 1:
        threshold = 3

    accepted_count = (
        db.query(func.count(SplitPointHistory.id))
        .join(ShowProfile, SplitPointHistory.show_profile_id == ShowProfile.id)
        .join(SplitJob, SplitPointHistory.split_job_id == SplitJob.id)
        .join(EpisodeFile, SplitJob.episode_file_id == EpisodeFile.id)
        .join(Episode, EpisodeFile.episode_id == Episode.id)
        .join(Season, Episode.season_id == Season.id)
        .filter(ShowProfile.series_id == series_id)
        .filter(Season.series_id == series_id)
        .filter(Season.season_number == season_number)
        .filter(SplitPointHistory.was_correct == True)
        .scalar()
    )
    return (accepted_count or 0) >= threshold


def is_show_auto_eligible(db: Session, series_id: int | None) -> bool:
    """Return whether accepted selections meet the threshold across a show."""
    if series_id is None:
        return False

    try:
        threshold = int(get_setting(db, "show_auto_threshold", 5))
    except (TypeError, ValueError):
        threshold = 5
    if threshold < 1:
        threshold = 5

    accepted_count = (
        db.query(func.count(SplitPointHistory.id))
        .join(ShowProfile, SplitPointHistory.show_profile_id == ShowProfile.id)
        .filter(ShowProfile.series_id == series_id)
        .filter(SplitPointHistory.was_correct == True)
        .scalar()
    )
    return (accepted_count or 0) >= threshold


def _global_auto_split(db: Session) -> bool:
    """Read global auto_split through the scanner accessor."""
    from services import scanner

    return bool(scanner.get_setting(db, "auto_split", False))


def resolve_auto_split_for_job(db: Session, job) -> bool:
    """Resolve auto-split for a job using profile mode, season history, or global."""
    series_id, season_number = season_identity_for_job(db, job)
    if series_id is None:
        return _global_auto_split(db)

    profile = (
        db.query(ShowProfile)
        .filter(ShowProfile.series_id == series_id)
        .one_or_none()
    )
    if profile is not None:
        if profile.auto_split_enabled == 1:
            return True
        if profile.auto_split_enabled == -1:
            return False

    if season_number is not None and is_season_auto_eligible(
        db, series_id, season_number
    ):
        return True
    if is_show_auto_eligible(db, series_id):
        return True
    return _global_auto_split(db)


def fraction(selected_time, total_duration) -> float | None:
    """Return the selected split point as a fraction of total duration."""
    values = (selected_time, total_duration)
    if any(
        value is None or isinstance(value, bool) or not isinstance(value, Real)
        or not math.isfinite(value)
        for value in values
    ):
        return None
    if total_duration <= 0:
        return None
    return selected_time / total_duration


def record_split_selection(db: Session, job, selected_time, method: str):
    """Append one history row for an approved or overridden split point."""
    series_id = series_id_for_job(db, job)
    if series_id is None:
        return None

    total_duration = None
    if job.episode_file_id:
        episode_file = db.get(EpisodeFile, job.episode_file_id)
        if episode_file is not None:
            total_duration = episode_file.duration_seconds

    profile = get_or_create_profile(db, series_id)
    history = SplitPointHistory(
        show_profile_id=profile.id,
        split_job_id=job.id,
        selected_time=selected_time,
        total_duration=total_duration,
        fraction=fraction(selected_time, total_duration),
        method=method,
        was_correct=True,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history
