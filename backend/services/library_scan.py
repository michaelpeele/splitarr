"""TV metadata scan for explicit libraries.

Separate from services/scanner.py, which keeps driving the split-job flow.
Files are discovered only under roots registered on the library; the media
mount itself is never scanned wholesale.
"""
import hashlib
import logging
import os
import re
import time
import uuid
from datetime import datetime, timedelta
from typing import NamedTuple, Optional

from sqlalchemy.orm import Session

from models import (
    Episode,
    EpisodeFile,
    EpisodeFileSource,
    Library,
    LibraryRoot,
    MediaFile,
    ScanTask,
    ScanFingerprint,
    Season,
    Series,
    SplitJob,
)
from services import runtime_threshold, tmdb, tvmaze
from services.detector import probe_file_info
from services.renamer import covered_episode_count, parse_filename
from services.runtime_heuristic import evaluate_runtime, positive_number
from services.scanner import is_video_file
from services.settings_store import get_setting
from services.titles import (
    normalize_title,
    title_contains,
    without_leading_article,
    year_from_date,
)
from services.tmdb_cache import store_tv_details

# A pending/running library scan older than this is treated as orphaned only
# when no live worker owns it. Scan start and startup both reclaim such rows.
STALE_SCAN_SECONDS = 15 * 60

# A show whose lookup found nothing is retried after this long (or immediately
# on a `full=true` scan). Re-reading every episode of an unmatched show on each
# rescan was 3k+ files per scan and never produced a poster.
METADATA_RETRY_AFTER = timedelta(hours=24)

# Tokens registered by workers in this process. A slow but live worker keeps
# its token here, so timestamp staleness alone cannot cancel it.
_live_workers: set[str] = set()

logger = logging.getLogger(__name__)

_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")

# NAS housekeeping folders that never hold library media. Pruned during the
# walk so recycle bins and thumbnail caches are not scanned as content.
_SKIP_DIR_NAMES = frozenset(
    {
        "#recycle", "@eadir", "#snapshot", "$recycle.bin", "@recycle",
        ".trash", ".trash-1000",
        # Splitarr's own archive of pre-split originals: those files are kept
        # for a week, not catalogued as library media.
        ".splitarr-archive",
    }
)


def _file_matches_stat(episode_file: EpisodeFile, stat: os.stat_result) -> bool:
    """True when stored size/mtime still describe the file on disk."""
    return (
        episode_file.file_size is not None
        and episode_file.mtime is not None
        and episode_file.file_size == stat.st_size
        and abs(episode_file.mtime - stat.st_mtime) < 1e-9
    )


def _new_worker_token() -> str:
    return f"{os.getpid()}:{uuid.uuid4().hex}"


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


def active_library_scan(db: Session) -> Optional[ScanTask]:
    """Return the pending/running library scan, or None when idle."""
    return (
        db.query(ScanTask)
        .filter(
            ScanTask.scope == "library",
            ScanTask.status.in_(["pending", "running"]),
        )
        .order_by(ScanTask.id.desc())
        .first()
    )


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


def _target_object(db: Session, target_scope: str, target_id: int):
    model = {"show": Series, "season": Season, "episode": Episode}.get(target_scope)
    return db.get(model, target_id) if model else None


def _title_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())


def source_keys_for_target(
    db: Session,
    library_id: int,
    target_scope: str,
    target_id: int,
    *,
    target=None,
    candidates=None,
) -> list[str]:
    """Stable source keys for one show/season/episode inside a library.

    Includes on-disk files that parse to the target even when they have no
    EpisodeFileSource row yet. New files must be scanned, not skipped.
    """
    root_ids = _root_ids(db, library_id)
    if not root_ids or target_scope not in ("show", "season", "episode"):
        return []
    query = (
        db.query(EpisodeFileSource.source_key)
        .join(EpisodeFile)
        .join(Episode)
        .join(Season)
        .filter(EpisodeFileSource.library_root_id.in_(root_ids))
    )
    if target_scope == "show":
        query = query.filter(Season.series_id == target_id)
    elif target_scope == "season":
        query = query.filter(Season.id == target_id)
    else:
        query = query.filter(Episode.id == target_id)
    keys = [row[0] for row in query.distinct().all()]

    if target is None:
        target = _target_object(db, target_scope, target_id)
    if target is None:
        return keys
    if target_scope == "show":
        series, season_number, episode_number = target, None, None
    elif target_scope == "season":
        series, season_number, episode_number = target.series, target.season_number, None
    else:
        series = target.season.series
        season_number = target.season.season_number
        episode_number = target.episode_number
    if series is None:
        return keys

    if candidates is None:
        # Never walk the disk from a request handler; the scan itself discovers
        # new files while walking the target folders.
        candidates = []
    for _, file_path, _, stable_key in candidates:
        if stable_key in keys:
            continue
        parsed = parse_filename(os.path.basename(file_path))
        if parsed is None:
            continue
        parsed_title, parsed_season, parsed_episodes = parsed
        if _title_key(parsed_title) != _title_key(series.title):
            continue
        if season_number is not None and parsed_season != season_number:
            continue
        if episode_number is not None and episode_number not in (parsed_episodes or []):
            continue
        keys.append(stable_key)
    return keys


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


