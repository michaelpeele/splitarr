"""TV metadata scan for explicit libraries.

Separate from services/scanner.py, which keeps driving the split-job flow.
Files are discovered only under roots registered on the library; the media
mount itself is never scanned wholesale.
"""
import os
import re
import uuid
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from models import (
    Episode,
    EpisodeFile,
    EpisodeFileSource,
    Library,
    LibraryRoot,
    ScanTask,
    Season,
    Series,
    SplitJob,
)
from services import tmdb
from services.renamer import parse_filename
from services.scanner import is_video_file
from services.tmdb_cache import store_tv_details

# A pending/running library scan older than this is treated as orphaned only
# when no live worker owns it. Scan start and startup both reclaim such rows.
STALE_SCAN_SECONDS = 15 * 60

# Tokens registered by workers in this process. A slow but live worker keeps
# its token here, so timestamp staleness alone cannot cancel it.
_live_workers: set[str] = set()

_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")


def _new_worker_token() -> str:
    return f"{os.getpid()}:{uuid.uuid4().hex}"


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def reclaim_stale_library_scans(
    db: Session, *, now: Optional[datetime] = None, timeout_seconds: Optional[int] = None
) -> int:
    """Cancel orphaned scans that have no live worker and a stale heartbeat."""
    seconds = STALE_SCAN_SECONDS if timeout_seconds is None else timeout_seconds
    cutoff = (now or datetime.utcnow()) - timedelta(seconds=seconds)
    tasks = (
        db.query(ScanTask)
        .filter(
            ScanTask.scope == "library",
            ScanTask.status.in_(["pending", "running"]),
        )
        .all()
    )
    reclaimed = 0
    for task in tasks:
        stamp = task.heartbeat_at or task.updated_at or task.created_at
        if stamp is None or stamp > cutoff:
            continue
        if task.worker_id and task.worker_id in _live_workers:
            continue
        task.status = "cancelled"
        task.error_message = "Reclaimed stale library scan"
        task.current_file = None
        task.worker_id = None
        reclaimed += 1
    if reclaimed:
        db.commit()
    return reclaimed


def _root_ids(db: Session, library_id: int) -> list[int]:
    return [
        row[0]
        for row in db.query(LibraryRoot.id).filter(LibraryRoot.library_id == library_id).all()
    ]


def series_ids_for_library(db: Session, library_id: int) -> list[int]:
    """Series ids with an episode file mapped to one of this library's roots."""
    root_ids = _root_ids(db, library_id)
    if not root_ids:
        return []
    rows = (
        db.query(Series.id)
        .join(Series.seasons)
        .join(Season.episodes)
        .join(Episode.files)
        .join(EpisodeFile.sources)
        .filter(EpisodeFileSource.library_root_id.in_(root_ids))
        .distinct()
        .all()
    )
    return [row[0] for row in rows]


def show_has_library(db: Session, show_id: int) -> bool:
    """True when a show still has at least one active library association."""
    row = (
        db.query(EpisodeFileSource.source_key)
        .join(EpisodeFile)
        .join(Episode)
        .join(Season)
        .filter(Season.series_id == show_id)
        .first()
    )
    return row is not None


def _find_series_by_source_key(db: Session, source_key: str) -> Optional[Series]:
    return (
        db.query(Series)
        .join(Series.seasons)
        .join(Season.episodes)
        .join(Episode.files)
        .join(EpisodeFile.sources)
        .filter(EpisodeFileSource.source_key == source_key)
        .first()
    )


def cleanup_library_metadata(db: Session, library_id: int) -> None:
    """Drop root associations and metadata orphaned by a library deletion."""
    root_ids = _root_ids(db, library_id)
    if not root_ids:
        return

    mappings = (
        db.query(EpisodeFileSource)
        .filter(EpisodeFileSource.library_root_id.in_(root_ids))
        .all()
    )
    affected_file_ids = {row.episode_file_id for row in mappings}
    affected_series_ids = set()
    for file_id in affected_file_ids:
        episode_file = db.get(EpisodeFile, file_id)
        if episode_file and episode_file.episode:
            affected_series_ids.add(episode_file.episode.season.series_id)
    for mapping in mappings:
        db.delete(mapping)
    db.flush()

    for file_id in affected_file_ids:
        episode_file = db.get(EpisodeFile, file_id)
        if not episode_file:
            continue
        remaining = (
            db.query(EpisodeFileSource.source_key)
            .filter(EpisodeFileSource.episode_file_id == file_id)
            .count()
        )
        has_split_job = (
            db.query(SplitJob.id).filter(SplitJob.episode_file_id == file_id).count()
        )
        if remaining == 0 and not has_split_job:
            db.delete(episode_file)
    db.flush()

    for episode in db.query(Episode).all():
        if episode.season.series_id in affected_series_ids and not episode.files:
            db.delete(episode)
    db.flush()
    for season in db.query(Season).all():
        if season.series_id in affected_series_ids and not season.episodes:
            db.delete(season)
    db.flush()
    for series in db.query(Series).all():
        if series.id in affected_series_ids and not series.seasons and series.profile is None:
            db.delete(series)
    db.flush()


