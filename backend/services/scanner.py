import json
import logging
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import List

from sqlalchemy.orm import Session

from database import SessionLocal
from models import EpisodeFile, ScanTask, SplitJob, WatchedFolder
from services.detector import detect_split_points, probe_file_info
from services.profiles import resolve_auto_split_for_job
from services.renamer import is_dual_episode
from services.settings_store import get_setting
from services.splitter import run_split

VIDEO_EXTENSIONS = {'.mkv', '.mp4', '.avi', '.mov', '.wmv', '.flv', '.webm', '.ts', '.m2ts'}

logger = logging.getLogger("splitarr.scanner")


def _resume_job_analyses(job_ids: list[int]) -> None:
    """Re-run interrupted analyses in one fresh session, one at a time.

    A queue can hold dozens of pending jobs. Starting a thread per job on
    restart ran that many ffmpeg blackdetect passes against the library at
    once, so a single worker drains them in order instead.
    """
    db = SessionLocal()
    try:
        for job_id in job_ids:
            job = db.get(SplitJob, job_id)
            if job is None or job.status != "analyzing":
                continue
            try:
                run_analysis(job, db)
            except Exception:
                logger.exception("Could not resume analysis for job %s", job_id)
    finally:
        db.close()


def resume_interrupted_analyses() -> int:
    """Restart analyses whose worker died with the previous process.

    Only ``analyzing`` rows are resumed: those had actually started probing
    when the process went away. ``pending`` means the job has not been analysed
    yet, and re-running it at every startup turned a deploy into an unrequested
    drain of the whole queue, so it waits for a user action instead.
    """
    db = SessionLocal()
    try:
        job_ids = [
            job_id
            for (job_id,) in db.query(SplitJob.id)
            .filter(SplitJob.status == "analyzing")
            .order_by(SplitJob.id)
            .all()
        ]
    finally:
        db.close()

    if job_ids:
        threading.Thread(
            target=_resume_job_analyses,
            args=(job_ids,),
            name="resume-analyses",
            daemon=True,
        ).start()
    return len(job_ids)


def recover_stranded_splits() -> int:
    """Return splits abandoned by a dead worker to the review queue.

    A split runs as an in-process thread, so recreating the container kills it
    while the row still says ``processing``. Nothing resumes that state and the
    queue treats it as live, so the episode could never be split again. The
    half-written outputs are ignored: the source file is still in place.
    """
    db = SessionLocal()
    try:
        jobs = (
            db.query(SplitJob)
            .filter(SplitJob.status == "processing")
            .order_by(SplitJob.id)
            .all()
        )
        for job in jobs:
            job.status = "awaiting_review"
            job.error_message = None
            job.updated_at = datetime.now()
        if jobs:
            db.commit()
        return len(jobs)
    finally:
        db.close()


def is_video_file(path: str) -> bool:
    return Path(path).suffix.lower() in VIDEO_EXTENSIONS


def get_watched_files(db: Session) -> List[str]:
    """Collect all video files from enabled watched folders."""
    folders = db.query(WatchedFolder).filter(WatchedFolder.enabled == True).all()
    files = []
    for folder in folders:
        root = folder.path
        if not os.path.isdir(root):
            continue
        if folder.recursive:
            for dirpath, _, filenames in os.walk(root):
                for fname in filenames:
                    fp = os.path.join(dirpath, fname)
                    if is_video_file(fp):
                        files.append(fp)
        else:
            for fname in os.listdir(root):
                fp = os.path.join(root, fname)
                if os.path.isfile(fp) and is_video_file(fp):
                    files.append(fp)
    return files


def _get_or_create_episode_file(db: Session, file_path: str) -> EpisodeFile:
    stat = os.stat(file_path)
    episode_file = db.query(EpisodeFile).filter(EpisodeFile.file_path == file_path).first()
    if episode_file:
        episode_file.file_size = stat.st_size
        episode_file.mtime = stat.st_mtime
        return episode_file

    episode_file = EpisodeFile(
        file_path=file_path,
        file_size=stat.st_size,
        mtime=stat.st_mtime,
    )
    db.add(episode_file)
    db.flush()
    return episode_file


