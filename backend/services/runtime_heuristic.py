"""Pure runtime double-episode heuristic and threshold resolution.

No database, network, or file access lives here. Callers supply values from
settings, show/season overrides, and a probed file duration.
"""
from dataclasses import dataclass
from math import isfinite
from statistics import median
from typing import Optional

DEFAULT_MULTIPLIER = 1.5
DEFAULT_MIN_DELTA_MINUTES = 5.0

# A runtime sample is trusted only when it has enough episodes and its values
# are close enough together. Children's shows usually have one episode length,
# so agreeing TMDB runtimes can stand in for episodes that have no runtime.
BASELINE_MIN_SAMPLE = 3
BASELINE_MAX_SPREAD = 1.2


@dataclass(frozen=True)
class ThresholdValues:
    multiplier: float = DEFAULT_MULTIPLIER
    min_delta_minutes: float = DEFAULT_MIN_DELTA_MINUTES


@dataclass(frozen=True)
class ThresholdOverrides:
    multiplier: Optional[float] = None
    min_delta_minutes: Optional[float] = None


@dataclass(frozen=True)
class ResolvedThreshold:
    multiplier: float
    min_delta_minutes: float
    multiplier_source: str
    min_delta_minutes_source: str

    def api_fields(self) -> dict:
        """Fields shared by threshold endpoints and library show responses."""
        return {
            "runtime_multiplier": self.multiplier,
            "runtime_min_delta_minutes": self.min_delta_minutes,
            "runtime_multiplier_source": self.multiplier_source,
            "runtime_min_delta_minutes_source": self.min_delta_minutes_source,
        }


@dataclass(frozen=True)
class RuntimeFlag:
    potential_double: bool
    reason: str


def positive_number(value, default=None) -> Optional[float]:
    """Return a finite positive float, or `default` for missing/invalid input."""
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not isfinite(number) or number <= 0:
        return default
    return number


def resolve_threshold(
    global_values: ThresholdValues,
    show: Optional[ThresholdOverrides] = None,
    season: Optional[ThresholdOverrides] = None,
) -> ResolvedThreshold:
    """Resolve each threshold field independently: season > show > global."""
    global_multiplier = positive_number(
        global_values.multiplier, DEFAULT_MULTIPLIER
    )
    global_delta = positive_number(
        global_values.min_delta_minutes, DEFAULT_MIN_DELTA_MINUTES
    )

    values = {}
    sources = {}
    for field, global_value in (
        ("multiplier", global_multiplier),
        ("min_delta_minutes", global_delta),
    ):
        season_value = (
            positive_number(getattr(season, field))
            if season is not None
            else None
        )
        show_value = (
            positive_number(getattr(show, field))
            if show is not None
            else None
        )
        if season_value is not None:
            values[field] = season_value
            sources[field] = "season"
        elif show_value is not None:
            values[field] = show_value
            sources[field] = "show"
        else:
            values[field] = global_value
            sources[field] = "global"

    return ResolvedThreshold(
        multiplier=values["multiplier"],
        min_delta_minutes=values["min_delta_minutes"],
        multiplier_source=sources["multiplier"],
        min_delta_minutes_source=sources["min_delta_minutes"],
    )


def sample_baseline(values) -> Optional[float]:
    """Median runtime when a sample is large enough and consistent, else None."""
    numbers = [
        number
        for number in (positive_number(value) for value in values or ())
        if number is not None
    ]
    if len(numbers) < BASELINE_MIN_SAMPLE:
        return None
    if max(numbers) / min(numbers) > BASELINE_MAX_SPREAD:
        return None
    return float(median(numbers))


def evaluate_runtime(
    duration_seconds,
    runtime_minutes,
    multiplier: float = DEFAULT_MULTIPLIER,
    min_delta_minutes: float = DEFAULT_MIN_DELTA_MINUTES,
) -> RuntimeFlag:
    """Flag a file only when it is both much longer and sufficiently longer."""
    runtime = positive_number(runtime_minutes)
    duration = positive_number(duration_seconds)
    if runtime is None:
        return RuntimeFlag(False, "missing_runtime")
    if duration is None:
        return RuntimeFlag(False, "missing_duration")

    valid_multiplier = positive_number(multiplier, DEFAULT_MULTIPLIER)
    valid_delta = positive_number(min_delta_minutes, DEFAULT_MIN_DELTA_MINUTES)
    expected_seconds = runtime * valid_multiplier * 60.0
    delta_minutes = (duration / 60.0) - runtime

    if duration > expected_seconds:
        if delta_minutes >= valid_delta:
            return RuntimeFlag(True, "above_threshold")
        return RuntimeFlag(False, "below_min_delta")
    return RuntimeFlag(False, "below_multiplier")
