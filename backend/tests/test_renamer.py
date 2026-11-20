import os

import pytest

from services.renamer import is_dual_episode, parse_filename, rename_output_files


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("Show.Name.S01E01E02.mkv", ("Show Name", 1, [1, 2])),
        ("Show.Name.S01E01-E02.mkv", ("Show Name", 1, [1, 2])),
        ("Show.Name.S01E01-02.mkv", ("Show Name", 1, [1, 2])),
        ("Show.Name.S01E0102.mkv", ("Show Name", 1, [1, 2])),
        ("Show.Name.S01E01.mkv", ("Show Name", 1, [1])),
        (
            "Curious George - S01E01-02 - Curious George Flies A Kite + From Scratch WEBRip-1080p.mkv",
            ("Curious George", 1, [1, 2]),
        ),
        ("Some Show (2020) S02E05-E06 1080p WEB-DL.mkv", ("Some Show (2020)", 2, [5, 6])),
    ],
)
def test_parse_filename(filename, expected):
    assert parse_filename(filename) == expected


@pytest.mark.parametrize(
    "filename",
    [
        "Not an episode.mkv",
        "Show.S01.mkv",
        "Show.E01E02.mkv",
        "Show.S01E01E02E03.mkv",
    ],
)
def test_parse_filename_rejects_invalid(filename):
    assert parse_filename(filename) is None


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("Show.S01E01E02.mkv", True),
        ("Show.S01E01-E02.mkv", True),
        ("Show.S01E01.mkv", False),
        ("Not an episode.mkv", False),
    ],
)
def test_is_dual_episode(filename, expected):
    assert is_dual_episode(filename) is expected


def test_rename_output_files_uses_source_extension(tmp_path):
    part1 = tmp_path / ".source.part1.mp4"
    part2 = tmp_path / ".source.part2.mp4"
    part1.write_bytes(b"one")
    part2.write_bytes(b"two")

    result = rename_output_files(
        str(part1),
        str(part2),
        "Show.Name.S01E01E02.mp4",
        str(tmp_path / "Show.Name.S01E01E02.mp4"),
    )

    assert result == [
        str(tmp_path / "Show.Name.S01E01.mp4"),
        str(tmp_path / "Show.Name.S01E02.mp4"),
    ]
    assert os.path.exists(result[0])
    assert os.path.exists(result[1])


def test_rename_output_files_refuses_to_overwrite(tmp_path):
    part1 = tmp_path / ".source.part1.mkv"
    part2 = tmp_path / ".source.part2.mkv"
    part1.write_bytes(b"one")
    part2.write_bytes(b"two")
    (tmp_path / "Show.Name.S01E01.mkv").write_bytes(b"existing")

    with pytest.raises(FileExistsError):
        rename_output_files(
            str(part1),
            str(part2),
            "Show.Name.S01E01E02.mkv",
            str(tmp_path / "Show.Name.S01E01E02.mkv"),
        )

    # The source temporary files are left untouched so the caller can clean up.
    assert part1.exists()
    assert part2.exists()
