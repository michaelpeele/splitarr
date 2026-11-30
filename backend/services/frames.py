"""
Frame extraction and serving for the review UI.

Frames are extracted around a split candidate and stored under
``<DATA_DIR>/frames`` as ``job<id>_<NN>.jpg``. The token used in URLs is the
file's basename, which is validated before serving so the endpoint can never
escape the frames directory.
"""
import json
import os
import re
from typing import List, Dict

from database import DATA_DIR
from services.detector import extract_frames_around

_TOKEN_RE = re.compile(r"^job\d+_.*\.jpg$")


def _frames_dir() -> str:
    d = os.path.join(DATA_DIR, "frames")
    os.makedirs(d, exist_ok=True)
    return d


def _manifest_path(job_id: int) -> str:
    return os.path.join(_frames_dir(), f"job{job_id}.json")


def _cached_frames(job_id: int, center_time: float) -> List[Dict[str, object]]:
    """Frames already extracted for this exact split point, if any.

    Extracting a strip costs one ffmpeg seek per frame, which is seconds per
    page load on network storage, so a matching strip is reused.
    """
    path = _manifest_path(job_id)
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        saved_center = float(data.get("center"))
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    if abs(saved_center - float(center_time)) > 0.01:
        return []

    frames = []
    for entry in data.get("frames", []):
        name = entry.get("file")
        if not name or not os.path.isfile(os.path.join(_frames_dir(), name)):
            return []
        frames.append({"timestamp": entry["timestamp"], "url": f"/api/v1/frames/{name}"})
    return frames


def get_or_extract_frames(
    job_id: int,
    source_path: str,
    center_time: float,
    before_sec: float = 6.0,
    after_sec: float = 6.0,
    interval: float = 2.0,
) -> List[Dict[str, object]]:
    """
    Extract a strip of frames around ``center_time`` and return them as
    ``[{"timestamp": float, "url": str}, ...]``.
    """
    cached = _cached_frames(job_id, center_time)
    if cached:
        return cached

    out_dir = _frames_dir()
    frames = extract_frames_around(
        source_path,
        center_time,
        before_sec=before_sec,
        after_sec=after_sec,
        interval=interval,
        output_dir=out_dir,
        prefix=f"job{job_id}",
    )
    kept = [f for f in frames if os.path.isfile(f["path"])]
    if kept:
        try:
            with open(_manifest_path(job_id), "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "center": center_time,
                        "frames": [
                            {"timestamp": f["timestamp"], "file": os.path.basename(f["path"])}
                            for f in kept
                        ],
                    },
                    handle,
                )
        except OSError:
            pass
    return [
        {"timestamp": f["timestamp"], "url": f"/api/v1/frames/{os.path.basename(f['path'])}"}
        for f in kept
    ]


def frame_path(token: str):
    """Resolve a frame token to a safe file path, or None if invalid/missing."""
    if not _TOKEN_RE.match(token or ""):
        return None
    candidate = os.path.abspath(os.path.join(_frames_dir(), token))
    if not candidate.startswith(os.path.abspath(_frames_dir()) + os.sep):
        return None
    if not os.path.isfile(candidate):
        return None
    return candidate
