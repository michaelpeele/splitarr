"""Database-backed threshold lookup around the pure runtime heuristic."""
import os
from typing import Optional

from sqlalchemy.orm import Session

from models import Season, Series
from services.renamer import covered_episode_count
from services.runtime_heuristic import (
    DEFAULT_MIN_DELTA_MINUTES,
    DEFAULT_MULTIPLIER,
    ResolvedThreshold,
    ThresholdOverrides,
    ThresholdValues,
    positive_number,
    resolve_threshold as resolve_threshold_values,
    sample_baseline,
)
from services.settings_store import get_setting

RUNTIME_MULTIPLIER_KEY = "runtime_multiplier"
RUNTIME_MIN_DELTA_KEY = "runtime_min_delta_minutes"

GLOBAL_THRESHOLD_DEFAULTS = {
    RUNTIME_MULTIPLIER_KEY: DEFAULT_MULTIPLIER,
    RUNTIME_MIN_DELTA_KEY: DEFAULT_MIN_DELTA_MINUTES,
}


def get_global_threshold(db: Session) -> ThresholdValues:
    """Read global settings, falling back to defaults for invalid values."""
    return ThresholdValues(
        multiplier=positive_number(
            get_setting(db, RUNTIME_MULTIPLIER_KEY, DEFAULT_MULTIPLIER),
            DEFAULT_MULTIPLIER,
        ),
        min_delta_minutes=positive_number(
            get_setting(db, RUNTIME_MIN_DELTA_KEY, DEFAULT_MIN_DELTA_MINUTES),
            DEFAULT_MIN_DELTA_MINUTES,
        ),
    )


def sampled_baseline_for_season(season: Season) -> Optional[float]:
    """Infer one episode length from this season, falling back to the show.

    Used when an episode has no TMDB runtime of its own. Returns None unless
    the sample is large enough and consistent, so mixed-length shows are never
    judged from an unrelated episode.
    """
    baseline = sample_baseline(episode.runtime_minutes for episode in season.episodes)
    if baseline is not None:
        return baseline

    series = season.series
    if series is None:
        return None
    return sample_baseline(
        episode.runtime_minutes
        for show_season in series.seasons
        for episode in show_season.episodes
    )


def _covered_count(file_path: str) -> int:
    """Episodes a file holds according to its filename (at least one)."""
    return max(1, covered_episode_count(os.path.basename(file_path or "")))


def measured_baseline_for_season(season: Season) -> Optional[float]:
    """Median per-episode length measured from the season's own files.

    A file's duration is divided by the episode count in its filename, so a
    two-episode file contributes one episode's length. The media itself is the
    best evidence of what one episode runs, and it is available even when TMDB
    has no runtime for most episodes.
    """
    minutes = []
    for episode in season.episodes:
        for file in episode.files:
            duration = positive_number(file.duration_seconds)
            if duration is None:
                continue
            minutes.append(duration / 60.0 / _covered_count(file.file_path))
    return sample_baseline(minutes)


def runtime_baseline_for_season(
    season: Season,
) -> tuple[Optional[float], Optional[str]]:
    """Baseline for episodes without a usable runtime, plus where it came from."""
    measured = measured_baseline_for_season(season)
    if measured is not None:
        return measured, "measured"

    sampled = sampled_baseline_for_season(season)
    if sampled is not None:
        return sampled, "tmdb"
    return None, None


def resolve_threshold_for_scope(
    db: Session,
    *,
    series: Optional[Series] = None,
    season: Optional[Season] = None,
    global_values: Optional[ThresholdValues] = None,
) -> ResolvedThreshold:
    """Resolve the effective threshold for a show or one of its seasons."""
    if season is not None and series is None:
        series = season.series

    show_overrides = None
    if series is not None:
        show_overrides = ThresholdOverrides(
            multiplier=getattr(series, RUNTIME_MULTIPLIER_KEY, None),
            min_delta_minutes=getattr(series, RUNTIME_MIN_DELTA_KEY, None),
        )

    season_overrides = None
    if season is not None:
        season_overrides = ThresholdOverrides(
            multiplier=getattr(season, RUNTIME_MULTIPLIER_KEY, None),
            min_delta_minutes=getattr(season, RUNTIME_MIN_DELTA_KEY, None),
        )

    values = global_values if global_values is not None else get_global_threshold(db)
    return resolve_threshold_values(values, show_overrides, season_overrides)
