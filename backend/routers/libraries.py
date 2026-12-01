import threading
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Library, LibraryRoot, ScanTask, Series
from schemas import (
    LibraryCreate,
    LibraryOut,
    LibraryRootCreate,
    LibraryRootOut,
    LibraryScanOut,
    SyncResult,
)
from services import library_scan

router = APIRouter()
scan_router = APIRouter()

# Serializes the check-then-insert window for scan starts inside one process.
# The DB state is still the source of truth for other processes/workers.
_scan_start_lock = threading.Lock()


class ScanStartConflict(Exception):
    """Raised when another metadata scan is already pending or running."""


def create_scan_task(
    db: Session,
    *,
    library_id: int,
    target_scope: str = "library",
    target_id=None,
    probe_only: bool = False,
    full_scan: bool = False,
) -> ScanTask:
    """Create the one active metadata scan. Shared by library and scoped starts."""
    with _scan_start_lock:
        # Orphaned tasks from a crash must not block every later scan.
        library_scan.reclaim_stale_library_scans(db)
        active = (
            db.query(ScanTask)
            .filter(
                ScanTask.scope == "library",
                ScanTask.status.in_(["pending", "running"]),
            )
            .first()
        )
        if active:
            raise ScanStartConflict()

        task = ScanTask(
            scope="library",
            scope_id=library_id,
            library_id=library_id,
            target_scope=target_scope,
            target_id=target_id,
            probe_only=probe_only,
            full_scan=full_scan,
            status="pending",
        )
        db.add(task)
        try:
            # The partial unique index is the real one-scan-at-a-time guard;
            # the lock only narrows the race inside this process.
            db.commit()
        except IntegrityError:
            db.rollback()
            raise ScanStartConflict()
        db.refresh(task)
        return task


def launch_scan(background_tasks: BackgroundTasks, task_id: int) -> None:
    """Run the worker on its own DB session."""

    def run(scan_id: int):
        from database import SessionLocal

        worker_db = SessionLocal()
        try:
            worker_task = worker_db.get(ScanTask, scan_id)
            if worker_task:
                library_scan.run_library_scan(worker_db, worker_task)
        finally:
            worker_db.close()

    background_tasks.add_task(run, task_id)


@router.get("", response_model=list[LibraryOut])
def list_libraries(db: Session = Depends(get_db)):
    return db.query(Library).order_by(Library.id).all()