def merge_duplicate_series(db: Session) -> int:
    """Fold Series rows that share a TMDB id into the oldest one.

    One show can be indexed under two titles from its filenames ("Mayfair
    Witches" and "Anne Rice's Mayfair Witches"), which made two cards with the
    seasons split between them. A shared TMDB id proves they are the same
    show, so the extra rows' seasons, files and profile move to the first row.
    """
    groups: dict[int, list[int]] = {}
    rows = (
        db.query(Series.id, Series.tmdb_id)
        .filter(Series.tmdb_id.isnot(None))
        .order_by(Series.id)
        .all()
    )
    for series_id, tmdb_id in rows:
        groups.setdefault(int(tmdb_id), []).append(int(series_id))

    merged = 0
    for ids in groups.values():
        if len(ids) < 2:
            continue
        keep = db.get(Series, ids[0])
        if keep is None:
            continue
        for duplicate_id in ids[1:]:
            if _merge_series_into(db, keep, duplicate_id):
                merged += 1
    if merged:
        db.commit()
        logger.info("merged %d duplicate series rows", merged)
    return merged


def _merge_series_into(db: Session, keep: Series, duplicate_id: int) -> bool:
    duplicate = db.get(Series, duplicate_id)
    if duplicate is None or duplicate.id == keep.id:
        return False

    # Keep the filename title, but take any display metadata the first row
    # never received.
    for field in (
        "overview",
        "poster_path",
        "backdrop_path",
        "poster_url",
        "first_air_date",
        "vote_average",
        "metadata_source",
        "tvmaze_id",
        "metadata_checked_at",
        "synced_at",
    ):
        if not getattr(keep, field) and getattr(duplicate, field):
            setattr(keep, field, getattr(duplicate, field))

    for season in list(duplicate.seasons):
        target = (
            db.query(Season)
            .filter(
                Season.series_id == keep.id,
                Season.season_number == season.season_number,
            )
            .first()
        )
        if target is None:
            # Re-parent through the relationship: assigning only the FK would
            # leave the season in duplicate.seasons, whose delete-orphan
            # cascade then removed it (with its files) when the row was
            # deleted.
            season.series = keep
            db.flush()
            continue
        # Both rows already have this season: fold the episodes by number.
        for episode in list(season.episodes):
            existing = (
                db.query(Episode)
                .filter(
                    Episode.season_id == target.id,
                    Episode.episode_number == episode.episode_number,
                )
                .first()
            )
            if existing is None:
                episode.season = target
                db.flush()
                continue
            for episode_file in list(episode.files):
                episode_file.episode = existing
            db.flush()
            db.delete(episode)
            db.flush()
        db.delete(season)
        db.flush()

    if duplicate.profile is not None:
        if keep.profile is None:
            duplicate.profile.series = keep
            db.flush()
        else:
            db.delete(duplicate.profile)
            db.flush()

    db.delete(duplicate)
    db.flush()
    return True


class ScanWalk(NamedTuple):
    """Result of walking a library without listing untouched folders."""

    files: list
    total_files: int
    unchanged_files: int
    skipped_folders: int
    # Folders that contain real subfolders: their file_count is only the files
    # directly inside, so they must never be skipped by directory mtime.
    parent_keys: set


def _mapped_count(db: Session, group: list[tuple]) -> int:
    keys = [item[3] for item in group]
    if not keys:
        return 0
    return (
        db.query(EpisodeFileSource)
        .filter(EpisodeFileSource.source_key.in_(keys))
        .count()
    )


def _folder_mappings_intact(db: Session, folder_key: str, mapped_count: int) -> bool:
    """True when a folder still has exactly the mappings stored with it.

    Directory mtime proves the folder's entries did not change; this proves the
    database still indexes them and the show metadata is complete, so a folder
    whose rows were cleaned up is crawled again instead of skipped.
    """
    _root_id, relative = folder_key.split(":", 1)
    if not relative:
        return False
    rows = (
        db.query(EpisodeFileSource.source_key, EpisodeFileSource.episode_file_id)
        .filter(
            EpisodeFileSource.source_key.startswith(f"{folder_key}/", autoescape=True)
        )
        .all()
    )
    if len(rows) != mapped_count:
        return False
    file_ids = {file_id for _, file_id in rows}
    if not file_ids:
        return True
    files = db.query(EpisodeFile).filter(EpisodeFile.id.in_(file_ids)).all()
    if len(files) != len(file_ids):
        return False
    for episode_file in files:
        episode = episode_file.episode
        if episode is None or episode.season is None:
            return False
        if not _series_metadata_complete(db, episode.season.series):
            return False
    return True


def _target_dirs(
    db: Session, target_scope: str, target_id: int
) -> Optional[dict[int, list[str]]]:
    """Folders a scoped scan needs to visit, per library root.

    A show scan starts at the show folder so a brand-new season is still found; a
    season or episode scan starts at its own folder. Unknown targets return None
    and the caller falls back to a full walk.
    """
    series_id = None
    if target_scope == "show":
        show = db.get(Series, target_id)
        series_id = show.id if show else None
    elif target_scope == "season":
        season = db.get(Season, target_id)
        series_id = season.series_id if season else None
    elif target_scope == "episode":
        episode = db.get(Episode, target_id)
        series_id = episode.season.series_id if episode and episode.season else None
    if series_id is None:
        return None

    rows = (
        db.query(EpisodeFileSource.source_key)
        .join(EpisodeFile, EpisodeFileSource.episode_file_id == EpisodeFile.id)
        .join(Episode, EpisodeFile.episode_id == Episode.id)
        .join(Season, Episode.season_id == Season.id)
        .filter(Season.series_id == series_id)
        .distinct()
        .all()
    )
    dirs: dict[int, set[str]] = {}
    for (key,) in rows:
        try:
            root_id, relative = key.split(":", 1)
        except ValueError:
            continue
        if target_scope == "show":
            folder = os.path.dirname(os.path.dirname(relative))
        else:
            folder = os.path.dirname(relative)
        dirs.setdefault(int(root_id), set()).add(folder)
    if not dirs:
        return None
    return {root_id: sorted(values) for root_id, values in dirs.items()}


