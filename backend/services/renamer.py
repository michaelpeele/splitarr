import os
import re
import shutil
from typing import Optional, Tuple, List

# Match a season/episode marker anywhere after the title, and ignore trailing
# release tags ("WEBRip-1080p", episode titles, etc.).
#
# Supported forms:
#   Show.S01E01E02.mkv          -> episodes [1, 2]
#   Show.S01E01-E02.mkv         -> episodes [1, 2]
#   Show.S01E01-02.mkv          -> episodes [1, 2]
#   Show.S01E0102.mkv           -> episodes [1, 2]
#   Show.S01E01.mkv             -> episodes [1]
_SXXEYY_RE = re.compile(
    r'^(?P<title>.+?)[\s._-]+'
    r'S(?P<season>\d{1,2})'
    r'E(?P<ep1>\d{1,4})'
    r'(?:(?P<sep>E|-E|-)(?P<ep2>\d{1,4}))?'
    r'(?=$|[\s._-])',
    re.IGNORECASE,
)

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*]')


def _clean_title(value: str) -> str:
    value = value.replace('.', ' ').replace('_', ' ')
    value = re.sub(r'\s+', ' ', value)
    value = _INVALID_FILENAME_CHARS.sub('', value)
    return value.strip(' -')


def parse_filename(filename: str) -> Optional[Tuple[str, int, List[int]]]:
    """
    Extract series title, season, and episode numbers from a filename.

    Returns None when there is no plausible title + season/episode marker.
    """
    stem = os.path.splitext(os.path.basename(filename))[0]
    match = _SXXEYY_RE.match(stem.strip())
    if not match:
        return None

    title = _clean_title(match.group('title'))
    if not title:
        return None

    season = int(match.group('season'))
    ep1_raw = match.group('ep1')
    ep2_raw = match.group('ep2')

    if ep2_raw is not None:
        episodes = [int(ep1_raw), int(ep2_raw)]
    elif len(ep1_raw) == 4:
        # Compact form: S01E0102 -> E01 + E02
        episodes = [int(ep1_raw[:2]), int(ep1_raw[2:])]
    else:
        episodes = [int(ep1_raw)]

    return title, season, episodes


def covered_episode_count(filename: str) -> int:
    """How many episodes a filename claims to hold (0 when unparseable)."""
    info = parse_filename(filename)
    return len(info[2]) if info else 0


def is_dual_episode(filename: str) -> bool:
    """Check if filename indicates multiple episodes in one file."""
    info = parse_filename(filename)
    if not info:
        return False
    return len(info[2]) >= 2


def _output_name(title: str, season: int, episode: int, ext: str) -> str:
    base = title.replace(' ', '.').replace('..', '.')
    return f"{base}.S{season:02d}E{episode:02d}{ext}"


def rename_output_files(
    part1_path: str,
    part2_path: str,
    original_filename: str,
    source_path: str,
    output_dir: Optional[str] = None,
) -> List[str]:
    """
    Rename output parts to Sonarr-compatible naming.

    Raises FileExistsError if either target already exists. The caller is
    responsible for cleaning up temporary split files on failure.
    """
    info = parse_filename(original_filename)
    if not info:
        return [part1_path, part2_path]

    title, season, episodes = info
    if len(episodes) < 2:
        return [part1_path, part2_path]

    ep1, ep2 = sorted(episodes[:2])
    ext = os.path.splitext(source_path)[1].lower() or '.mkv'
    target_dir = output_dir or os.path.dirname(part1_path)
    os.makedirs(target_dir, exist_ok=True)

    part1_new = os.path.join(target_dir, _output_name(title, season, ep1, ext))
    part2_new = os.path.join(target_dir, _output_name(title, season, ep2, ext))

    for target in (part1_new, part2_new):
        if os.path.exists(target):
            raise FileExistsError(f"Output file already exists: {target}")

    shutil.move(part1_path, part1_new)
    try:
        shutil.move(part2_path, part2_new)
    except Exception:
        # Do not leave a half-renamed job behind.
        if os.path.exists(part1_new):
            shutil.move(part1_new, part1_path)
        raise

    return [part1_new, part2_new]
