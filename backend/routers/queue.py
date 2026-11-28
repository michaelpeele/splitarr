from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from database import get_db
from models import SplitJob, ScanTask
from schemas import (
    SplitJobOut,
    ApproveRequest,
    ManualSplitRequest,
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
    if status:
        query = query.filter(SplitJob.status == status)
    return query.order_by(SplitJob.created_at.desc()).offset(offset).limit(limit).all()


@router.get("/{job_id}", response_model=SplitJobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(SplitJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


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
        return get_or_extract_frames(job_id, job.source_path, float(center))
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