def _walk_library(
    db: Session,
    library: Library,
    task: Optional[ScanTask] = None,
    *,
    full: bool = False,
    only_dirs: Optional[dict[int, list[str]]] = None,
) -> ScanWalk:
    """Walk roots, skipping untouched season folders without listing them.

    A metadata scan stores each season's directory mtime with its fingerprint.
    When that mtime and the indexed row count still match, the folder is skipped
    without a scandir or a per-file stat, which is what makes a rescan cheap on
    a network share. `full=True` lists everything (probe scans and the explicit
    full-scan option), and is the recovery path for an in-place file edit.
    """
    found: list[tuple] = []
    total = 0
    unchanged = 0
    skipped_folders = 0
    parent_keys: set[str] = set()
    last_publish = time.monotonic()
    cancelled = False

    def publish(dir_path: str) -> bool:
        nonlocal last_publish
        if task is None or time.monotonic() - last_publish < 2.0:
            return False
        task.total_files = total
        task.unchanged_files = unchanged
        task.current_file = f"finding files · {dir_path}"
        task.heartbeat_at = datetime.utcnow()
        db.commit()
        db.refresh(task)
        last_publish = time.monotonic()
        return task.status == "cancelled"

    def visit(root, relative_dir: str) -> None:
        nonlocal total, unchanged, skipped_folders, cancelled
        if cancelled:
            return
        base = root.path
        dir_path = os.path.join(base, relative_dir) if relative_dir else base
        try:
            dir_stat = os.stat(dir_path)
        except OSError:
            return
        if publish(dir_path):
            cancelled = True
            return

        folder_key = f"{root.id}:{relative_dir}"
        if not full and relative_dir:
            stored = db.get(ScanFingerprint, folder_key)
            if (
                stored is not None
                and stored.dir_mtime is not None
                and abs(stored.dir_mtime - dir_stat.st_mtime) < 1e-6
                and stored.file_count is not None
                and stored.file_count == (stored.mapped_count or 0)
                and _folder_mappings_intact(db, folder_key, stored.mapped_count or 0)
            ):
                total += stored.file_count
                unchanged += stored.file_count
                skipped_folders += 1
                return

        try:
            entries = list(os.scandir(dir_path))
        except OSError:
            return

        videos = []
        subdirs = []
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name.casefold() not in _SKIP_DIR_NAMES:
                        subdirs.append(entry.name)
                elif is_video_file(entry.name) and (
                    entry.is_file(follow_symlinks=False) or entry.is_symlink()
                ):
                    # Broken symlinks still belong to the scan: _process_file
                    # reports them as a per-file failure (partial scan).
                    videos.append(entry)
            except OSError:
                continue

        if subdirs:
            parent_keys.add(folder_key)

        if videos:
            total += len(videos)
            stats = []
            for entry in videos:
                try:
                    stats.append((entry.name, entry.stat(follow_symlinks=False)))
                except OSError:
                    return
            relative_paths = [os.path.relpath(entry.path, base) for entry in videos]
            group = [
                (root, entry.path, relative, f"{root.id}:{relative}")
                for entry, relative in zip(videos, relative_paths)
            ]
            fingerprint = _fingerprint(stats)
            stored = None if full else db.get(ScanFingerprint, folder_key)
            if (
                stored is not None
                and stored.fingerprint == fingerprint
                and stored.file_count == len(videos)
                and _folder_still_indexed(db, group)
            ):
                unchanged += len(videos)
                skipped_folders += 1
                _store_fingerprint(
                    db,
                    folder_key,
                    fingerprint,
                    len(videos),
                    mapped_count=_mapped_count(db, group),
                    dir_mtime=dir_stat.st_mtime if not subdirs else None,
                )
            else:
                found.extend(group)
            # Even a fingerprinted folder must keep walking its subfolders:
            # a season folder can carry an Extras tree of its own.

        for name in sorted(subdirs):
            visit(root, os.path.join(relative_dir, name) if relative_dir else name)

    for root in library.roots:
        if not root.path or not os.path.isdir(root.path):
            continue
        if only_dirs is not None and root.id not in only_dirs:
            # A scoped scan only needs the roots its target lives on; walking
            # the others inflated the progress counters and cost a full list
            # of the whole library for one season.
            continue
        starts = only_dirs[root.id] if only_dirs is not None else [""]
        for relative_dir in sorted(starts or [""]):
            visit(root, relative_dir)
        if cancelled:
            break

    found.sort(key=lambda item: item[3])
    return ScanWalk(found, total, unchanged, skipped_folders, parent_keys)


