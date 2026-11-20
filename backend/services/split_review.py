"""Shared approval path for split jobs waiting in review.

Queue approval/manual split and per-episode override use these helpers. They
claim a job with a conditional DB update, then schedule the existing splitter;
they do not duplicate split logic. SQLite serializes the conditional writer, so
only one caller can claim an awaiting-review job.
"""
import json

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from models import EpisodeFile, SplitJob
from services import splitter
from services.detector import probe_duration

APPROVE_STATUSES = ("awaiting_review",)
MANUAL_SPLIT_STATUSES = ("pending", "analyzing", "awaiting_review")


def validate_split_point(db: Session, job, selected_time: float) -> None:
    """Synchronously reject split points that fall outside the media duration."""
    if selected_time is None or selected_time <= 0:
        raise HTTPException(status_code=400, detail="Split point must be greater than 0 seconds")

    # Prefer the duration captured during analysis; probe only when missing so
    # the reviewer gets immediate feedback on an out-of-range pick.
    duration = None
    if job.episode_file_id:
        episode_file = db.get(EpisodeFile, job.episode_file_id)
        if episode_file and episode_file.duration_seconds:
            duration = episode_file.duration_seconds

    if duration is None:
        try:
            duration = probe_duration(job.source_path)
        except Exception:
            return  # cannot verify; the background split re-checks on its own

    if selected_time >= duration - 0.5:
        raise HTTPException(
            status_code=400,
            detail=f"Split point {selected_time:.3f}s is outside the media duration ({duration:.3f}s)",
        )


def claim_job_for_split(
    db: Session,
    job: SplitJob,
    allowed_statuses,
    selected_point: float,
    *,
    bad_state_detail,
) -> None:
    """Atomically claim one eligible job and stage it for the split worker.

    The status check lives in the UPDATE predicate, not only in Python. A
    losing concurrent caller gets the same 4xx as a stale-status request and
    must not schedule a split.
    """
    result = db.execute(
        update(SplitJob)
        .where(
            SplitJob.id == job.id,
            SplitJob.status.in_(tuple(allowed_statuses)),
        )
        .values(
            status="processing",
            selected_point=selected_point,
            error_message=None,
        )
        .execution_options(synchronize_session="fetch")
    )
    if result.rowcount != 1:
        current = db.scalar(select(SplitJob.status).where(SplitJob.id == job.id))
        if current is None:
            raise HTTPException(status_code=404, detail="Job not found")
        raise HTTPException(status_code=400, detail=bad_state_detail(current))
    db.refresh(job)


def prepare_job_approval(
    db: Session, job: SplitJob, selected_time: float | None = None
) -> None:
    """Validate and atomically claim an awaiting-review job for splitting."""
    if job.status not in APPROVE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Job is not awaiting review (current: {job.status})",
        )

    if selected_time is not None:
        selected_point = selected_time
    else:
        points = json.loads(job.split_points_json or "[]")
        if not points:
            raise HTTPException(status_code=400, detail="No split points detected")
        selected_point = points[0]

    validate_split_point(db, job, selected_point)
    claim_job_for_split(
        db,
        job,
        APPROVE_STATUSES,
        selected_point,
        bad_state_detail=lambda status: f"Job is not awaiting review (current: {status})",
    )


def schedule_job_split(background_tasks: BackgroundTasks, job_id: int) -> None:
    """Run the existing split worker after the request's DB commit."""
    background_tasks.add_task(splitter.run_split, job_id)
