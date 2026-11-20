from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from database import get_db
from models import SplitJob, EpisodeFile, ScanTask
from schemas import SplitJobOut, ApproveRequest, ManualSplitRequest
from services import splitter, scanner
from services.detector import probe_duration
import json

router = APIRouter()


def _validate_split_point(db: Session, job: SplitJob, selected_time: float) -> None:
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

    if job.status != "awaiting_review":
        raise HTTPException(status_code=400, detail=f"Job is not awaiting review (current: {job.status})")

    if body.selected_time is not None:
        job.selected_point = body.selected_time
    else:
        points = json.loads(job.split_points_json or "[]")
        if not points:
            raise HTTPException(status_code=400, detail="No split points detected")
        job.selected_point = points[0]

    _validate_split_point(db, job, job.selected_point)

    job.status = "processing"
    job.error_message = None
    db.commit()

    # BackgroundTasks runs after the response is sent. The job opens its own
    # database session so it is safe to run outside this request.
    background_tasks.add_task(splitter.run_split, job.id)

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

    if job.status not in ("pending", "analyzing", "awaiting_review"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot split job in state: {job.status}",
        )

    if body.selected_time <= 0:
        raise HTTPException(status_code=400, detail="Split point must be greater than 0 seconds")

    _validate_split_point(db, job, body.selected_time)

    job.selected_point = body.selected_time
    job.status = "processing"
    job.error_message = None
    db.commit()

    background_tasks.add_task(splitter.run_split, job.id)

    return {"status": "processing", "selected_point": body.selected_time}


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
