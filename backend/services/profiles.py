"""Show-level split preference profiles and split-point history."""
import math
from numbers import Real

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





def _global_auto_split(db: Session) -> bool:
    """Read global auto_split through the scanner accessor."""
    from services import scanner

    return bool(scanner.get_setting(db, "auto_split", False))


def resolve_auto_split_for_job(db: Session, job) -> bool:
    """Resolve auto-split for a job; opting in is always explicit.

    Accepted split-point history is advisory only. It used to switch splitting
    on by itself once a season or show passed its threshold, which silently
    overrode the manual setting after enough approvals; now only the global
    switch or an explicit per-show "Always split" turns splitting on.
    """
    series_id, _ = season_identity_for_job(db, job)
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