@router.post("", response_model=LibraryOut)
def create_library(body: LibraryCreate, db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Library name is required")
    if db.query(Library).filter(Library.name == name).first():
        raise HTTPException(status_code=409, detail="Library name already exists")
    library = Library(name=name)
    db.add(library)
    db.commit()
    db.refresh(library)
    return library


@router.get("/{library_id}", response_model=LibraryOut)
def get_library(library_id: int, db: Session = Depends(get_db)):
    library = db.get(Library, library_id)
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    return library


@router.put("/{library_id}", response_model=LibraryOut)
def update_library(
    library_id: int, body: LibraryCreate, db: Session = Depends(get_db)
):
    library = db.get(Library, library_id)
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Library name is required")
    duplicate = (
        db.query(Library).filter(Library.name == name, Library.id != library_id).first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="Library name already exists")
    library.name = name
    db.commit()
    db.refresh(library)
    return library


@router.delete("/{library_id}")
def delete_library(library_id: int, db: Session = Depends(get_db)):
    library = db.get(Library, library_id)
    if not library:
        raise HTTPException(status_code=404, detail="Library not found")
    # Drop this library's root associations and metadata that has no other
    # library left, so hidden/pending shows cannot become unsyncable orphans.
    library_scan.cleanup_library_metadata(db, library_id)
    db.delete(library)
    db.commit()
    return {"status": "deleted", "id": library_id}


@router.get("/{library_id}/roots", response_model=list[LibraryRootOut])
def list_roots(library_id: int, db: Session = Depends(get_db)):
    if not db.get(Library, library_id):
        raise HTTPException(status_code=404, detail="Library not found")
    return (
        db.query(LibraryRoot)
        .filter(LibraryRoot.library_id == library_id)
        .order_by(LibraryRoot.id)
        .all()
    )


@router.post("/{library_id}/roots", response_model=LibraryRootOut)
def add_root(
    library_id: int, body: LibraryRootCreate, db: Session = Depends(get_db)
):
    if not db.get(Library, library_id):
        raise HTTPException(status_code=404, detail="Library not found")
    path = body.path.strip()
    if not path:
        raise HTTPException(status_code=400, detail="Root path is required")
    existing = (
        db.query(LibraryRoot)
        .filter(LibraryRoot.library_id == library_id, LibraryRoot.path == path)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Root already exists")
    root = LibraryRoot(library_id=library_id, path=path)
    db.add(root)
    db.commit()
    db.refresh(root)
    return root


@router.delete("/{library_id}/roots/{root_id}")
def delete_root(library_id: int, root_id: int, db: Session = Depends(get_db)):
    root = (
        db.query(LibraryRoot)
        .filter(LibraryRoot.id == root_id, LibraryRoot.library_id == library_id)
        .first()
    )
    if not root:
        raise HTTPException(status_code=404, detail="Root not found")
    db.delete(root)
    db.commit()
    return {"status": "deleted", "id": root_id}


@router.post("/{library_id}/scan", response_model=LibraryScanOut)
def start_library_scan(
    library_id: int,
    background_tasks: BackgroundTasks,
    full: bool = False,
    db: Session = Depends(get_db),
):
    """Start a metadata scan over only this library's include roots.

    `full=true` ignores stored folder fingerprints, which is the recovery path
    when a file was replaced in place without changing its directory.
    """
    if not db.get(Library, library_id):
        raise HTTPException(status_code=404, detail="Library not found")

    try:
        task = create_scan_task(db, library_id=library_id, full_scan=full)
    except ScanStartConflict:
        raise HTTPException(status_code=409, detail="A library scan is already active")
    launch_scan(background_tasks, task.id)
    return task


@router.post("/{library_id}/probe", response_model=LibraryScanOut)
def start_library_probe(
    library_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Probe file runtimes for this library without refreshing metadata."""
    if not db.get(Library, library_id):
        raise HTTPException(status_code=404, detail="Library not found")

    try:
        task = create_scan_task(db, library_id=library_id, probe_only=True)
    except ScanStartConflict:
        raise HTTPException(status_code=409, detail="A library scan is already active")
    launch_scan(background_tasks, task.id)
    return task


@router.post("/{library_id}/sync", response_model=SyncResult)
def sync_library(library_id: int, db: Session = Depends(get_db)):
    """Apply pending hides for this library and stamp the sync time."""
    if not db.get(Library, library_id):
        raise HTTPException(status_code=404, detail="Library not found")

    series_ids = library_scan.series_ids_for_library(db, library_id)
    if not series_ids:
        return SyncResult(synced=0, hidden=0)

    shows = db.query(Series).filter(Series.id.in_(series_ids)).all()
    now = datetime.utcnow()
    synced = 0
    for show in shows:
        if show.pending_hide:
            show.hidden = True
            show.pending_hide = False
            show.candidate_state = "off"
            show.synced_at = now
            synced += 1
    db.commit()
    hidden = (
        db.query(Series)
        .filter(Series.id.in_(series_ids), Series.hidden.is_(True))
        .count()
    )
    return SyncResult(synced=synced, hidden=hidden)


@scan_router.get("/active", response_model=Optional[LibraryScanOut])
def get_active_library_scan(db: Session = Depends(get_db)):
    """Return the pending/running library scan, or null when the app is idle.

    Registered before /{scan_id} so 'active' is not parsed as a scan id.
    """
    return library_scan.active_library_scan(db)


@scan_router.get("/{scan_id}", response_model=LibraryScanOut)
def get_library_scan(scan_id: int, db: Session = Depends(get_db)):
    task = (
        db.query(ScanTask).filter(ScanTask.id == scan_id, ScanTask.scope == "library").first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Library scan not found")
    return task


@scan_router.post("/{scan_id}/stop", response_model=LibraryScanOut)
def stop_library_scan(scan_id: int, db: Session = Depends(get_db)):
    task = (
        db.query(ScanTask).filter(ScanTask.id == scan_id, ScanTask.scope == "library").first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Library scan not found")
    if task.status in ("pending", "running"):
        task.status = "cancelled"
        db.commit()
        db.refresh(task)
    return task
