"""Backend-only show/season runtime threshold overrides."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Season, Series
from schemas import (
    RuntimeThresholdUpdate,
    SeasonRuntimeThresholdOut,
    ShowRuntimeThresholdOut,
)
from services import runtime_threshold

shows_router = APIRouter()
seasons_router = APIRouter()

_OVERRIDE_FIELDS = ("runtime_multiplier", "runtime_min_delta_minutes")


def _get_show(db: Session, show_id: int) -> Series:
    show = db.get(Series, show_id)
    if not show:
        raise HTTPException(status_code=404, detail="Show not found")
    return show


def _get_season(db: Session, season_id: int) -> Season:
    season = db.get(Season, season_id)
    if not season:
        raise HTTPException(status_code=404, detail="Season not found")
    return season


def _apply_update(target, update: RuntimeThresholdUpdate) -> None:
    # model_fields_set distinguishes an omitted field from an explicit null.
    for field in _OVERRIDE_FIELDS:
        if field in update.model_fields_set:
            setattr(target, field, getattr(update, field))


def _show_payload(db: Session, show: Series) -> ShowRuntimeThresholdOut:
    resolved = runtime_threshold.resolve_threshold_for_scope(db, series=show)
    return ShowRuntimeThresholdOut(
        show_id=show.id,
        **resolved.api_fields(),
        runtime_multiplier_override=show.runtime_multiplier,
        runtime_min_delta_minutes_override=show.runtime_min_delta_minutes,
    )


def _season_payload(db: Session, season: Season) -> SeasonRuntimeThresholdOut:
    resolved = runtime_threshold.resolve_threshold_for_scope(db, season=season)
    # An orphan season has no parent show; global/season fields still resolve.
    show = season.series
    return SeasonRuntimeThresholdOut(
        season_id=season.id,
        show_id=show.id if show is not None else None,
        **resolved.api_fields(),
        season_runtime_multiplier_override=season.runtime_multiplier,
        season_runtime_min_delta_minutes_override=season.runtime_min_delta_minutes,
        show_runtime_multiplier_override=(
            show.runtime_multiplier if show is not None else None
        ),
        show_runtime_min_delta_minutes_override=(
            show.runtime_min_delta_minutes if show is not None else None
        ),
    )


@shows_router.get("/{show_id}/runtime-threshold", response_model=ShowRuntimeThresholdOut)
def get_show_runtime_threshold(
    show_id: int, db: Session = Depends(get_db)
) -> ShowRuntimeThresholdOut:
    return _show_payload(db, _get_show(db, show_id))


@shows_router.put("/{show_id}/runtime-threshold", response_model=ShowRuntimeThresholdOut)
def update_show_runtime_threshold(
    show_id: int,
    body: RuntimeThresholdUpdate,
    db: Session = Depends(get_db),
) -> ShowRuntimeThresholdOut:
    show = _get_show(db, show_id)
    _apply_update(show, body)
    db.commit()
    db.refresh(show)
    return _show_payload(db, show)


@seasons_router.get(
    "/{season_id}/runtime-threshold", response_model=SeasonRuntimeThresholdOut
)
def get_season_runtime_threshold(
    season_id: int, db: Session = Depends(get_db)
) -> SeasonRuntimeThresholdOut:
    return _season_payload(db, _get_season(db, season_id))


@seasons_router.put(
    "/{season_id}/runtime-threshold", response_model=SeasonRuntimeThresholdOut
)
def update_season_runtime_threshold(
    season_id: int,
    body: RuntimeThresholdUpdate,
    db: Session = Depends(get_db),
) -> SeasonRuntimeThresholdOut:
    season = _get_season(db, season_id)
    _apply_update(season, body)
    db.commit()
    db.refresh(season)
    return _season_payload(db, season)