def _title_and_year(filename: str, parsed_title: str) -> tuple[str, Optional[int]]:
    """Strip a trailing release year from the parsed title for TMDB lookup."""
    stem = os.path.splitext(os.path.basename(filename))[0]
    matches = list(_YEAR_RE.finditer(stem))
    if not matches:
        return parsed_title, None
    year = int(matches[-1].group(1))
    without_year = _YEAR_RE.sub(" ", parsed_title or "")
    title = re.sub(r"[\s._()\[\]]+", " ", without_year).strip(" -")
    if not title:
        # "1923" is the show's name, not its release year. Keeping the year
        # here made the search filter on first_air_date_year=1923 and find
        # nothing, so a title that is only a year is looked up without one.
        return parsed_title, None
    return title, year


def _result_year(result: dict) -> Optional[int]:
    return year_from_date(result.get("first_air_date"))


def _result_popularity(result: dict) -> Optional[float]:
    value = result.get("popularity")
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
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
        candidates.append((tmdb_id, name, _result_popularity(result)))

    if not candidates:
        return None
    # A year filter can leave one unrelated show. Identity still requires a
    # normalized title match; never take a guess.
    exact = [item for item in candidates if item[1] == wanted]
    if len(exact) == 1:
        return exact[0][0]
    if len(exact) > 1:
        # Same title, different shows (Curious George exists twice: 1980 and
        # 2006). With no year, TMDB popularity is the only separating signal;
        # use it only when it gives a single clear winner and the title still
        # matches exactly, so unrelated results can never win here.
        ranked = sorted(exact, key=lambda item: item[2] or 0.0, reverse=True)
        leader = ranked[0][2]
        runner_up = ranked[1][2] or 0.0
        if leader is not None and leader > runner_up:
            return ranked[0][0]

    # "The Backrooms" is the same title as "Backrooms", but "Into the
    # Backrooms" also contains it; accept an article-insensitive equality only
    # when exactly one candidate matches.
    bare_wanted = without_leading_article(wanted)
    articleless = [
        item
        for item in candidates
        if item[1] != wanted and without_leading_article(item[1]) == bare_wanted
    ]
    if len(articleless) == 1:
        return articleless[0][0]

    # Providers use different names for the same show ("Fushigi Yugi: The
    # Mysterious Play" vs "Fushigi Yuugi"), and year-less searches of a short
    # title return unrelated hits. Accept containment only when it is unique
    # among the results, so an ambiguous search still resolves to nothing.
    contained = [item for item in candidates if title_contains(item[1], wanted)]
    if len(contained) == 1:
        return contained[0][0]
    return None


# Reserved lookup_cache slot: seasons present on disk, keyed by show title.
_SEASONS_CACHE_KEY = "__seasons_by_title__"


def _seasons_present(files: list[tuple]) -> dict[tuple[str, Optional[int]], set[int]]:
    """Season numbers on disk per show, so TMDB is only asked for those.

    get_tv_details makes one request per season; fetching every TMDB season
    of a long-running show could stall a scan for minutes on a slow link.
    """
    seasons: dict[tuple[str, Optional[int]], set[int]] = {}
    for _, file_path, _, _ in files:
        parsed = parse_filename(os.path.basename(file_path))
        if parsed is None:
            continue
        title, season_number, _episodes = parsed
        if season_number is None:
            continue
        title, year = _title_and_year(file_path, title)
        seasons.setdefault((normalize_title(title), year), set()).add(
            int(season_number)
        )
    return seasons


def _lookup_tmdb(
    title: str, year: Optional[int], season_numbers: Optional[set[int]] = None
) -> tuple[Optional[int], Optional[dict]]:
    """Search and fetch details. No key means no network and no metadata."""
    if not tmdb.has_key():
        return None, None
    results = tmdb.search_tv(title, year=year) or []
    tmdb_id = _pick_result(results, title, year)
    if tmdb_id is None and year is not None:
        # A filename year can name a later season or a re-release, not the
        # first air date, so retry once without the server-side year filter.
        results = tmdb.search_tv(title) or []
        tmdb_id = _pick_result(results, title, None)
    if tmdb_id is None:
        return None, None
    return tmdb_id, tmdb.get_tv_details(tmdb_id, season_numbers=season_numbers)


def _lookup_tvmaze(title: str, year: Optional[int]) -> Optional[dict]:
    """Keyless fallback used only after TMDB finds nothing.

    TMDB_KEY is the app's "metadata enabled" switch: without it a scan never
    touches the network, exactly as before this fallback existed.
    """
    if not tmdb.has_key():
        return None
    return tvmaze.lookup_show(title, year)


def _lookup_series(
    title: str, year: Optional[int], season_numbers: Optional[set[int]] = None
) -> tuple[Optional[int], Optional[dict], Optional[dict]]:
    """Resolve one show: TMDB first, then TVmaze. (tmdb_id, details, fallback)."""
    tmdb_id, details = _lookup_tmdb(title, year, season_numbers)
    if tmdb_id is not None:
        return tmdb_id, details, None
    return None, None, _lookup_tvmaze(title, year)


