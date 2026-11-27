"""Show-level split preference profiles and their split-point history."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Series, SplitPointHistory
from schemas import ShowProfileOut, ShowProfileUpdate
from services import profiles

router = APIRouter()


def _serialize_profile(db: Session, profile) -> ShowProfileOut:
    """Serialize a profile with its ordered split-point history."""
    history = (
        db.query(SplitPointHistory)
        .filter(SplitPointHistory.show_profile_id == profile.id)
        .order_by(SplitPointHistory.created_at, SplitPointHistory.id)
        .all()
    )
    return ShowProfileOut(
        id=profile.id,
        series_id=profile.series_id,
        auto_split_enabled=profile.auto_split_enabled,
        preference=profile.preference,
        median_fraction=profile.median_fraction,
        fraction_count=profile.fraction_count,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
        history=history,
    )


@router.get("/{series_id}/profile", response_model=ShowProfileOut)
def get_show_profile(series_id: int, db: Session = Depends(get_db)):
    """Return the profile for a show, creating it on first request."""
    series = db.get(Series, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Show not found")

    profile = profiles.get_or_create_profile(db, series_id)
    return _serialize_profile(db, profile)


@router.put("/{series_id}/profile", response_model=ShowProfileOut)
def update_show_profile(
    series_id: int, payload: ShowProfileUpdate, db: Session = Depends(get_db)
):
    """Update the auto-split mode and preference for a show."""
    series = db.get(Series, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Show not found")

    profile = profiles.update_profile(
        db,
        series_id,
        payload.auto_split_enabled,
        payload.preference,
    )
    return _serialize_profile(db, profile)
