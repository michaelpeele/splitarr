import subprocess
import os
import re
import json
import math
from typing import List, Dict, Optional

# For a two-episode file, the episode boundary should be near the middle.
# Candidates outside this band are treated as intros/credits and are not used
# unless no in-band candidate exists anywhere.
MIN_CANDIDATE_FRACTION = 0.25
MAX_CANDIDATE_FRACTION = 0.75
TARGET_FRACTION = 0.5
MAX_CANDIDATES = 12


def probe_duration(file_path: str) -> float:
    """Get duration of media file in seconds."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", file_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(f"ffprobe failed: {result.stderr}")
    info = json.loads(result.stdout)
    return float(info["format"]["duration"])


def probe_file_info(file_path: str) -> dict:
    """Get full probed info about a file: duration, size, streams."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", "-show_streams", file_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(f"ffprobe failed: {result.stderr}")
    return json.loads(result.stdout)


def detect_chapters(file_path: str) -> List[float]:
    """Detect chapter start times. Returns list of start times > 0."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_chapters", file_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return []
    data = json.loads(result.stdout)
    points = []
    for ch in data.get("chapters", []):
        start_time = float(ch["start_time"])
        if start_time > 0:
            points.append(start_time)
    return points


def _window_args(start: Optional[float], length: Optional[float]) -> List[str]:
    """Input-seek arguments that restrict decoding to one part of the file."""
    args: List[str] = []
    if start is not None:
        args += ["-ss", str(float(start))]
    if length is not None:
        args += ["-t", str(float(length))]
    return args


def detect_black_frames(
    file_path: str,
    black_duration: float = 0.5,
    pix_th: float = 0.10,
    start: Optional[float] = None,
    length: Optional[float] = None,
) -> List[float]:
    """
    Use ffmpeg blackdetect to find black segments.
    Returns middle of each black segment as candidate split point.

    ``start``/``length`` bound the decode to one window of the file. ffmpeg
    reports timestamps relative to the seek point, so the offset is added
    back.
    """
    cmd = ["ffmpeg", "-hide_banner", *_window_args(start, length), "-i", file_path,
           "-vf", f"blackdetect=d={black_duration}:pix_th={pix_th}",
           "-an", "-f", "null", "-"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    stderr = result.stderr

    pattern = re.compile(r"black_start:([\d.]+).*?black_end:([\d.]+).*?black_duration:([\d.]+)")
    offset = float(start or 0.0)
    candidates = []
    for match in pattern.finditer(stderr):
        segment_start = float(match.group(1))
        duration = float(match.group(3))
        # Middle of black segment
        candidates.append(offset + segment_start + duration / 2)
    return candidates


def detect_silence(
    file_path: str,
    noise_db: float = -30,
    min_duration: float = 0.5,
    start: Optional[float] = None,
    length: Optional[float] = None,
) -> List[float]:
    """
    Use ffmpeg silencedetect as fallback detection.
    Returns silence_start times (offset back to absolute file time).
    """
    cmd = ["ffmpeg", "-hide_banner", *_window_args(start, length), "-i", file_path,
           "-af", f"silencedetect=noise={noise_db}dB:d={min_duration}",
           "-f", "null", "-"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    stderr = result.stderr

    pattern = re.compile(r"silence_start:([\d.]+)")
    offset = float(start or 0.0)
    return [offset + float(m) for m in pattern.findall(stderr)]


def rank_split_points(
    points: List[float],
    duration: float,
    require_band: bool = True,
) -> List[float]:
    """
    Normalize, de-duplicate, and rank candidates by closeness to the midpoint.

    With require_band=True, candidates outside 25%-75% of the duration are
    discarded. With require_band=False, all valid timestamps are kept (used as
    a last-resort fallback so the reviewer still gets something to inspect).
    """
    if not points or not duration or duration <= 0:
        return []

    valid = []
    for point in points:
        try:
            value = float(point)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(value):
            continue
        if value <= 0 or value >= duration:
            continue
        fraction = value / duration
        if require_band and not (MIN_CANDIDATE_FRACTION <= fraction <= MAX_CANDIDATE_FRACTION):
            continue
        valid.append(value)

    # Collapse near-identical detections (chapter and black-frame reasons can
    # report the same boundary within a second).
    unique: List[float] = []
    for value in sorted(valid):
        if not unique or abs(value - unique[-1]) > 1.0:
            unique.append(value)

    unique.sort(key=lambda value: (abs((value / duration) - TARGET_FRACTION), value))
    return unique[:MAX_CANDIDATES]


def detect_split_points(file_path: str, duration: Optional[float] = None) -> Dict[str, object]:
    """
    Run detection in order: chapters -> black frames -> silence.

    Each method is filtered to plausible two-episode boundaries first. If none
    of them produces an in-band candidate, all raw candidates are ranked as a
    final fallback.

    Returns:
        {'method': str, 'points': [float, ...]}
    """
    if duration is None:
        duration = probe_duration(file_path)

    band_start = duration * MIN_CANDIDATE_FRACTION
    band_length = duration * (MAX_CANDIDATE_FRACTION - MIN_CANDIDATE_FRACTION)

    chapters = detect_chapters(file_path)
    ranked = rank_split_points(chapters, duration, require_band=True)
    if ranked:
        return {"method": "chapters", "points": ranked}

    # Only the plausible boundary window is decoded first. Candidates outside
    # it are intros/credits that rank_split_points drops anyway, so this costs
    # half the decode time and finds the same split.
    band_scans = (
        ("blackframe", lambda: detect_black_frames(
            file_path, start=band_start, length=band_length
        )),
        ("silence", lambda: detect_silence(
            file_path, start=band_start, length=band_length
        )),
    )

    for method, scan in band_scans:
        ranked = rank_split_points(scan(), duration, require_band=True)
        if ranked:
            return {"method": method, "points": ranked}

    # Nothing usable in the middle: scan everything as a last resort so the
    # reviewer still gets candidates to inspect.
    fallback = list(chapters)
    fallback.extend(detect_black_frames(file_path))
    fallback.extend(detect_silence(file_path))
    ranked = rank_split_points(fallback, duration, require_band=False)
    if ranked:
        return {"method": "fallback", "points": ranked}

    return {"method": "none", "points": []}


def extract_frame(file_path: str, timestamp: float, output_path: str, width: int = 320) -> str:
    """
    Extract a single frame as an image at given timestamp.
    Returns the output path.
    """
    cmd = [
        "ffmpeg", "-y", "-hide_banner",
        "-ss", str(timestamp),
        "-i", file_path,
        "-frames:v", "1",
        "-vf", f"scale={width}:-1",
        output_path
    ]
    subprocess.run(cmd, capture_output=True)
    return output_path


def extract_frames_around(
    file_path: str,
    center_time: float,
    before_sec: float = 6.0,
    after_sec: float = 6.0,
    interval: float = 2.0,
    output_dir: Optional[str] = None,
    prefix: str = "frame"
) -> List[dict]:
    """
    Extract frames around a timestamp at regular intervals.
    Returns list of {timestamp, path} dicts.
    """
    if output_dir is None:
        raise ValueError("output_dir is required")
    os.makedirs(output_dir, exist_ok=True)
    frames = []
    t = max(0, center_time - before_sec)
    end = center_time + after_sec

    index = 0
    while t <= end:
        out_path = os.path.join(output_dir, f"{prefix}_{index:02d}.jpg")
        extract_frame(file_path, t, out_path)
        frames.append({"timestamp": round(t, 2), "path": out_path})
        t += interval
        index += 1

    return frames