def apply_tvmaze_details(series: Series, show: dict) -> None:
    """Copy one parsed TVmaze show onto a series row.

    Series.title stays the filename identity; only display/metadata fields
    change. Season and episode numbering remain whatever the filenames say.
    """
    series.tvmaze_id = show.get("tvmaze_id") or series.tvmaze_id
    series.tmdb_id = None
    series.metadata_source = "tvmaze"
    series.metadata_checked_at = datetime.utcnow()
    if show.get("first_air_date"):
        series.first_air_date = show["first_air_date"]
    if show.get("overview"):
        series.overview = show["overview"]
    if show.get("poster_url"):
        series.poster_url = show["poster_url"]
        series.poster_path = None
    if show.get("vote_average") is not None:
        series.vote_average = show["vote_average"]


def has_provider_metadata(series: Series) -> bool:
    return bool(series.poster_path or series.poster_url or series.overview)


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
    if _is_tracked_split_output(db, file_path):
        return None
    parsed = parse_filename(os.path.basename(file_path))
    if not parsed:
        return None

    parsed_title, season_number, episode_numbers = parsed
    title, year = _title_and_year(os.path.basename(file_path), parsed_title)
    cache_key = (normalize_title(title), year)
    if cache_key not in lookup_cache:
        # The scan seeds the seasons each show has on disk under this key so
        # TMDB is never asked for seasons the library does not have. Reading it
        # from the cache keeps _process_file's signature stable for callers
        # (and tests) that pass only the four positional arguments.
        seasons_by_title = lookup_cache.get(_SEASONS_CACHE_KEY) or {}
        lookup_cache[cache_key] = _lookup_series(
            title, year, seasons_by_title.get(cache_key)
        )
    tmdb_id, details, fallback = lookup_cache[cache_key]

    series = _find_series_by_source_key(db, stable_key)
    if series is None:
        series = _find_series(db, title, tmdb_id)
    if series is None:
        series = Series(title=title, tmdb_id=tmdb_id)
        db.add(series)
        db.flush()
    elif tmdb_id is not None and series.tmdb_id is None:
        series.tmdb_id = tmdb_id

    if (
        fallback is not None
        and series.tmdb_id is None
        and series.tvmaze_id is None
        and not has_provider_metadata(series)
    ):
        apply_tvmaze_details(series, fallback)
    elif tmdb.has_key() and not has_provider_metadata(series):
        # Remember every attempt that left the row without metadata, whether
        # the search failed or the provider had nothing to give. Later files of
        # the show then skip as unchanged instead of re-reading every episode.
        series.metadata_checked_at = datetime.utcnow()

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
    # Invalidate a cached probe before overwriting size/mtime. Otherwise a
    # changed file would match the freshly stored stat and reuse stale data.
    if not _file_matches_stat(episode_file, stat):
        episode_file.duration_seconds = None
        episode_file.last_probed_at = None
        episode_file.potential_double = False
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


def _is_tracked_split_output(db: Session, file_path: str) -> bool:
    """True when this path is a part written by a split job.

    Split parts are already tracked as MediaFile rows, so indexing them as
    source EpisodeFiles made one episode show two source files and inflated
    the season's file count on every rescan.
    """
    return (
        db.query(MediaFile.id).filter(MediaFile.final_path == file_path).first()
        is not None
    )


def _is_unchanged_mapped(
    db: Session, file_path: str, stable_key: str, *, retry_metadata: bool = False
) -> bool:
    """True when a file is already mapped and untouched since its last read.

    Without this every scan re-reads the whole library, so a scan interrupted
    mid-way started over from the first file. The stored size/mtime act as a
    cheap fingerprint: unchanged files are skipped, changed or new ones are
    read. Shows still missing TMDB metadata are re-read so lookups can be
    retried once the cause (a missing key, a failed search) is fixed.
    """
    mapping = db.get(EpisodeFileSource, stable_key)
    if mapping is None:
        return False
    episode_file = db.get(EpisodeFile, mapping.episode_file_id)
    if (
        episode_file is None
        or episode_file.episode_id is None
        or episode_file.file_path != file_path
        or mapping.file_path != file_path
    ):
        return False
    try:
        stat = os.stat(file_path)
    except OSError:
        return False
    if not _file_matches_stat(episode_file, stat):
        return False
    episode = episode_file.episode
    series = episode.season.series if episode and episode.season else None
    if series is None:
        return False
    return _series_metadata_complete(
        db, series, allow_recent_attempt=not retry_metadata
    )


def _metadata_attempt_recent(series: Series) -> bool:
    """True when a failed lookup was already retried within the retry window."""
    checked = series.metadata_checked_at
    return checked is not None and datetime.utcnow() - checked < METADATA_RETRY_AFTER


def _series_metadata_complete(
    db: Session, series: Series, *, allow_recent_attempt: bool = True
) -> bool:
    """True when this show's metadata is fetched, or was just attempted.

    A mapped show with a TMDB id but no cached details means the earlier
    lookup failed (a transient network error). Skipping it would leave the
    show without a poster forever, so it has to be read again.

    A show that no provider could resolve is retried after
    `METADATA_RETRY_AFTER`, or on a `full=true` scan; re-reading every one of
    its episodes on each scan never changed the outcome.
    """
    if not tmdb.has_key():
        return True
    # Having a provider id (or even its cached raw JSON) is not proof that
    # this row received fields: two Series rows can share one TMDB id, and
    # details used to be applied to just the first. Only real fields count.
    if has_provider_metadata(series):
        return True
    return allow_recent_attempt and _metadata_attempt_recent(series)


