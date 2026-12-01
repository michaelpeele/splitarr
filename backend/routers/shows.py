import os
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import Episode, EpisodeFile, MediaFile, Season, Series
from schemas import (
    CANDIDATE_STATES,
    LibraryEpisodeFileOut,
    LibraryEpisodeOut,
    LibrarySeasonOut,
    LibrarySplitOutputOut,
    MetadataAttach,
    MetadataCandidateOut,
    MetadataSearchOut,
    ShowActionResponse,
    ShowDetailOut,
    ShowOut,
    ShowStateUpdate,
)
from services import library_scan, runtime_threshold, tmdb, tvmaze
from services.renamer import parse_filename
from services.titles import year_from_date
from services.tmdb_cache import store_tv_details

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


def _covered_episodes(file) -> list[int]:
    """Episode numbers a file covers, read from its filename.

    A scan links a file to its first covered episode only; the rest of the
    range (``S01E01-E02``) lives nowhere but the name, so the detail page
    parses it here instead of requiring a rescan.
    """
    parsed = parse_filename(os.path.basename(file.file_path or ""))
    return parsed[2] if parsed else []


def _file_out(file) -> LibraryEpisodeFileOut:
    return LibraryEpisodeFileOut(
        id=file.id,
        file_path=file.file_path,
        source_key=file.source_key,
        source_keys=[source.source_key for source in file.sources],
        covered_episodes=_covered_episodes(file),
        file_size=file.file_size,
        duration_seconds=file.duration_seconds,
        last_probed_at=file.last_probed_at,
        potential_double=bool(file.potential_double),
        # A split moves the source away, so its path going missing is the most
        # reliable sign the file is no longer whole even if outputs are stale.
        exists=os.path.exists(file.file_path or ""),
    )


def _split_covers_episode(media: MediaFile, episode_number) -> bool:
    """Only put a split part on the episode it actually holds.

    Output names come from the renamer (``Show.S01E05.mkv``), so the episode
    number in the filename is authoritative. Unparseable names stay visible on
    every episode sharing the source file rather than disappearing.
    """
    if episode_number is None:
        return True
    parsed = parse_filename(os.path.basename(media.final_path or ""))
    if not parsed or not parsed[2]:
        return True
    return int(episode_number) in parsed[2]


