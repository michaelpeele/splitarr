from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Series
from schemas import (
    CANDIDATE_STATES,
    ShowActionResponse,
    ShowDetailOut,
    ShowOut,
    ShowStateUpdate,
)
from services import library_scan

router = APIRouter()


def _get_show(db: Session, show_id: int) -> Series:
    show = db.get(Series, show_id)
    if not show:
        raise HTTPException(status_code=404, detail="Show not found")
    return show


def _action(show: Series) -> ShowActionResponse:
    return ShowActionResponse(
        id=show.id,
        approved=bool(show.approved),
        hidden=bool(show.hidden),
        pending_hide=bool(show.pending_hide),
        candidate_state=(
            show.candidate_state if show.candidate_state in CANDIDATE_STATES else "off"
        ),
    )


@router.get("", response_model=list[ShowOut])
def list_shows(library_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(Series)
    if library_id is not None:
        show_ids = library_scan.series_ids_for_library(db, library_id)
        if not show_ids:
            return []
        query = query.filter(Series.id.in_(show_ids))
    return query.order_by(Series.title, Series.id).all()


@router.get("/{show_id}", response_model=ShowDetailOut)
def get_show(show_id: int, db: Session = Depends(get_db)):
    return _get_show(db, show_id)


@router.put("/{show_id}/state", response_model=ShowActionResponse)
def update_state(
    show_id: int, body: ShowStateUpdate, db: Session = Depends(get_db)
):
    show = _get_show(db, show_id)
    if (show.hidden or show.pending_hide) and body.candidate_state != "off":
        raise HTTPException(
            status_code=400,
            detail="A hidden or hide-pending show cannot hold a candidate state",
        )
    show.candidate_state = body.candidate_state
    db.commit()
    db.refresh(show)
    return _action(show)


@router.post("/{show_id}/approve", response_model=ShowActionResponse)
def approve_show(show_id: int, db: Session = Depends(get_db)):
    show = _get_show(db, show_id)
    show.approved = True
    db.commit()
    db.refresh(show)
    return _action(show)


@router.post("/{show_id}/unapprove", response_model=ShowActionResponse)
def unapprove_show(show_id: int, db: Session = Depends(get_db)):
    show = _get_show(db, show_id)
    show.approved = False
    db.commit()
    db.refresh(show)
    return _action(show)


@router.post("/{show_id}/hide", response_model=ShowActionResponse)
def hide_show(show_id: int, db: Session = Depends(get_db)):
    """Stage a hide. Nothing is hidden until the library Sync action runs."""
    show = _get_show(db, show_id)
    if not library_scan.show_has_library(db, show_id):
        raise HTTPException(
            status_code=409,
            detail="Show has no active library; rescan a library before hiding",
        )
    show.pending_hide = True
    show.candidate_state = "off"
    db.commit()
    db.refresh(show)
    return _action(show)


@router.post("/{show_id}/unhide", response_model=ShowActionResponse)
def unhide_show(show_id: int, db: Session = Depends(get_db)):
    show = _get_show(db, show_id)
    show.hidden = False
    show.pending_hide = False
    db.commit()
    db.refresh(show)
    return _action(show)