def _folder_key(stable_key: str) -> str:
    """Fingerprint identity for the folder that holds one file."""
    root_id, relative = stable_key.split(":", 1)
    return f"{root_id}:{os.path.dirname(relative)}"


def _fingerprint(entries: list[tuple[str, os.stat_result]]) -> str:
    """Hash of every file name, size and mtime in one folder."""
    digest = hashlib.sha256()
    for name, stat in sorted(entries):
        digest.update(f"{name}\0{stat.st_size}\0{stat.st_mtime_ns}\n".encode("utf-8"))
    return digest.hexdigest()


def _folder_fingerprint(group: list[tuple]) -> Optional[str]:
    entries = []
    for _, file_path, _, _ in group:
        try:
            entries.append((os.path.basename(file_path), os.stat(file_path)))
        except OSError:
            return None
    return _fingerprint(entries)


def _folder_groups(files: list[tuple]):
    """Yield (folder key, files) in walk order; files arrive sorted by key."""
    start = 0
    for index in range(1, len(files) + 1):
        if index == len(files) or _folder_key(files[index][3]) != _folder_key(
            files[start][3]
        ):
            yield _folder_key(files[start][3]), files[start:index]
            start = index


def _folder_still_indexed(db: Session, group: list[tuple]) -> bool:
    """True when a fingerprinted folder's files are all already indexed.

    Fingerprint equality proves the files are untouched; this proves the
    earlier scan wrote every row before it was interrupted.
    """
    keys = [item[3] for item in group]
    mappings = dict(
        db.query(EpisodeFileSource.source_key, EpisodeFileSource.episode_file_id)
        .filter(EpisodeFileSource.source_key.in_(keys))
        .all()
    )
    for _, file_path, _, stable_key in group:
        if stable_key in mappings:
            continue
        # Split parts and unparseable names never get a mapping of their own.
        if _is_tracked_split_output(db, file_path):
            continue
        if parse_filename(os.path.basename(file_path)) is None:
            continue
        return False

    file_ids = set(mappings.values())
    if not file_ids:
        return True
    rows = db.query(EpisodeFile).filter(EpisodeFile.id.in_(file_ids)).all()
    if len(rows) != len(file_ids):
        return False
    for episode_file in rows:
        episode = episode_file.episode
        if episode is None or episode.season is None:
            return False
        if not _series_metadata_complete(db, episode.season.series):
            return False
    return True


def _store_fingerprint(
    db: Session,
    folder_key: str,
    fingerprint: str,
    file_count: int,
    *,
    mapped_count: int = 0,
    dir_mtime: Optional[float] = None,
) -> None:
    record = db.get(ScanFingerprint, folder_key)
    if record is None:
        db.add(
            ScanFingerprint(
                folder_key=folder_key,
                fingerprint=fingerprint,
                file_count=file_count,
                mapped_count=mapped_count,
                dir_mtime=dir_mtime,
            )
        )
    else:
        record.fingerprint = fingerprint
        record.file_count = file_count
        record.mapped_count = mapped_count
        record.dir_mtime = dir_mtime


def _probe_runtime_files(
    db: Session, scan_files: list[tuple], task: ScanTask, *, progress: bool = False
) -> None:
    """Probe every scanned file and persist duration plus the double flag.

    Runs after pending TMDB details are applied, so runtime assigned during
    this scan is visible. A cached probe is reused when the file is unchanged;
    the flag is still recomputed so threshold edits take effect on next scan.

    Every mapped file is probed, not only files whose episode already has a
    TMDB runtime: the measured length is what the show page displays. Flags are
    applied after the whole season is measured, because one consistent sample
    of file lengths is what tells us every file in a children's season has the
    same shape.

    `current_file` and `heartbeat_at` track probe progress. During a normal
    metadata scan `processed_files` stays the metadata-file count, so stop
    semantics keep their old meaning; a probe-only task passes
    `progress=True` so its bar reflects the probes instead.
    """
    file_paths = [item[1] for item in scan_files]
    if not file_paths:
        return
    stable_keys = {item[1]: item[3] for item in scan_files}
    global_values = runtime_threshold.get_global_threshold(db)
    files = (
        db.query(EpisodeFile)
        .join(Episode, EpisodeFile.episode_id == Episode.id)
        .filter(EpisodeFile.file_path.in_(file_paths))
        .all()
    )
    probed: list[tuple[EpisodeFile, Episode]] = []

    if progress:
        task.total_files = len(files)
        task.processed_files = 0
        db.commit()

    for index, episode_file in enumerate(files, 1):
        db.refresh(task)
        if task.status == "cancelled":
            break
        task.current_file = stable_keys.get(
            episode_file.file_path, episode_file.file_path
        )
        if progress:
            task.processed_files = index
        task.heartbeat_at = datetime.utcnow()
        # Commit before ffprobe so /stop can set cancelled and be seen below.
        db.commit()

        episode = episode_file.episode
        if episode is None or episode.season is None:
            continue

        try:
            stat = os.stat(episode_file.file_path)
        except OSError:
            episode_file.potential_double = False
            continue

        cached_probe = (
            _file_matches_stat(episode_file, stat)
            and episode_file.duration_seconds is not None
            and episode_file.duration_seconds > 0
            and episode_file.last_probed_at is not None
        )
        if cached_probe:
            duration = float(episode_file.duration_seconds)
        else:
            try:
                info = probe_file_info(episode_file.file_path)
                duration = float(info["format"]["duration"])
            except Exception:
                # A failed probe is not a metadata-scan failure, but it must
                # not leave a double flag from an earlier probe behind.
                episode_file.potential_double = False
                continue
            if duration <= 0:
                episode_file.potential_double = False
                continue
            episode_file.duration_seconds = duration
            episode_file.last_probed_at = datetime.utcnow()

        probed.append((episode_file, episode))

    db.commit()
    _apply_runtime_flags(db, probed, global_values)