def _collect_files(db: Session, library: Library) -> list[tuple]:
    """Return (root, absolute path, relative path, stable key) per video file."""
    found = []
    for root in library.roots:
        if not root.path or not os.path.isdir(root.path):
            continue
        for dirpath, _, filenames in os.walk(root.path):
            for filename in filenames:
                full_path = os.path.join(dirpath, filename)
                if not is_video_file(full_path):
                    continue
                relative = os.path.relpath(full_path, root.path)
                stable_key = f"{root.id}:{relative}"
                found.append((root, full_path, relative, stable_key))
    found.sort(key=lambda item: item[3])
    return found


def _title_and_year(filename: str, parsed_title: str) -> tuple[str, Optional[int]]:
    """Strip a trailing release year from the parsed title for TMDB lookup."""
    stem = os.path.splitext(os.path.basename(filename))[0]
    matches = list(_YEAR_RE.finditer(stem))
    if not matches:
        return parsed_title, None
    year = int(matches[-1].group(1))
    without_year = _YEAR_RE.sub(" ", parsed_title or "")
    title = re.sub(r"[\s._()\[\]]+", " ", without_year).strip(" -")
    return (title or parsed_title), year


def _result_year(result: dict) -> Optional[int]:
    date = result.get("first_air_date")
    if isinstance(date, str) and len(date) >= 4 and date[:4].isdigit():
        return int(date[:4])
    return None


def _pick_result(results: Optional[list], title: str, year: Optional[int]) -> Optional[int]:
    """Pick one TMDB id; never guess when a dated search stays ambiguous."""
    wanted = normalize_title(title)
    candidates = []
    for result in results or []:
        if not isinstance(result, dict):
            continue
        try:
            tmdb_id = int(result.get("id"))
        except (TypeError, ValueError):
            continue
        if year is not None and _result_year(result) != year:
            continue
        name = normalize_title(result.get("name") or result.get("title") or "")
        candidates.append((tmdb_id, name))

    if not candidates:
        return None
    # A year filter can leave one unrelated show. Identity still requires a
    # normalized title match; never take a guess.
    exact = [item for item in candidates if item[1] == wanted]
    return exact[0][0] if len(exact) == 1 else None


def _lookup_tmdb(title: str, year: Optional[int]) -> tuple[Optional[int], Optional[dict]]:
    """Search and fetch details. No key means no network and no metadata."""
    if not tmdb.has_key():
        return None, None
    results = tmdb.search_tv(title, year=year) or []
    tmdb_id = _pick_result(results, title, year)
    if tmdb_id is None:
        return None, None
    return tmdb_id, tmdb.get_tv_details(tmdb_id)


def _find_series(db: Session, title: str, tmdb_id: Optional[int]) -> Optional[Series]:
    if tmdb_id is not None:
        existing = db.query(Series).filter(Series.tmdb_id == tmdb_id).first()
        if existing:
            return existing
    wanted = normalize_title(title)
    if not wanted:
        return None
    for existing in db.query(Series).all():
        if normalize_title(existing.title or "") == wanted:
            return existing
    return None


