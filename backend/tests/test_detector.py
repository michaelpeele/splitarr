from services.detector import rank_split_points


def test_rank_prefers_points_near_midpoint():
    points = [50, 480, 520, 900]
    assert rank_split_points(points, 1000) == [480, 520]


def test_rank_filters_outro_and_intro_when_band_required():
    assert rank_split_points([50, 900], 1000) == []


def test_rank_fallback_keeps_valid_points():
    assert rank_split_points([50, 900], 1000, require_band=False) == [900, 50]


def test_rank_deduplicates_near_identical_points():
    assert rank_split_points([500.0, 500.4, 501.2], 1000) == [500.0, 501.2]


def test_rank_rejects_invalid_timestamps():
    assert rank_split_points([0, -5, 1000, 1200], 1000) == []


def test_rank_requires_duration():
    assert rank_split_points([500], 0) == []
