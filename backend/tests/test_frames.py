import os

from services import frames


def _fake_extractor(calls):
    def extract(source_path, center_time, **kwargs):
        calls.append(center_time)
        out = []
        for index in range(3):
            path = os.path.join(kwargs["output_dir"], f"{kwargs['prefix']}_{index:02d}.jpg")
            with open(path, "wb") as handle:
                handle.write(b"x")
            out.append({"timestamp": center_time - 2 + index, "path": path})
        return out

    return extract


def test_frames_are_reused_for_the_same_split_point(tmp_path, monkeypatch):
    monkeypatch.setattr(frames, "DATA_DIR", str(tmp_path))
    calls = []
    monkeypatch.setattr(frames, "extract_frames_around", _fake_extractor(calls))

    first = frames.get_or_extract_frames(7, "/media/x.mkv", 100.0)
    second = frames.get_or_extract_frames(7, "/media/x.mkv", 100.0)

    assert len(calls) == 1, calls
    assert first == second
    assert [entry["timestamp"] for entry in first] == [98.0, 99.0, 100.0]


def test_a_new_split_point_re_extracts_the_strip(tmp_path, monkeypatch):
    monkeypatch.setattr(frames, "DATA_DIR", str(tmp_path))
    calls = []
    monkeypatch.setattr(frames, "extract_frames_around", _fake_extractor(calls))

    frames.get_or_extract_frames(7, "/media/x.mkv", 100.0)
    moved = frames.get_or_extract_frames(7, "/media/x.mkv", 50.0)

    assert len(calls) == 2, calls
    assert [entry["timestamp"] for entry in moved] == [48.0, 49.0, 50.0]


def test_a_missing_frame_file_forces_a_re_extract(tmp_path, monkeypatch):
    monkeypatch.setattr(frames, "DATA_DIR", str(tmp_path))
    calls = []
    monkeypatch.setattr(frames, "extract_frames_around", _fake_extractor(calls))

    frames.get_or_extract_frames(7, "/media/x.mkv", 100.0)
    os.remove(os.path.join(tmp_path, "frames", "job7_01.jpg"))
    frames.get_or_extract_frames(7, "/media/x.mkv", 100.0)

    assert len(calls) == 2, calls
