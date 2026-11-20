import os
import subprocess
from typing import List, Optional

from sqlalchemy.orm import Session

from database import SessionLocal
from models import MediaFile, SplitJob
from services.detector import probe_duration
from services.renamer import rename_output_files
from services.settings_store import get_setting


def _remove_files(paths: List[str]) -> None:
    for path in paths:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def _ffmpeg_error(stderr: str) -> str:
    stderr = (stderr or "").strip()
    return stderr[-2000:] if stderr else "ffmpeg failed without stderr output"


def _run_split(db: Session, job_id: int) -> bool:
    job = db.get(SplitJob, job_id)
    if not job:
        return False

    temp_paths: List[str] = []
    try:
        if job.selected_point is None:
            raise ValueError("No split point selected")

        split_point = float(job.selected_point)
        source = job.source_path
        if not source or not os.path.exists(source):
            raise FileNotFoundError(f"Source file not found: {source}")

        duration = probe_duration(source)
        if split_point <= 0:
            raise ValueError("Split point must be greater than 0 seconds")
        if split_point >= duration - 0.5:
            raise ValueError(
                f"Split point {split_point:.3f}s is outside the media duration ({duration:.3f}s)"
            )

        configured_output = get_setting(db, "output_folder", "") or os.getenv("OUTPUT_DIR", "")
        output_dir = str(configured_output).strip() if configured_output else ""
        output_dir = os.path.abspath(os.path.expanduser(output_dir)) if output_dir else os.path.dirname(source)
        os.makedirs(output_dir, exist_ok=True)

        base, ext = os.path.splitext(os.path.basename(source))
        temp1 = os.path.join(output_dir, f".{base}.part1{ext}")
        temp2 = os.path.join(output_dir, f".{base}.part2{ext}")
        temp_paths = [temp1, temp2]
        _remove_files(temp_paths)

        # Lossless cuts. Part 2 uses output seeking so the first frames after
        # the split point are not skipped to the previous keyframe.
        cmd1 = [
            "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", source,
            "-map", "0", "-c", "copy", "-t", f"{split_point:.3f}",
            "-avoid_negative_ts", "make_zero",
            temp1,
        ]
        result1 = subprocess.run(cmd1, capture_output=True, text=True)
        if result1.returncode != 0:
            raise RuntimeError(f"ffmpeg part 1 failed: {_ffmpeg_error(result1.stderr)}")

        cmd2 = [
            "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", source,
            "-map", "0", "-c", "copy", "-ss", f"{split_point:.3f}",
            "-avoid_negative_ts", "make_zero",
            temp2,
        ]
        result2 = subprocess.run(cmd2, capture_output=True, text=True)
        if result2.returncode != 0:
            raise RuntimeError(f"ffmpeg part 2 failed: {_ffmpeg_error(result2.stderr)}")

        final_paths = rename_output_files(
            temp1,
            temp2,
            job.original_filename or os.path.basename(source),
            source,
            output_dir=output_dir,
        )

        part_durations = (split_point, max(0.0, duration - split_point))
        for index, final_path in enumerate(final_paths):
            media = MediaFile(
                split_job_id=job.id,
                episode_file_id=job.episode_file_id,
                final_path=final_path,
                file_size=os.path.getsize(final_path) if os.path.exists(final_path) else None,
                duration_seconds=part_durations[index] if index < len(part_durations) else None,
            )
            db.add(media)

        job.status = "completed"
        job.error_message = None
        db.commit()
        return True

    except Exception as exc:
        _remove_files(temp_paths)
        db.rollback()
        failed_job = db.get(SplitJob, job_id)
        if failed_job:
            failed_job.status = "failed"
            failed_job.error_message = str(exc)
            db.commit()
        return False


def run_split(job_id: int, db: Optional[Session] = None) -> bool:
    """
    Execute a split job. When called from a background task, the job opens its
    own session; request-scoped sessions must not cross thread boundaries.
    """
    own_session = db is None
    session = db or SessionLocal()
    try:
        return _run_split(session, job_id)
    finally:
        if own_session:
            session.close()