def _process_file(
    db: Session,
    file_path: str,
    stable_key: str,
    lookup_cache: dict,
) -> Optional[tuple[int, dict]]:
    """Create metadata rows for one file. Returns TMDB details to apply later."""
    parsed = parse_filename(os.path.basename(file_path))
    if not parsed:
        return None

    parsed_title, season_number, episode_numbers = parsed
    title, year = _title_and_year(os.path.basename(file_path), parsed_title)
    cache_key = (normalize_title(title), year)
    if cache_key not in lookup_cache:
        lookup_cache[cache_key] = _lookup_tmdb(title, year)
    tmdb_id, details = lookup_cache[cache_key]

    series = _find_series_by_source_key(db, stable_key)
    if series is None:
        series = _find_series(db, title, tmdb_id)
    if series is None:
        series = Series(title=title, tmdb_id=tmdb_id)
        db.add(series)
        db.flush()
    elif tmdb_id is not None and series.tmdb_id is None:
        series.tmdb_id = tmdb_id

    season = (
        db.query(Season)
        .filter(Season.series_id == series.id, Season.season_number == season_number)
        .first()
    )
    if season is None:
        season = Season(series_id=series.id, season_number=season_number)
        db.add(season)
        db.flush()

    root_id = int(stable_key.split(":", 1)[0])
    mapping = db.get(EpisodeFileSource, stable_key)
    if mapping:
        episode_file = db.get(EpisodeFile, mapping.episode_file_id)
    else:
        episode_file = None

    if episode_file is None:
        # Reuse split-scanner rows by real path. Never steal a row owned by a
        # different root: a new source row is created for each root instead.
        episode_file = (
            db.query(EpisodeFile).filter(EpisodeFile.file_path == file_path).first()
        )
    if episode_file is None:
        episode_file = EpisodeFile(file_path=file_path, source_key=stable_key)
        db.add(episode_file)
        db.flush()

    if episode_file.source_key is None:
        episode_file.source_key = stable_key
    if mapping is None:
        mapping = EpisodeFileSource(
            source_key=stable_key,
            episode_file_id=episode_file.id,
            library_root_id=root_id,
            file_path=file_path,
        )
        db.add(mapping)
    else:
        mapping.episode_file_id = episode_file.id
        mapping.library_root_id = root_id
        mapping.file_path = file_path

    stat = os.stat(file_path)
    episode_file.file_path = file_path
    episode_file.file_size = stat.st_size
    episode_file.mtime = stat.st_mtime

    first_episode = None
    for episode_number in episode_numbers:
        episode = (
            db.query(Episode)
            .filter(
                Episode.season_id == season.id,
                Episode.episode_number == episode_number,
            )
            .first()
        )
        if episode is None:
            episode = Episode(season_id=season.id, episode_number=episode_number)
            db.add(episode)
            db.flush()
        if first_episode is None:
            first_episode = episode

    if first_episode is not None:
        episode_file.episode_id = first_episode.id

    db.flush()
    if tmdb_id is not None and details:
        return tmdb_id, details
    return None


def _run_library_scan_impl(db: Session, task: ScanTask, worker_token: str) -> None:
    task_id = task.id
    library_id = task.scope_id
    lookup_cache: dict = {}
    pending_details: dict[int, dict] = {}
    failures = 0
    try:
        db.refresh(task)
        if task.status == "cancelled":
            return
        task.status = "running"
        task.worker_id = worker_token
        task.heartbeat_at = datetime.utcnow()
        task.error_message = None
        db.commit()

        library = db.get(Library, library_id)
        if library is None:
            raise RuntimeError(f"Library {library_id} no longer exists")

        files = _collect_files(db, library)
        task.total_files = len(files)
        db.commit()

        for index, (root, file_path, relative_path, stable_key) in enumerate(files, 1):
            db.refresh(task)
            if task.status == "cancelled":
                break

            task.current_file = stable_key
            task.processed_files = index
            task.heartbeat_at = datetime.utcnow()
            db.commit()

            try:
                details = _process_file(db, file_path, stable_key, lookup_cache)
                if details:
                    pending_details[details[0]] = details[1]
                db.commit()
            except Exception as exc:
                failures += 1
                db.rollback()
                task = db.get(ScanTask, task_id)
                if task:
                    task.error_message = f"{stable_key}: {exc}"
                    db.commit()

        for tmdb_id, details in pending_details.items():
            store_tv_details(db, tmdb_id, details)
        db.commit()

    except Exception as exc:
        db.rollback()
        failed_task = db.get(ScanTask, task_id)
        if failed_task:
            failed_task.status = "failed"
            failed_task.error_message = str(exc)
            failed_task.current_file = None
            failed_task.worker_id = None
            db.commit()
        return

    db.refresh(task)
    if task.status != "cancelled":
        task.status = "partial" if failures else "completed"
    task.current_file = None
    task.worker_id = None
    db.commit()


def run_library_scan(db: Session, task: ScanTask) -> None:
    """Run one scan with a live worker token so stale reclaim cannot kill it."""
    token = _new_worker_token()
    _live_workers.add(token)
    try:
        _run_library_scan_impl(db, task, token)
    finally:
        _live_workers.discard(token)