def _episode_out(episode, extra_files=(), split_by_file=None) -> LibraryEpisodeOut:
    files = list(episode.files)
    known = {file.id for file in files}
    # A multi-episode file is linked to its first episode; show it under every
    # episode it covers so both rows point at the same source.
    for file in extra_files:
        if file.id not in known:
            files.append(file)
            known.add(file.id)
    file_rows = [_file_out(file) for file in files]
    split_outputs: list[LibrarySplitOutputOut] = []
    seen_outputs: set[int] = set()
    for file in files:
        for media in (split_by_file or {}).get(file.id, []):
            if media.id in seen_outputs or not _split_covers_episode(
                media, episode.episode_number
            ):
                continue
            seen_outputs.add(media.id)
            split_outputs.append(
                LibrarySplitOutputOut(
                    id=media.id,
                    final_path=media.final_path,
                    file_size=media.file_size,
                    duration_seconds=media.duration_seconds,
                )
            )
    return LibraryEpisodeOut(
        id=episode.id,
        season_id=episode.season_id,
        episode_number=episode.episode_number,
        tmdb_id=episode.tmdb_id,
        title=episode.title,
        overview=episode.overview,
        runtime_minutes=episode.runtime_minutes,
        air_date=episode.air_date,
        files=file_rows,
        potential_double=any(row.potential_double for row in file_rows),
        split_outputs=split_outputs,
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
    season_files = (
        db.query(EpisodeFile)
        .join(Episode, EpisodeFile.episode_id == Episode.id)
        .filter(Episode.season_id == season.id)
        .order_by(EpisodeFile.file_path)
        .all()
    )
    coverage: dict[int, list[EpisodeFile]] = {}
    for season_file in season_files:
        for number in _covered_episodes(season_file):
            coverage.setdefault(number, []).append(season_file)
    split_by_file: dict[int, list[MediaFile]] = {}
    file_ids = [season_file.id for season_file in season_files]
    if file_ids:
        split_rows = (
            db.query(MediaFile)
            .filter(MediaFile.episode_file_id.in_(file_ids))
            .order_by(MediaFile.id)
            .all()
        )
        for media in split_rows:
            split_by_file.setdefault(media.episode_file_id, []).append(media)
    baseline, baseline_source = runtime_threshold.runtime_baseline_for_season(season)
    payload["runtime_baseline_minutes"] = baseline
    payload["runtime_baseline_source"] = baseline_source
    payload["episodes"] = [
        _episode_out(
            episode,
            coverage.get(episode.episode_number, []),
            split_by_file=split_by_file,
        )
        for episode in season.episodes
    ]
    return LibrarySeasonOut(**payload)


def _show_out(
    db, show: Series, *, global_values=None, season_count: int | None = None
) -> ShowOut:
    # Build fields explicitly: the ORM's null override columns must not be
    # validated as effective threshold values.
    payload = {
        "id": show.id,
        "season_count": (
            len(show.seasons) if season_count is None else season_count
        ),
        "tmdb_id": show.tmdb_id,
        "tvmaze_id": show.tvmaze_id,
        "metadata_source": show.metadata_source,
        "poster_url": show.poster_url,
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
    # One grouped query instead of a season count per show (1k+ shows).
    counts = dict(
        db.query(Season.series_id, func.count(Season.id))
        .group_by(Season.series_id)
        .all()
    )
    return [
        _show_out(
            db,
            show,
            global_values=global_values,
            season_count=int(counts.get(show.id, 0)),
        )
        for show in shows
    ]


@router.get("/{show_id}", response_model=ShowDetailOut)
def get_show(show_id: int, db: Session = Depends(get_db)):
    show = _get_show(db, show_id)
    return _show_detail_out(db, show)


@router.get("/{show_id}/metadata/search", response_model=MetadataSearchOut)
def search_metadata(
    show_id: int, query: str = "", db: Session = Depends(get_db)
) -> MetadataSearchOut:
    """Search both providers for a manual match, newest titles first.

    The UI uses this when fuzzy matching fails: the title defaults to the
    show's filename identity, and the user can type the provider's spelling.
    """
    show = _get_show(db, show_id)
    wanted = (query or "").strip() or (show.title or "")
    results: list[MetadataCandidateOut] = []
    if wanted and tmdb.has_key():
        for item in (tmdb.search_tv(wanted) or [])[:8]:
            if not isinstance(item, dict):
                continue
            try:
                tmdb_id = int(item.get("id"))
            except (TypeError, ValueError):
                continue
            results.append(
                MetadataCandidateOut(
                    provider="tmdb",
                    id=tmdb_id,
                    title=item.get("name") or item.get("title") or "",
                    year=year_from_date(item.get("first_air_date")),
                    poster_url=tmdb.image_url(item.get("poster_path"), "w342"),
                    overview=item.get("overview") or None,
                )
            )
    if wanted:
        for raw in (tvmaze.search_shows(wanted) or [])[:8]:
            parsed = tvmaze.parse_show(raw)
            if parsed is None:
                continue
            results.append(
                MetadataCandidateOut(
                    provider="tvmaze",
                    id=parsed["tvmaze_id"],
                    title=parsed.get("title") or "",
                    year=parsed.get("year"),
                    poster_url=parsed.get("poster_url"),
                    overview=parsed.get("overview"),
                )
            )
    return MetadataSearchOut(query=wanted, results=results)


@router.put("/{show_id}/metadata", response_model=ShowDetailOut)
def attach_metadata(
    show_id: int, payload: MetadataAttach, db: Session = Depends(get_db)
):
    """Attach (or clear) one provider row picked by hand on the show page."""
    show = _get_show(db, show_id)
    if payload.provider is None or payload.id is None:
        show.tmdb_id = None
        show.tvmaze_id = None
        show.metadata_source = None
        show.poster_path = None
        show.poster_url = None
        show.backdrop_path = None
        show.overview = None
        show.first_air_date = None
        show.vote_average = None
        show.metadata_checked_at = None
        db.commit()
        return _show_detail_out(db, show)

    if payload.provider == "tmdb":
        if not tmdb.has_key():
            raise HTTPException(status_code=400, detail="TMDB_KEY is not configured")
        season_numbers = {
            season.season_number
            for season in show.seasons
            if season.season_number is not None
        }
        details = tmdb.get_tv_details(
            int(payload.id), season_numbers=season_numbers or None
        )
        if details is None:
            raise HTTPException(status_code=502, detail="TMDB lookup failed")
        show.tmdb_id = int(payload.id)
        show.tvmaze_id = None
        show.poster_url = None
        store_tv_details(
            db, int(payload.id), details, requested_with="manual_match"
        )
        show.metadata_source = "tmdb"
        show.metadata_checked_at = datetime.utcnow()
    else:
        parsed = tvmaze.parse_show(tvmaze.get_show(int(payload.id)))
        if parsed is None:
            raise HTTPException(status_code=502, detail="TVmaze lookup failed")
        library_scan.apply_tvmaze_details(show, parsed)
    db.commit()
    db.refresh(show)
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
