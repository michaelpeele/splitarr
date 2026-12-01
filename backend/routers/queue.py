import os

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from database import get_db
from models import Episode, EpisodeFile, MediaFile, Season, Series, SplitJob, ScanTask
from schemas import (
    SplitJobOut,
    MediaFileOut,
    ApproveRequest,
    BatchEpisodeRequest,
    BatchJobRequest,
    BatchOut,
    ManualSplitRequest,
    MergeOut,
    QueueReviewOut,
    QueueReviewRequest,
    ResplitRequest,
    ResplitOut,
)
from services.split_review import (
    MANUAL_SPLIT_STATUSES,
    claim_job_for_split,
    prepare_job_approval,
    schedule_job_split,
    validate_split_point,
)
import json
import logging

from services import profiles, renamer, splitter, scanner
from services.renamer import is_dual_episode

logger = logging.getLogger("splitarr.queue")

router = APIRouter()


@router.get("", response_model=list[SplitJobOut])
def list_queue(
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    query = db.query(SplitJob)
    # "all" is the UI's unfiltered tab, not a stored status.
    if status and status != "all":
        query = query.filter(SplitJob.status == status)
    # Jobs created by one merge can land in the same second; the id breaks the
    # tie so the newest job is the one the review page opens.
    return (
        query.order_by(SplitJob.created_at.desc(), SplitJob.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


#: A job in one of these states already owns its file; queueing again would
#: put two reviewers on the same episode and split it twice.
REVIEW_QUEUE_LIVE_STATUSES = (
    "pending",
    "analyzing",
    "awaiting_review",
    "processing",
)


def _scope_episodes(db: Session, scope: str, target_id: int) -> list[Episode]:
    if scope == "episode":
        episode = db.get(Episode, target_id)
        if not episode:
            raise HTTPException(status_code=404, detail="Episode not found")
        return [episode]
    if scope == "season":
        season = db.get(Season, target_id)
        if not season:
            raise HTTPException(status_code=404, detail="Season not found")
        return db.query(Episode).filter(Episode.season_id == season.id).all()
    show = db.get(Series, target_id)
    if not show:
        raise HTTPException(status_code=404, detail="Show not found")
    return (
        db.query(Episode)
        .join(Season, Episode.season_id == Season.id)
        .filter(Season.series_id == show.id)
        .all()
    )


def _analyze_review_jobs(job_ids: list[int]) -> None:
    """Probe and detect split points after the queueing request returns."""
    from database import SessionLocal

    session = SessionLocal()
    try:
        for job_id in job_ids:
            job = session.get(SplitJob, job_id)
            if not job or job.status != "pending":
                continue
            try:
                scanner.run_analysis(job, session)
            except Exception:
                logger.exception("Review analysis failed for job %s", job_id)
                session.rollback()
    finally:
        session.close()


def _queue_review_episodes(
    db: Session, episodes: list[Episode]
) -> tuple[list[SplitJob], int]:
    """Create review jobs for the eligible files across these episodes."""
    queued: list[SplitJob] = []
    skipped = 0
    seen_files: set[int] = set()
    for episode in episodes:
        if episode.reviewed_at or episode.approved_as_is:
            continue
        for episode_file in episode.files:
            if episode_file.id in seen_files:
                continue
            seen_files.add(episode_file.id)

            path = episode_file.file_path or ""
            if (
                not path
                or not os.path.isfile(path)
                or not is_dual_episode(os.path.basename(path))
            ):
                skipped += 1
                continue
            if (
                db.query(MediaFile.id)
                .filter(MediaFile.episode_file_id == episode_file.id)
                .first()
            ):
                skipped += 1
                continue
            if (
                db.query(SplitJob.id)
                .filter(
                    SplitJob.episode_file_id == episode_file.id,
                    SplitJob.status.in_(REVIEW_QUEUE_LIVE_STATUSES),
                )
                .first()
            ):
                skipped += 1
                continue

            job = SplitJob(
                source_path=path,
                original_filename=os.path.basename(path),
                episode_file_id=episode_file.id,
                status="pending",
                expected_episodes=2,
            )
            db.add(job)
            db.flush()
            queued.append(job)
    return queued, skipped


@router.post("/review", response_model=QueueReviewOut)
def queue_review(
    body: QueueReviewRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Queue split review jobs for an episode, a season, or a whole show.

    Library scans flag runtime doubles but never create jobs (only a watched
    folder scan does), so a flagged episode could not be reviewed at all. This
    creates the job the review page looks for. Files that are missing, not
    dual-episode named, already split, already reviewed, or already owned by a
    live job are counted as skipped rather than queued twice.
    """
    episodes = _scope_episodes(db, body.scope, body.id)
    queued, skipped = _queue_review_episodes(db, episodes)

    db.commit()
    job_ids = [job.id for job in queued]
    if job_ids:
        background_tasks.add_task(_analyze_review_jobs, job_ids)
    return QueueReviewOut(queued=len(job_ids), skipped=skipped, job_ids=job_ids)


@router.post("/review-batch", response_model=QueueReviewOut)
def queue_review_batch(
    body: BatchEpisodeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Queue review jobs for episodes picked together in the flagged tab."""
    ids = list(dict.fromkeys(body.episode_ids))
    episodes = db.query(Episode).filter(Episode.id.in_(ids)).all()
    queued, skipped = _queue_review_episodes(db, episodes)

    db.commit()
    job_ids = [job.id for job in queued]
    if job_ids:
        background_tasks.add_task(_analyze_review_jobs, job_ids)
    return QueueReviewOut(queued=len(job_ids), skipped=skipped, job_ids=job_ids)


@router.post("/batch/approve", response_model=BatchOut)
def batch_approve_jobs(
    body: BatchJobRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Approve several awaiting-review jobs at their detected split points."""
    ids = list(dict.fromkeys(body.job_ids))
    approved: list[SplitJob] = []
    skipped = 0
    for job_id in ids:
        job = db.get(SplitJob, job_id)
        if job is None or job.status != "awaiting_review":
            skipped += 1
            continue
        try:
            prepare_job_approval(db, job, None)
        except HTTPException:
            # No split point, out-of-range point, or a competing claim.
            skipped += 1
            continue
        approved.append(job)
    db.commit()

    for job in approved:
        try:
            profiles.record_split_selection(db, job, job.selected_point, "approve")
        except Exception:
            logger.exception("Failed to record split history for job %s", job.id)
        schedule_job_split(background_tasks, job.id)
    return BatchOut(
        updated=len(approved),
        skipped=skipped,
        job_ids=[job.id for job in approved],
    )


@router.post("/batch/cancel", response_model=BatchOut)
def batch_cancel_jobs(
    body: BatchJobRequest, db: Session = Depends(get_db)
):
    """Cancel several jobs that have not been processed yet."""
    ids = list(dict.fromkeys(body.job_ids))
    updated = 0
    for job_id in ids:
        job = db.get(SplitJob, job_id)
        if job is None or job.status not in (
            "pending",
            "analyzing",
            "awaiting_review",
        ):
            continue
        job.status = "cancelled"
        updated += 1
    db.commit()
    return BatchOut(updated=updated, skipped=len(ids) - updated)


@router.get("/{job_id}", response_model=SplitJobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _resolve_source_path(db: Session, job: SplitJob) -> str:
    """A job's media path, following the file if a rescan moved it.

    Jobs keep the path the file had when they were queued; a library rescan
    can reorganise the same file, which left frames, re-splits and lineage
    unable to find it.
    """
    if job.source_path and os.path.exists(job.source_path):
        return job.source_path
    if job.episode_file_id:
        episode_file = db.get(EpisodeFile, job.episode_file_id)
        current = episode_file.file_path if episode_file else None
        if current and os.path.exists(current):
            job.source_path = current
            db.commit()
            return current
    return job.source_path or ""


@router.get("/{job_id}/outputs", response_model=list[MediaFileOut])
def job_outputs(job_id: int, db: Session = Depends(get_db)):
    """Split files a completed job wrote, in part order."""
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return sorted(job.media_files, key=lambda media: media.id)


@router.get("/{job_id}/frames")
def job_frames(job_id: int, db: Session = Depends(get_db)):
    """Extract and list a strip of frames around the candidate split point."""
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    center = job.selected_point
    if center is None:
        points = json.loads(job.split_points_json or "[]")
        center = points[0] if points else None
    if center is None:
        # Nothing to center on yet (e.g. still analyzing) — empty strip.
        return []

    from services.frames import get_or_extract_frames

    try:
        return get_or_extract_frames(
            job_id, _resolve_source_path(db, job), float(center)
        )
    except Exception:
        return []


@router.post("/{job_id}/approve")
def approve_job(
    job_id: int,
    body: ApproveRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    prepare_job_approval(db, job, body.selected_time)
    db.commit()

    try:
        profiles.record_split_selection(db, job, job.selected_point, "approve")
    except Exception:
        logger.exception("Failed to record split history for job %s", job.id)

    # BackgroundTasks runs after the response is sent. The job opens its own
    # database session so it is safe to run outside this request.
    schedule_job_split(background_tasks, job.id)

    return {"status": "processing", "selected_point": job.selected_point}


@router.post("/{job_id}/reject")
def reject_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status not in ("pending", "analyzing", "awaiting_review"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot reject job in state: {job.status}",
        )
    job.status = "cancelled"
    db.commit()
    return {"status": "cancelled"}


@router.post("/{job_id}/manual")
def manual_split(
    job_id: int,
    body: ManualSplitRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status not in MANUAL_SPLIT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot split job in state: {job.status}",
        )

    if body.selected_time <= 0:
        raise HTTPException(status_code=400, detail="Split point must be greater than 0 seconds")

    validate_split_point(db, job, body.selected_time)
    claim_job_for_split(
        db,
        job,
        MANUAL_SPLIT_STATUSES,
        body.selected_time,
        bad_state_detail=lambda status: f"Cannot split job in state: {status}",
    )
    db.commit()

    schedule_job_split(background_tasks, job.id)

    return {"status": "processing", "selected_point": body.selected_time}


@router.post("/{job_id}/resplit", response_model=ResplitOut)
def resplit_job(
    job_id: int,
    body: ResplitRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Rebuild a completed two-part split at a new boundary without re-encoding."""
    parent = db.get(SplitJob, job_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Job not found")
    if parent.status != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot resplit job in state: {parent.status}",
        )
    if parent.parent_job_id is not None:
        raise HTTPException(
            status_code=400, detail="A resplit job cannot be resplit again"
        )
    if parent.selected_point is None:
        raise HTTPException(status_code=400, detail="Job has no split point to adjust")
    if not parent.original_filename or not renamer.is_dual_episode(
        parent.original_filename
    ):
        raise HTTPException(
            status_code=400, detail="Only dual-episode splits can be resplit"
        )

    existing = (
        db.query(SplitJob)
        .filter(SplitJob.parent_job_id == parent.id)
        .order_by(SplitJob.id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Job already has a resplit child (job {existing.id})",
        )

    if body.selected_point <= 0:
        raise HTTPException(
            status_code=400, detail="Split point must be greater than 0 seconds"
        )
    validate_split_point(db, parent, body.selected_point)

    # The child job carries the new boundary; the splitter branches on
    # parent_job_id and rebuilds both parts before replacing the originals.
    child = SplitJob(
        source_path=parent.source_path,
        original_filename=parent.original_filename,
        episode_file_id=parent.episode_file_id,
        status="processing",
        expected_episodes=parent.expected_episodes,
        detection_method=parent.detection_method,
        split_points_json=parent.split_points_json,
        selected_point=body.selected_point,
        parent_job_id=parent.id,
    )
    db.add(child)
    db.commit()
    db.refresh(child)

    schedule_job_split(background_tasks, child.id)

    return ResplitOut(
        status="processing",
        job_id=child.id,
        parent_job_id=parent.id,
        selected_point=body.selected_point,
    )


@router.post("/{job_id}/merge", response_model=MergeOut)
def merge_job(
    job_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Rebuild the pre-split file from a completed split, then review again.

    Used when the original was archived or purged and the parts should become
    one dual-episode file again before choosing a new split point.
    """
    parent = db.get(SplitJob, job_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Job not found")
    if parent.status != "completed":
        raise HTTPException(
            status_code=400, detail=f"Cannot merge job in state: {parent.status}"
        )
    if getattr(parent, "kind", "split") != "split":
        raise HTTPException(status_code=400, detail="A merge job cannot be merged")
    if parent.parent_job_id is not None:
        # A re-split child also owns two parts on disk, so it can be rebuilt
        # into the original just like the first split.
        root = db.get(SplitJob, parent.parent_job_id)
        if not root or root.status != "completed":
            raise HTTPException(
                status_code=400,
                detail="The split this re-split came from is not completed",
            )
    if not parent.original_filename or not renamer.is_dual_episode(
        parent.original_filename
    ):
        raise HTTPException(
            status_code=400, detail="Only dual-episode splits can be merged"
        )

    outputs = (
        db.query(MediaFile)
        .filter(MediaFile.split_job_id == parent.id)
        .order_by(MediaFile.id)
        .all()
    )
    if len(outputs) != 2:
        raise HTTPException(
            status_code=400, detail="Merge needs a job with two split files"
        )
    missing = [row.final_path for row in outputs if not row.final_path or not os.path.exists(row.final_path)]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Split output missing: {os.path.basename(missing[0])}",
        )

    target = parent.source_path
    if not target and parent.episode_file_id:
        episode_file = db.get(EpisodeFile, parent.episode_file_id)
        target = episode_file.file_path if episode_file else None
    if target and os.path.exists(target):
        raise HTTPException(
            status_code=400,
            detail="The original file is still in place; nothing to merge",
        )

    existing = (
        db.query(SplitJob)
        .filter(
            SplitJob.parent_job_id == parent.id,
            SplitJob.kind == "merge",
        )
        .order_by(SplitJob.id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Job already has a merge child (job {existing.id})",
        )

    child = SplitJob(
        source_path=target,
        original_filename=parent.original_filename,
        episode_file_id=parent.episode_file_id,
        status="processing",
        expected_episodes=parent.expected_episodes,
        detection_method=parent.detection_method,
        split_points_json=parent.split_points_json,
        selected_point=parent.selected_point,
        parent_job_id=parent.id,
        kind="merge",
    )
    db.add(child)
    db.commit()
    db.refresh(child)

    schedule_job_split(background_tasks, child.id)

    return MergeOut(
        status="processing", job_id=child.id, parent_job_id=parent.id
    )


@router.post("/{job_id}/cancel")
def cancel_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status in ("pending", "analyzing", "awaiting_review"):
        job.status = "cancelled"
        db.commit()
        return {"status": "cancelled"}
    raise HTTPException(status_code=400, detail=f"Cannot cancel job in state: {job.status}")


# --- Scan endpoints ---

@router.post("/scan")
def start_scan(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Trigger a full scan of watch folders."""
    scan_task = ScanTask(scope="folder", status="pending")
    db.add(scan_task)
    db.commit()
    db.refresh(scan_task)

    scan_id = scan_task.id

    def run(scan_id: int):
        # Run in a new session since the request session may close
        from database import SessionLocal
        db2 = SessionLocal()
        try:
            task = db2.get(ScanTask, scan_id)
            if task:
                scanner.background_scan(db2, task)
        finally:
            db2.close()

    background_tasks.add_task(run, scan_id)
    return {"scan_id": scan_id, "status": "started"}


@router.get("/scans/{scan_id}")
def get_scan(scan_id: int, db: Session = Depends(get_db)):
    scan = db.get(ScanTask, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    return {
        "id": scan.id,
        "scope": scan.scope,
        "status": scan.status,
        "total_files": scan.total_files,
        "processed_files": scan.processed_files,
        "current_file": scan.current_file,
        "error_message": scan.error_message,
    }
