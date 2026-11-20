"""Database-backed threshold lookup around the pure runtime heuristic."""
from typing import Optional

from sqlalchemy.orm import Session

from models import Season, Series
from services.runtime_heuristic import (
    DEFAULT_MIN_DELTA_MINUTES,
    DEFAULT_MULTIPLIER,
    ResolvedThreshold,
    ThresholdOverrides,
    ThresholdValues,
    positive_number,
    resolve_threshold as resolve_threshold_values,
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
