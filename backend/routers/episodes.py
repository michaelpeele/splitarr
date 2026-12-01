"""Per-episode review actions bound to the existing split queue."""
import logging
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import exists, or_, update
from sqlalchemy.orm import Session

from database import get_db
from models import (
    Episode,
    EpisodeFile,
    EpisodeFileSource,
    MediaFile,
    Season,
    Series,
    SplitJob,
)
from schemas import (
    BatchEpisodeRequest,
    BatchOut,
    EpisodeContextOut,
    EpisodeOverrideRequest,
    EpisodeReviewOut,
    FlaggedEpisodeOut,
    SplitJobOut,
)
from services import profiles
from services.split_review import prepare_job_approval, schedule_job_split

logger = logging.getLogger("splitarr.episodes")

router = APIRouter()


def _get_episode(db: Session, episode_id: int) -> Episode:
    episode = db.get(Episode, episode_id)
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")
    return episode


def _episode_job_clause(db: Session, episode: Episode):
    """Match jobs linked to this episode's file and source-map identities."""
    files = list(episode.files)
    file_ids = [file.id for file in files]
    source_paths = set()
    for file in files:
        if file.file_path:
            source_paths.add(file.file_path)
        if file.source_key:
            source_paths.add(file.source_key)

    if file_ids:
        mapped_sources = (
            db.query(EpisodeFileSource)
            .filter(EpisodeFileSource.episode_file_id.in_(file_ids))
            .all()
        )
        for source in mapped_sources:
            if source.file_path:
                source_paths.add(source.file_path)
            if source.source_key:
                source_paths.add(source.source_key)

    clauses = []
    if file_ids:
        clauses.append(SplitJob.episode_file_id.in_(file_ids))
    if source_paths:
        clauses.append(SplitJob.source_path.in_(source_paths))
    if not clauses:
        return None
    return or_(*clauses) if len(clauses) > 1 else clauses[0]


def _find_awaiting_job(db: Session, episode: Episode) -> SplitJob | None:
    """Find an awaiting-review job linked to this episode."""
    clause = _episode_job_clause(db, episode)
    if clause is None:
        return None

    return (
        db.query(SplitJob)
        .filter(SplitJob.status == "awaiting_review")
        .filter(clause)
        .order_by(SplitJob.created_at.desc(), SplitJob.id.desc())
        .first()
    )


def _cancel_awaiting_jobs(db: Session, episode: Episode) -> None:
    """Cancel review jobs so an approved episode cannot later be split."""
    clause = _episode_job_clause(db, episode)
    if clause is None:
        return

    db.execute(
        update(SplitJob)
        .where(SplitJob.status == "awaiting_review", clause)
        .values(status="cancelled")
        .execution_options(synchronize_session="fetch")
    )


def _review_out(episode: Episode) -> EpisodeReviewOut:
    return EpisodeReviewOut(
        id=episode.id,
        approved_as_is=bool(episode.approved_as_is),
        override_point=episode.override_point,
        reviewed_at=episode.reviewed_at,
        potential_double=any(bool(file.potential_double) for file in episode.files),
    )


@router.get("/flagged", response_model=list[FlaggedEpisodeOut])
def flagged_episodes(db: Session = Depends(get_db)):
    """Unreviewed episodes whose file is still flagged as a possible double."""
    rows = (
        db.query(Episode, EpisodeFile, Season, Series)
        .join(EpisodeFile, EpisodeFile.episode_id == Episode.id)
        .join(Season, Episode.season_id == Season.id)
        .join(Series, Season.series_id == Series.id)
        .filter(EpisodeFile.potential_double.is_(True))
        .filter(Episode.reviewed_at.is_(None))
        .filter(Episode.approved_as_is.is_(False))
        # A file with split outputs is already handled, even when a queue
        # approval never wrote episode review state.
        .filter(~exists().where(MediaFile.episode_file_id == EpisodeFile.id))
        .order_by(
            Series.title,
            Season.season_number,
            Episode.episode_number,
            EpisodeFile.file_path,
        )
        .all()
    )
    seen: set[int] = set()
    flagged: list[FlaggedEpisodeOut] = []
    for episode, episode_file, season, series in rows:
        if episode.id in seen:
            continue
        seen.add(episode.id)
        flagged.append(
            FlaggedEpisodeOut(
                id=episode.id,
                show_id=series.id,
                show_title=series.title or "Unknown show",
                season_number=season.season_number,
                episode_number=episode.episode_number,
                title=episode.title,
                file_path=episode_file.file_path,
                duration_seconds=episode_file.duration_seconds,
            )
        )
    return flagged


