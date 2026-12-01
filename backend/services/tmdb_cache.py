"""Raw TMDB JSON cache and local parsing.

Raw bodies are kept indefinitely. Parsing is cheap and offline, so later
metadata work can re-parse stored JSON instead of refetching from TMDB.
"""
import json
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from models import Episode, Season, Series, TmdbRaw
from services.tmdb import parse_tv_details


def _now() -> datetime:
    return datetime.utcnow()


def store_raw(
    db: Session,
    key: str,
    json_text: str,
    *,
    media_type: str = "tv",
    tmdb_id: Optional[int] = None,
    requested_with: Optional[str] = None,
) -> TmdbRaw:
    """Insert or update one raw TMDB row. Changed JSON is re-parsed later."""
    row = db.get(TmdbRaw, key)
    if row is None:
        row = TmdbRaw(
            key=key,
            media_type=media_type,
            tmdb_id=tmdb_id,
            json_text=json_text,
            requested_with=requested_with,
            fetched_at=_now(),
            parsed_at=None,
        )
        db.add(row)
    else:
        if row.json_text != json_text:
            row.json_text = json_text
            row.parsed_at = None
            row.fetched_at = _now()
        row.media_type = media_type
        if tmdb_id is not None:
            row.tmdb_id = tmdb_id
        if requested_with is not None:
            row.requested_with = requested_with
    db.flush()
    return row


def apply_parsed_details(db: Session, parsed: dict) -> None:
    """Apply parsed fields to existing series/season/episode rows."""
    series_data = parsed.get("series") or {}
    tmdb_id = series_data.get("tmdb_id")
    if tmdb_id is None:
        return
    # One show can be indexed under two titles ("Mayfair Witches" and
    # "Anne Rice's Mayfair Witches"), which creates two Series rows with the
    # same TMDB id. Applying details to only the first row left the other
    # posterless forever, so every row sharing the id is filled.
    series_rows = db.query(Series).filter(Series.tmdb_id == tmdb_id).all()
    if not series_rows:
        return

    for series in series_rows:
        # Do not overwrite Series.title: it is the filename identity used by
        # no-key rescans. TMDB's name stays in the raw JSON for future use.
        for field in (
            "overview",
            "poster_path",
            "backdrop_path",
            "first_air_date",
            "vote_average",
        ):
            value = series_data.get(field)
            if value is not None:
                setattr(series, field, value)
        if series_data.get("poster_path"):
            # A TMDB match supersedes a poster attached from the TVmaze
            # fallback.
            series.poster_url = None
            series.metadata_source = "tmdb"

        for season_data in parsed.get("seasons") or []:
            number = season_data.get("season_number")
            if number is None:
                continue
            season = (
                db.query(Season)
                .filter(
                    Season.series_id == series.id,
                    Season.season_number == number,
                )
                .first()
            )
            if season and season_data.get("tmdb_id") is not None:
                season.tmdb_id = season_data["tmdb_id"]

        for episode_data in parsed.get("episodes") or []:
            number = episode_data.get("episode_number")
            if number is None:
                continue
            season_number = episode_data.get("season_number")
            query = db.query(Episode).join(Season).filter(
                Season.series_id == series.id, Episode.episode_number == number
            )
            if season_number is not None:
                query = query.filter(Season.season_number == season_number)
            episode = query.first()
            if not episode:
                continue
            for field in (
                "tmdb_id",
                "title",
                "overview",
                "runtime_minutes",
                "air_date",
            ):
                value = episode_data.get(field)
                if value is not None:
                    setattr(episode, field, value)


def store_tv_details(
    db: Session,
    tmdb_id: int,
    raw: Any,
    *,
    requested_with: str = "library_scan",
    parse_now: bool = True,
) -> TmdbRaw:
    """Store raw TV details and, by default, parse them into metadata rows.

    Series/season/episode rows must already exist (the caller creates them
    from the scan), otherwise there is nothing to update.
    """
    json_text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
    row = store_raw(
        db,
        f"tv:{tmdb_id}",
        json_text,
        media_type="tv",
        tmdb_id=int(tmdb_id),
        requested_with=requested_with,
    )
    if parse_now:
        try:
            apply_parsed_details(db, parse_tv_details(json_text))
        finally:
            row.parsed_at = _now()
        db.commit()
    return row


def parse_pending(db: Session, limit: Optional[int] = None) -> int:
    """Parse cached rows whose parsed_at is NULL. Invalid JSON still gets marked."""
    query = db.query(TmdbRaw).filter(TmdbRaw.parsed_at.is_(None)).order_by(TmdbRaw.key)
    if limit is not None:
        query = query.limit(limit)
    rows = query.all()
    for row in rows:
        try:
            apply_parsed_details(db, parse_tv_details(row.json_text))
        except Exception:
            # A bad raw body must not block later rows; still mark it parsed.
            pass
        finally:
            row.parsed_at = _now()
    if rows:
        db.commit()
    return len(rows)