def _apply_runtime_flags(
    db: Session,
    probed: list[tuple[EpisodeFile, Episode]],
    global_values,
) -> None:
    """Decide the double flag from the filename and the measured lengths.

    A filename that names two episodes (``S01E01-E02``) is proof on its own,
    so it is flagged without waiting for a runtime.

    Otherwise the baseline prefers the season's own file lengths over TMDB:
    children's shows ship one episode length, so a good sample settles every
    file even when TMDB has runtimes for only a few episodes (or wrong ones).
    A TMDB runtime is kept unless it disagrees with that baseline by 2x.
    """
    seasons: dict[int, Season] = {}
    for _episode_file, episode in probed:
        seasons[episode.season_id] = episode.season

    resolved = {}
    for season_id, season in seasons.items():
        baseline, _source = runtime_threshold.runtime_baseline_for_season(season)
        threshold = runtime_threshold.resolve_threshold_for_scope(
            db, season=season, global_values=global_values
        )
        resolved[season_id] = (baseline, threshold)

    for episode_file, episode in probed:
        if covered_episode_count(os.path.basename(episode_file.file_path)) > 1:
            episode_file.potential_double = True
            continue

        baseline, threshold = resolved[episode.season_id]
        expected = positive_number(episode.runtime_minutes)
        if baseline is not None and (
            expected is None or expected >= baseline * 2 or expected <= baseline / 2
        ):
            expected = baseline

        result = evaluate_runtime(
            episode_file.duration_seconds,
            expected,
            threshold.multiplier,
            threshold.min_delta_minutes,
        )
        episode_file.potential_double = result.potential_double

    db.commit()


