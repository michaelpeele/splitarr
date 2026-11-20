from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Season, Series
from schemas import (
    CANDIDATE_STATES,
    LibraryEpisodeFileOut,
    LibraryEpisodeOut,
    LibrarySeasonOut,
    ShowActionResponse,
    ShowDetailOut,
    ShowOut,
    ShowStateUpdate,
)
from services import library_scan, runtime_threshold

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


def _threshold_fields(db, *, series: Series, season: Season | None = None, global_values=None) -> dict:
    resolved = runtime_threshold.resolve_threshold_for_scope(
        db, series=series, season=season, global_values=global_values
    )
    return resolved.api_fields()


def _file_out(file) -> LibraryEpisodeFileOut:
    return LibraryEpisodeFileOut(
        id=file.id,
        file_path=file.file_path,
        source_key=file.source_key,
        source_keys=[source.source_key for source in file.sources],
        file_size=file.file_size,
        duration_seconds=file.duration_seconds,
        last_probed_at=file.last_probed_at,
        potential_double=bool(file.potential_double),
    )


def _episode_out(episode) -> LibraryEpisodeOut:
    files = [_file_out(file) for file in episode.files]
    return LibraryEpisodeOut(
        id=episode.id,
        season_id=episode.season_id,
        episode_number=episode.episode_number,
        tmdb_id=episode.tmdb_id,
        title=episode.title,
        overview=episode.overview,
        runtime_minutes=episode.runtime_minutes,
        air_date=episode.air_date,
        files=files,
        potential_double=any(file.potential_double for file in files),
        approved_as_is=bool(episode.approved_as_is),
        override_point=episode.override_point,
        reviewed_at=episode.reviewed_at,
    )


def _season_out(db, season: Season, *, series: Series, global_values=None) -> LibrarySeasonOut:
    payload = {
        "id": season.id,
        "series_id": season.series_id,
        "season_number": season.season_number,
        "tmdb_id": season.tmdb_id,
    }
    payload.update(
        _threshold_fields(
            db, series=series, season=season, global_values=global_values
        )
    )
    payload["episodes"] = [_episode_out(episode) for episode in season.episodes]
    return LibrarySeasonOut(**payload)


def _show_out(db, show: Series, *, global_values=None) -> ShowOut:
    # Build fields explicitly: the ORM's null override columns must not be
    # validated as effective threshold values.
    payload = {
        "id": show.id,
        "tmdb_id": show.tmdb_id,
        "title": show.title,
        "overview": show.overview,
        "poster_path": show.poster_path,
        "backdrop_path": show.backdrop_path,
        "first_air_date": show.first_air_date,
        "vote_average": show.vote_average,
        "approved": bool(show.approved),
        "hidden": bool(show.hidden),
        "pending_hide": bool(show.pending_hide),
        "candidate_state": (
            show.candidate_state if show.candidate_state in CANDIDATE_STATES else "off"
        ),
        "synced_at": show.synced_at,
    }
    payload.update(
        _threshold_fields(db, series=show, global_values=global_values)
    )
    return ShowOut(**payload)


def _show_detail_out(db, show: Series, *, global_values=None) -> ShowDetailOut:
    payload = _show_out(db, show, global_values=global_values).model_dump()
    payload["seasons"] = [
        _season_out(db, season, series=show, global_values=global_values)
        for season in show.seasons
    ]
    return ShowDetailOut(**payload)


@router.get("", response_model=list[ShowOut])
def list_shows(library_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(Series)
    if library_id is not None:
        show_ids = library_scan.series_ids_for_library(db, library_id)
        if not show_ids:
            return []
        query = query.filter(Series.id.in_(show_ids))
    shows = query.order_by(Series.title, Series.id).all()
    global_values = runtime_threshold.get_global_threshold(db)
    return [_show_out(db, show, global_values=global_values) for show in shows]


@router.get("/{show_id}", response_model=ShowDetailOut)
def get_show(show_id: int, db: Session = Depends(get_db)):
    show = _get_show(db, show_id)
    return _show_detail_out(db, show)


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