def _apply_approve_as_is(db: Session, episode: Episode) -> None:
    """Mark one episode kept whole and retire any live review job."""
    _cancel_awaiting_jobs(db, episode)
    episode.approved_as_is = True
    episode.override_point = None
    episode.reviewed_at = datetime.utcnow()
    for file in episode.files:
        file.potential_double = False


@router.post("/batch/approve-as-is", response_model=BatchOut)
def batch_approve_as_is(
    body: BatchEpisodeRequest, db: Session = Depends(get_db)
):
    """Keep several flagged episodes as they are in one request."""
    ids = list(dict.fromkeys(body.episode_ids))
    episodes = db.query(Episode).filter(Episode.id.in_(ids)).all()
    for episode in episodes:
        _apply_approve_as_is(db, episode)
    db.commit()
    return BatchOut(
        updated=len(episodes), skipped=len(ids) - len(episodes)
    )


@router.get("/{episode_id}/context", response_model=EpisodeContextOut)
def episode_context(episode_id: int, db: Session = Depends(get_db)):
    """Resolve an episode to its show so the review page needs one lookup."""
    episode = _get_episode(db, episode_id)
    season = db.get(Season, episode.season_id)
    if season is None:
        raise HTTPException(status_code=404, detail="Season not found")
    return EpisodeContextOut(
        id=episode.id,
        show_id=season.series_id,
        season_id=season.id,
        season_number=season.season_number,
        episode_number=episode.episode_number,
    )


@router.post("/{episode_id}/approve-as-is", response_model=EpisodeReviewOut)
def approve_as_is(episode_id: int, db: Session = Depends(get_db)):
    """Mark an episode reviewed with no split needed."""
    episode = _get_episode(db, episode_id)
    _apply_approve_as_is(db, episode)
    db.commit()
    return _review_out(episode)


@router.post("/{episode_id}/override", response_model=EpisodeReviewOut)
def override_split_point(
    episode_id: int,
    body: EpisodeOverrideRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Select a split point on an existing awaiting-review job."""
    episode = _get_episode(db, episode_id)
    job = _find_awaiting_job(db, episode)
    if job is None:
        raise HTTPException(
            status_code=409,
            detail="No split job awaiting review for this episode",
        )

    episode.approved_as_is = False
    episode.override_point = body.selected_time
    episode.reviewed_at = datetime.utcnow()

    prepare_job_approval(db, job, body.selected_time)
    db.commit()

    try:
        profiles.record_split_selection(db, job, body.selected_time, "override")
    except Exception:
        logger.exception("Failed to record split history for job %s", job.id)

    schedule_job_split(background_tasks, job.id)
    return _review_out(episode)


@router.get("/{episode_id}/history", response_model=list[SplitJobOut])
def episode_history(episode_id: int, db: Session = Depends(get_db)):
    """Split jobs for this episode, oldest first, for parent/child lineage."""
    episode = _get_episode(db, episode_id)
    clause = _episode_job_clause(db, episode)
    if clause is None:
        return []
    return (
        db.query(SplitJob)
        .filter(clause)
        .order_by(SplitJob.created_at.asc(), SplitJob.id.asc())
        .all()
    )


@router.post("/{episode_id}/clear-review", response_model=EpisodeReviewOut)
def clear_review(episode_id: int, db: Session = Depends(get_db)):
    """Reset review state without restoring a stale double flag."""
    episode = _get_episode(db, episode_id)
    episode.approved_as_is = False
    episode.override_point = None
    episode.reviewed_at = None
    db.commit()
    return _review_out(episode)
