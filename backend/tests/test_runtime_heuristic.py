"""Pure runtime threshold resolution and double-episode heuristic tests."""
from services.runtime_heuristic import (
    DEFAULT_MIN_DELTA_MINUTES,
    DEFAULT_MULTIPLIER,
    RuntimeFlag,
    ThresholdOverrides,
    ThresholdValues,
    evaluate_runtime,
    positive_number,
    resolve_threshold,
)


def test_defaults_match_approved_rule():
    assert DEFAULT_MULTIPLIER == 1.5
    assert DEFAULT_MIN_DELTA_MINUTES == 5.0


def test_missing_runtime_is_skipped():
    result = evaluate_runtime(3600, None)
    assert result == RuntimeFlag(False, "missing_runtime")


def test_missing_duration_is_skipped():
    result = evaluate_runtime(None, 20)
    assert result == RuntimeFlag(False, "missing_duration")


def test_nonpositive_values_are_skipped():
    assert not evaluate_runtime(3600, 0).potential_double
    assert not evaluate_runtime(0, 20).potential_double
    assert not evaluate_runtime(-60, 20).potential_double
    assert not evaluate_runtime(3600, -5).potential_double


def test_below_threshold_is_not_flagged():
    # 29 minutes is under 1.5x of a 20-minute episode.
    assert not evaluate_runtime(29 * 60, 20).potential_double


def test_equal_multiplier_is_not_flagged():
    # 30 minutes is exactly 1.5x, so the strict multiplier test fails.
    result = evaluate_runtime(30 * 60, 20)
    assert not result.potential_double
    assert result.reason == "below_multiplier"


def test_tiny_delta_guard_blocks_small_overshoot():
    # 32 minutes clears 1.5x but is only 12 minutes longer.
    result = evaluate_runtime(32 * 60, 20, min_delta_minutes=15)
    assert not result.potential_double
    assert result.reason == "below_min_delta"


def test_normal_double_is_flagged():
    result = evaluate_runtime(40 * 60, 20)
    assert result.potential_double
    assert result.reason == "above_threshold"


def test_delta_boundary_is_inclusive():
    result = evaluate_runtime(25 * 60, 20, multiplier=1.1, min_delta_minutes=5)
    assert result.potential_double


def test_global_threshold_used_when_no_overrides():
    resolved = resolve_threshold(ThresholdValues(2.0, 12.0))
    assert (resolved.multiplier, resolved.min_delta_minutes) == (2.0, 12.0)
    assert resolved.multiplier_source == "global"
    assert resolved.min_delta_minutes_source == "global"


def test_inheritance_is_field_by_field():
    resolved = resolve_threshold(
        ThresholdValues(2.0, 12.0),
        ThresholdOverrides(multiplier=1.8),
        ThresholdOverrides(min_delta_minutes=7.0),
    )
    assert resolved.multiplier == 1.8
    assert resolved.min_delta_minutes == 7.0
    assert resolved.multiplier_source == "show"
    assert resolved.min_delta_minutes_source == "season"


def test_season_override_wins_over_show_override():
    resolved = resolve_threshold(
        ThresholdValues(2.0, 12.0),
        ThresholdOverrides(multiplier=1.8, min_delta_minutes=9.0),
        ThresholdOverrides(multiplier=1.6),
    )
    assert resolved.multiplier == 1.6
    assert resolved.multiplier_source == "season"
    assert resolved.min_delta_minutes == 9.0
    assert resolved.min_delta_minutes_source == "show"


def test_invalid_override_falls_back_to_parent():
    resolved = resolve_threshold(
        ThresholdValues(2.0, 12.0),
        ThresholdOverrides(multiplier=0),
        ThresholdOverrides(min_delta_minutes=float("nan")),
    )
    assert resolved.multiplier == 2.0
    assert resolved.multiplier_source == "global"
    assert resolved.min_delta_minutes == 12.0
    assert resolved.min_delta_minutes_source == "global"


def test_positive_number_rejects_non_finite_and_booleans():
    assert positive_number("2.5") == 2.5
    assert positive_number(float("inf")) is None
    assert positive_number(-1) is None
    assert positive_number(True) is None