def _run_library_scan_impl(db: Session, task: ScanTask, worker_token: str) -> None:
    task_id = task.id
    library_id = task.library_id or task.scope_id
    lookup_cache: dict = {}
    pending_details: dict[int, dict] = {}
    applied_details: set[int] = set()
    failures = 0
    skipped = 0
    unchanged = 0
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
        # Same show under two titles (one TMDB id, two rows) would otherwise
        # keep one of them posterless and its seasons split across cards.
        merge_duplicate_series(db)

        target_scope = task.target_scope or "library"
        only_dirs = (
            _target_dirs(db, target_scope, task.target_id)
            if target_scope != "library"
            else None
        )
        # Probe scans need every path. Scoped scans list their target folders
        # fully so the counters describe only that show/season/episode; the
        # folder fast path is for whole-library scans.
        # A probe pass needs every file, so it cannot use the fast path either.
        full_walk = bool(
            task.probe_only
            or task.full_scan
            or target_scope != "library"
            or get_setting(db, "probe_on_scan", False)
        )
        walk = _walk_library(db, library, task, full=full_walk, only_dirs=only_dirs)
        files = walk.files
        unchanged = walk.unchanged_files
        if target_scope != "library":
            target = _target_object(db, target_scope, task.target_id)
            allowed = set(
                source_keys_for_target(
                    db,
                    library_id,
                    target_scope,
                    task.target_id,
                    target=target,
                    candidates=files,
                )
            )
            files = [item for item in files if item[3] in allowed]
            # The walk covered whole folders, not just the target, so recount
            # from the filtered list and let the loop count unchanged files.
            unchanged = 0
            walk = walk._replace(total_files=len(files))
        task.total_files = walk.total_files
        task.unchanged_files = unchanged
        task.skipped_files = 0
        db.commit()

        if task.probe_only:
            _probe_runtime_files(db, files, task, progress=True)
        else:
            lookup_cache[_SEASONS_CACHE_KEY] = _seasons_present(files)
            # Folders the walk skipped are already accounted for in `total`,
            # so counting starts there; otherwise a fast rescan finished at a
            # few percent (processed stayed far below total_files).
            processed = unchanged
            task.processed_files = processed
            db.commit()
            for folder_key, group in _folder_groups(files):
                db.refresh(task)
                if task.status == "cancelled":
                    break

                folder_start = processed
                task.current_file = group[0][3]
                task.processed_files = folder_start + 1
                task.heartbeat_at = datetime.utcnow()
                task.skipped_files = skipped
                task.unchanged_files = unchanged
                db.commit()

                fingerprint = _folder_fingerprint(group)
                stored = db.get(ScanFingerprint, folder_key)
                if (
                    fingerprint is not None
                    # A full scan is the explicit recovery pass: let every
                    # file reach the per-file check, which still skips shows
                    # whose metadata is complete.
                    and not task.full_scan
                    and stored is not None
                    and stored.fingerprint == fingerprint
                    and stored.file_count == len(group)
                    and _folder_still_indexed(db, group)
                ):
                    # Nothing in this season changed: skip it in one step
                    # instead of touching a row per file.
                    unchanged += len(group)
                    processed = folder_start + len(group)
                    task.processed_files = processed
                    continue

                if stored is not None and fingerprint not in (None, stored.fingerprint):
                    logger.info(
                        "library scan %s: season changed · %s (%d files)",
                        task.id,
                        folder_key.split(":", 1)[1] or ".",
                        len(group),
                    )

                cancelled = False
                folder_failed = False
                completed = 0
                for _, file_path, _, stable_key in group:
                    # A cheap status probe per file keeps Stop responsive without
                    # the per-file commit this loop used to pay for.
                    status = (
                        db.query(ScanTask.status)
                        .filter(ScanTask.id == task_id)
                        .scalar()
                    )
                    if status == "cancelled":
                        cancelled = True
                        break

                    # Already mapped and unchanged: nothing to read. This is
                    # what lets a restarted scan skip the part it finished.
                    # A full scan does the same unless a show's lookup failed
                    # and is due to be retried.
                    if _is_unchanged_mapped(
                        db, file_path, stable_key, retry_metadata=bool(task.full_scan)
                    ):
                        unchanged += 1
                        continue

                    # A split part is already represented by its MediaFile
                    # row; reading it as a source file would duplicate it.
                    if _is_tracked_split_output(db, file_path):
                        continue

                    # A file without a title/SxxEyy marker cannot be mapped
                    # to an episode. Count it instead of dropping it silently.
                    if parse_filename(os.path.basename(file_path)) is None:
                        skipped += 1
                        continue

                    try:
                        details = _process_file(db, file_path, stable_key, lookup_cache)
                        if details:
                            tmdb_id, tmdb_details = details
                            pending_details[tmdb_id] = tmdb_details
                            # Apply on the first file of a show so posters and
                            # overviews appear while the walk is still running
                            # instead of only after every file has been read.
                            if tmdb_id not in applied_details:
                                applied_details.add(tmdb_id)
                                store_tv_details(db, tmdb_id, tmdb_details)
                        db.commit()
                    except Exception as exc:
                        folder_failed = True
                        failures += 1
                        db.rollback()
                        task = db.get(ScanTask, task_id)
                        if task is None:
                            cancelled = True
                            break
                        task.error_message = f"{stable_key}: {exc}"
                        db.commit()
                    completed += 1

                if cancelled:
                    task.processed_files = folder_start + completed
                    db.commit()
                    break

                # Remember this season only after it was fully indexed, so a
                # failed file is retried instead of skipped forever.
                if not folder_failed and fingerprint is not None:
                    try:
                        dir_mtime = (
                            None
                            if folder_key in walk.parent_keys
                            else os.stat(os.path.dirname(group[0][1])).st_mtime
                        )
                    except OSError:
                        dir_mtime = None
                    _store_fingerprint(
                        db,
                        folder_key,
                        fingerprint,
                        len(group),
                        mapped_count=_mapped_count(db, group),
                        dir_mtime=dir_mtime,
                    )
                processed = folder_start + len(group)
                task.processed_files = processed
                task.unchanged_files = unchanged
                db.commit()

            for tmdb_id, details in pending_details.items():
                store_tv_details(db, tmdb_id, details)
            db.commit()

            # Probing is opt-in: it ffprobes every mapped file, which costs
            # ~1s per file on network storage.
            db.refresh(task)
            if task.status != "cancelled" and get_setting(db, "probe_on_scan", False):
                _probe_runtime_files(db, files, task)

    except Exception as exc:
        db.rollback()
        _mark_scan_failed(task_id, str(exc))
        return

    _finalize_scan(task_id, failures, skipped, unchanged)


def _mark_scan_failed(task_id: int, message: str) -> None:
    """Record a failed scan even when the scan's own session is unusable.

    A 'database is locked' error escaping this path used to kill the worker
    thread, leaving the task 'running' forever and blocking every new scan.
    """
    from database import SessionLocal

    for attempt in range(3):
        db = SessionLocal()
        try:
            task = db.get(ScanTask, task_id)
            if task is not None:
                task.status = "failed"
                task.error_message = message[:2000]
                task.current_file = None
                task.worker_id = None
                db.commit()
            return
        except Exception:
            db.rollback()
            time.sleep(0.2 * (attempt + 1))
        finally:
            db.close()


def _finalize_scan(task_id: int, failures: int, skipped: int, unchanged: int) -> None:
    """Write the final counters on a fresh session so a lock cannot drop them."""
    from database import SessionLocal

    for attempt in range(3):
        db = SessionLocal()
        try:
            task = db.get(ScanTask, task_id)
            if task is None:
                return
            if task.status != "cancelled":
                task.status = "partial" if failures else "completed"
            task.skipped_files = skipped
            task.unchanged_files = unchanged
            task.current_file = None
            task.worker_id = None
            db.commit()
            return
        except Exception:
            db.rollback()
            time.sleep(0.2 * (attempt + 1))
        finally:
            db.close()


def run_library_scan(db: Session, task: ScanTask) -> None:
    """Run one scan with a live worker token so stale reclaim cannot kill it."""
    token = _new_worker_token()
    _live_workers.add(token)
    try:
        _run_library_scan_impl(db, task, token)
    except Exception as exc:
        # The implementation already records its own failures; this is the last
        # net so a crash can never leave the one active scan slot occupied.
        _mark_scan_failed(task.id, str(exc))
    finally:
        _live_workers.discard(token)