def _mark_failed(db: Session, job_id: int, error: Exception) -> None:
    db.rollback()
    job = db.get(SplitJob, job_id)
    if job:
        job.status = "failed"
        job.error_message = str(error)
        db.commit()


def run_analysis(job: SplitJob, db: Session) -> None:
    """Probe duration and detect split points for a job."""
    job_id = job.id
    try:
        job.status = "analyzing"
        job.error_message = None
        db.commit()

        info = probe_file_info(job.source_path)
        duration = float(info["format"]["duration"])

        if job.episode_file_id:
            ep_file = db.get(EpisodeFile, job.episode_file_id)
            if ep_file:
                ep_file.duration_seconds = duration
                ep_file.last_probed_at = datetime.now()

        result = detect_split_points(job.source_path, duration)
        job.detection_method = result["method"]
        job.split_points_json = json.dumps(result["points"])

        auto_split = resolve_auto_split_for_job(db, job)
        if auto_split and job.expected_episodes == 2 and result["points"]:
            job.selected_point = result["points"][0]
            job.status = "processing"
            db.commit()
            # Run split asynchronously (not inside the same DB session)
            threading.Thread(
                target=lambda: run_split(job_id), daemon=True
            ).start()
            return

        # Even with no candidates, the job goes to review so a manual time can
        # be entered.
        job.status = "awaiting_review"
        db.commit()

    except Exception as exc:
        _mark_failed(db, job_id, exc)


def background_scan(db: Session, scan_task: ScanTask) -> None:
    """Run a background scan task and update progress."""
    files = get_watched_files(db)
    scan_task.total_files = len(files)
    scan_task.status = "running"
    scan_task.error_message = None
    db.commit()

    # Read settings once per scan
    probe_on_scan = get_setting(db, "probe_on_scan", False)

    try:
        for i, file_path in enumerate(files):
            db.refresh(scan_task)
            if scan_task.status == "cancelled":
                break

            scan_task.current_file = file_path
            scan_task.processed_files = i + 1
            db.commit()

            try:
                episode_file = _get_or_create_episode_file(db, file_path)
                fname = os.path.basename(file_path)

                if is_dual_episode(fname):
                    existing_job = (
                        db.query(SplitJob)
                        .filter(SplitJob.episode_file_id == episode_file.id)
                        .order_by(SplitJob.created_at.desc())
                        .first()
                    )

                    if existing_job is None:
                        job = SplitJob(
                            source_path=file_path,
                            original_filename=fname,
                            episode_file_id=episode_file.id,
                            status="pending",
                            expected_episodes=2,
                        )
                        db.add(job)
                        db.flush()
                        run_analysis(job, db)
                    elif existing_job.status in ("pending", "failed"):
                        # Retry files that were never analyzed or previously
                        # failed. Do not resurrect completed/cancelled jobs.
                        run_analysis(existing_job, db)
                elif probe_on_scan:
                    # Opt-in: record duration for single-episode / other files
                    # so the library view (Phase 2) has data. No split job is
                    # created for these — they are not meant to be split.
                    info = probe_file_info(file_path)
                    episode_file.duration_seconds = float(info["format"]["duration"])
                    episode_file.last_probed_at = datetime.now()

                db.commit()
            except Exception as exc:
                db.rollback()
                scan_task = db.get(ScanTask, scan_task.id)
                if scan_task:
                    scan_task.error_message = f"{file_path}: {exc}"
                    db.commit()

    finally:
        db.refresh(scan_task)
        if scan_task.status != "cancelled":
            scan_task.status = "completed"
        scan_task.current_file = None
        db.commit()
