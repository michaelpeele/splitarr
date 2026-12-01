"""Backend-only scoped metadata scans for one show, season, or episode."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Episode, Library, Season, Series
from routers.libraries import ScanStartConflict, create_scan_task, launch_scan
from schemas import LibraryScanOut, ScopedScanRequest
from services import library_scan

router = APIRouter()

_TARGET_MODELS = {"show": Series, "season": Season, "episode": Episode}


def _start_scoped_scan(
    target_scope: str,
    target_id: int,
    request: ScopedScanRequest,
    background_tasks: BackgroundTasks,
    db: Session,
    *,
    probe_only: bool = False,
) -> LibraryScanOut:
    target = db.get(_TARGET_MODELS[target_scope], target_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"{target_scope.title()} not found")

    library = db.get(Library, request.library_id)
    if library is None:
        raise HTTPException(status_code=404, detail="Library not found")

    # Database keys only: walking the disk here would pay the whole library walk
    # before the scan even starts. The scan discovers new files itself.
    source_keys = library_scan.source_keys_for_target(
        db, request.library_id, target_scope, target_id, target=target, candidates=[]
    )
    if not source_keys:
        raise HTTPException(
            status_code=400,
            detail=f"{target_scope.title()} has no files in library {request.library_id}",
        )

    try:
        task = create_scan_task(
            db,
            library_id=request.library_id,
            target_scope=target_scope,
            target_id=target_id,
            probe_only=probe_only,
        )
    except ScanStartConflict:
        raise HTTPException(status_code=409, detail="A library scan is already active")

    launch_scan(background_tasks, task.id)
    return task


@router.post("/api/v1/shows/{show_id}/scan", response_model=LibraryScanOut)
def scan_show(
    show_id: int,
    request: ScopedScanRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    return _start_scoped_scan("show", show_id, request, background_tasks, db)


@router.post("/api/v1/shows/{show_id}/probe", response_model=LibraryScanOut)
def probe_show(
    show_id: int,
    request: ScopedScanRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    return _start_scoped_scan(
        "show", show_id, request, background_tasks, db, probe_only=True
    )


@router.post("/api/v1/seasons/{season_id}/scan", response_model=LibraryScanOut)
def scan_season(
    season_id: int,
    request: ScopedScanRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    return _start_scoped_scan("season", season_id, request, background_tasks, db)


@router.post("/api/v1/episodes/{episode_id}/scan", response_model=LibraryScanOut)
def scan_episode(
    episode_id: int,
    request: ScopedScanRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    return _start_scoped_scan("episode", episode_id, request, background_tasks, db)
