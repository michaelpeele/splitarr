from services import detector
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


def test_black_frames_decode_only_the_window_and_shift_timestamps(monkeypatch):
    seen = {}

    class Result:
        returncode = 0
        stderr = "black_start:300.5 black_end:301.5 black_duration:1.0"

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        return Result()

    monkeypatch.setattr(detector.subprocess, "run", fake_run)

    points = detector.detect_black_frames("x.mkv", start=250.0, length=500.0)
    assert points == [551.0]
    cmd = seen["cmd"]
    assert cmd[cmd.index("-ss") + 1] == "250.0"
    assert cmd[cmd.index("-t") + 1] == "500.0"


def test_black_frames_scan_without_a_window_by_default(monkeypatch):
    seen = {}

    class Result:
        returncode = 0
        stderr = "black_start:700.0 black_end:701.0 black_duration:1.0"

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        return Result()

    monkeypatch.setattr(detector.subprocess, "run", fake_run)

    assert detector.detect_black_frames("x.mkv") == [700.5]
    assert "-ss" not in seen["cmd"]
    assert "-t" not in seen["cmd"]


def test_detect_split_points_scans_middle_then_falls_back_to_whole_file(monkeypatch):
    calls = []

    monkeypatch.setattr(detector, "detect_chapters", lambda path: [])

    def fake_black(path, start=None, length=None, **kwargs):
        calls.append(("black", start, length))
        return []

    def fake_silence(path, start=None, length=None, **kwargs):
        calls.append(("silence", start, length))
        return []

    monkeypatch.setattr(detector, "detect_black_frames", fake_black)
    monkeypatch.setattr(detector, "detect_silence", fake_silence)

    result = detector.detect_split_points("x.mkv", duration=1000.0)

    assert result == {"method": "none", "points": []}
    assert calls == [
        ("black", 250.0, 500.0),
        ("silence", 250.0, 500.0),
        ("black", None, None),
        ("silence", None, None),
    ]


def test_detect_split_points_stops_after_a_mid_band_hit(monkeypatch):
    calls = []

    monkeypatch.setattr(detector, "detect_chapters", lambda path: [])

    def fake_black(path, start=None, length=None, **kwargs):
        calls.append(("black", start, length))
        return [480.0] if start is not None else []

    monkeypatch.setattr(detector, "detect_black_frames", fake_black)
    monkeypatch.setattr(
        detector,
        "detect_silence",
        lambda path, start=None, length=None, **kwargs: calls.append(("silence", start, length)) or [],
    )

    result = detector.detect_split_points("x.mkv", duration=1000.0)

    assert result == {"method": "blackframe", "points": [480.0]}
    assert calls == [("black", 250.0, 500.0)]
