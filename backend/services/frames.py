"""
Frame extraction and serving for the review UI.

Frames are extracted around a split candidate and stored under
``<DATA_DIR>/frames`` as ``job<id>_<NN>.jpg``. The token used in URLs is the
file's basename, which is validated before serving so the endpoint can never
escape the frames directory.
"""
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
    return [
        {"timestamp": f["timestamp"], "url": f"/api/v1/frames/{os.path.basename(f['path'])}"}
        for f in frames
        if os.path.isfile(f["path"])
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
