from sqlalchemy import (
    Column, Integer, String, Float, Text,
    Boolean, DateTime, ForeignKey, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base


class Setting(Base):
    __tablename__ = "settings"
    key = Column(String, primary_key=True)
    value = Column(Text, default="{}")  # JSON-encoded


class WatchedFolder(Base):
    __tablename__ = "watched_folders"
    id = Column(Integer, primary_key=True)
    path = Column(String, unique=True, nullable=False)
    recursive = Column(Boolean, default=True)
    enabled = Column(Boolean, default=True)


class Library(Base):
    __tablename__ = "libraries"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    roots = relationship(
        "LibraryRoot", back_populates="library", cascade="all, delete-orphan"
    )


class LibraryRoot(Base):
    __tablename__ = "library_roots"
    id = Column(Integer, primary_key=True)
    library_id = Column(
        Integer, ForeignKey("libraries.id", ondelete="CASCADE"), nullable=False
    )
    path = Column(String, nullable=False)

    library = relationship("Library", back_populates="roots")
    __table_args__ = (UniqueConstraint("library_id", "path", name="uq_library_root"),)


class EpisodeFileSource(Base):
    """One root-relative identity per library root association.

    The same physical file may be reachable from two overlapping roots. Each
    root gets its own key here, while both rows point at one EpisodeFile so
    the split scanner keeps its file_path-based lookup.
    """

    __tablename__ = "episode_file_sources"
    source_key = Column(String, primary_key=True)  # "<library_root_id>:<relative path>"
    episode_file_id = Column(
        Integer, ForeignKey("episode_files.id", ondelete="CASCADE"), nullable=False
    )
    library_root_id = Column(
        Integer, ForeignKey("library_roots.id", ondelete="CASCADE"), nullable=True
    )
    file_path = Column(String, nullable=True)

    episode_file = relationship("EpisodeFile", back_populates="sources")


class TmdbRaw(Base):
    __tablename__ = "tmdb_raw"
    key = Column(String, primary_key=True)  # e.g. "tv:12345"
    media_type = Column(String, nullable=False, default="tv")
    tmdb_id = Column(Integer, nullable=True)
    json_text = Column(Text, nullable=False, default="{}")
    requested_with = Column(String, nullable=True)
    fetched_at = Column(DateTime, server_default=func.now())
    parsed_at = Column(DateTime, nullable=True)


class Series(Base):
    __tablename__ = "series"
    id = Column(Integer, primary_key=True)
    tmdb_id = Column(Integer, nullable=True)
    # Keyless fallback provider (see services/tvmaze.py). metadata_source says
    # which provider supplied the fields below; poster_url holds an absolute
    # image URL because only TMDB can be addressed through an image base.
    tvmaze_id = Column(Integer, nullable=True)
    metadata_source = Column(String, nullable=True)
    poster_url = Column(String, nullable=True)
    title = Column(String)
    overview = Column(Text, nullable=True)
    poster_path = Column(String, nullable=True)
    backdrop_path = Column(String, nullable=True)
    first_air_date = Column(String, nullable=True)
    vote_average = Column(Float, nullable=True)
    # Last lookup attempt, successful or not. A failed search is retried after
    # a day instead of on every scan re-reading all of the show's episodes.
    metadata_checked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    # Show-level curation state. Hide is two-phase: pending_hide is applied to
    # hidden only when the explicit Sync action runs.
    approved = Column(Boolean, default=False, nullable=False)
    hidden = Column(Boolean, default=False, nullable=False)
    pending_hide = Column(Boolean, default=False, nullable=False)
    candidate_state = Column(String, default="off", nullable=False)
    synced_at = Column(DateTime, nullable=True)

    # Nullable runtime-threshold overrides. Null means inherit from settings.
    runtime_multiplier = Column(Float, nullable=True)
    runtime_min_delta_minutes = Column(Float, nullable=True)

    seasons = relationship(
        "Season",
        back_populates="series",
        cascade="all, delete-orphan",
        order_by="Season.season_number",
    )
    profile = relationship(
        "ShowProfile",
        back_populates="series",
        uselist=False,
        cascade="all, delete-orphan",
    )


class Season(Base):
    __tablename__ = "seasons"
    id = Column(Integer, primary_key=True)
    series_id = Column(Integer, ForeignKey("series.id"), nullable=False)
    season_number = Column(Integer)
    tmdb_id = Column(Integer, nullable=True)

    # Null inherits the show override, then the global setting.
    runtime_multiplier = Column(Float, nullable=True)
    runtime_min_delta_minutes = Column(Float, nullable=True)

    series = relationship("Series", back_populates="seasons")
    episodes = relationship(
        "Episode",
        back_populates="season",
        cascade="all, delete-orphan",
        order_by="Episode.episode_number",
    )


class Episode(Base):
    __tablename__ = "episodes"
    id = Column(Integer, primary_key=True)
    season_id = Column(Integer, ForeignKey("seasons.id"), nullable=False)
    episode_number = Column(Integer)
    tmdb_id = Column(Integer, nullable=True)
    title = Column(String, nullable=True)
    overview = Column(Text, nullable=True)
    runtime_minutes = Column(Integer, nullable=True)
    air_date = Column(String, nullable=True)

    # Per-episode review state from the frame/thumbnail review flow.
    approved_as_is = Column(Boolean, default=False, nullable=False)
    override_point = Column(Float, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    season = relationship("Season", back_populates="episodes")
    files = relationship("EpisodeFile", back_populates="episode", cascade="all, delete-orphan")


class EpisodeFile(Base):
    __tablename__ = "episode_files"
    id = Column(Integer, primary_key=True)
    episode_id = Column(Integer, ForeignKey("episodes.id"), nullable=True)
    file_path = Column(String, unique=True, nullable=False)
    # Legacy/first source key. Authoritative root associations live in
    # episode_file_sources; this field is kept for older readers.
    source_key = Column(String, nullable=True)
    file_size = Column(Integer, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    mtime = Column(Float, nullable=True)
    last_probed_at = Column(DateTime, nullable=True)
    is_split = Column(Boolean, default=False)
    potential_double = Column(Boolean, default=False)

    episode = relationship("Episode", back_populates="files")
    sources = relationship(
        "EpisodeFileSource", back_populates="episode_file", cascade="all, delete-orphan"
    )
    split_jobs = relationship("SplitJob", back_populates="episode_file", cascade="all, delete-orphan")

    @property
    def source_keys(self) -> list[str]:
        return [source.source_key for source in self.sources]


class SplitJob(Base):
    __tablename__ = "split_jobs"
    id = Column(Integer, primary_key=True)
    source_path = Column(String)
    original_filename = Column(String)
    episode_file_id = Column(Integer, ForeignKey("episode_files.id"), nullable=True)
    status = Column(String, default="pending")
    # pending | analyzing | awaiting_review | processing | completed | failed | cancelled
    expected_episodes = Column(Integer, default=2)
    detection_method = Column(String, default="blackframe")
    split_points_json = Column(Text, default="[]")
    approved_points_json = Column(Text, default="[]")
    selected_point = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    parent_job_id = Column(Integer, nullable=True)
    # "split" runs ffmpeg; "merge" rebuilds the pre-split original from a
    # completed split's parts (used before re-splitting).
    kind = Column(String, default="split", nullable=False)
    # Archive destination for the original and the last post-split result
    # (archive + Plex scan), shown in the UI.
    archived_path = Column(String, nullable=True)
    publish_status = Column(Text, nullable=True)
    assigned_worker_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())

    episode_file = relationship("EpisodeFile", back_populates="split_jobs")
    media_files = relationship("MediaFile", back_populates="split_job", cascade="all, delete-orphan")


class MediaFile(Base):
    __tablename__ = "media_files"
    id = Column(Integer, primary_key=True)
    split_job_id = Column(Integer, ForeignKey("split_jobs.id"), nullable=True)
    episode_file_id = Column(Integer, ForeignKey("episode_files.id"), nullable=True)
    final_path = Column(String)
    series_title = Column(String, nullable=True)
    season = Column(String, nullable=True)
    episode_numbers = Column(String, nullable=True)
    file_size = Column(Integer, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    split_job = relationship("SplitJob", back_populates="media_files")


class ArchivedFile(Base):
    """One pre-split original moved aside, kept until the retention window ends."""

    __tablename__ = "archived_files"
    id = Column(Integer, primary_key=True)
    original_path = Column(String, nullable=False, index=True)
    archive_path = Column(String, nullable=False)
    split_job_id = Column(Integer, nullable=True)
    file_size = Column(Integer, nullable=True)
    archived_at = Column(DateTime, server_default=func.now())


class ShowProfile(Base):
    __tablename__ = "show_profiles"
    id = Column(Integer, primary_key=True)
    series_id = Column(Integer, ForeignKey("series.id"), nullable=False)
    auto_split_enabled = Column(Integer, default=0)  # -1=never, 0=use global, 1=always
    preference = Column(String, default="review_first")  # split_always | split_never | review_first
    median_fraction = Column(Float, nullable=True)
    fraction_count = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())

    series = relationship("Series", back_populates="profile")
    history = relationship("SplitPointHistory", back_populates="show_profile", cascade="all, delete-orphan")


class SplitPointHistory(Base):
    __tablename__ = "split_point_history"
    id = Column(Integer, primary_key=True)
    show_profile_id = Column(Integer, ForeignKey("show_profiles.id"), nullable=False)
    split_job_id = Column(Integer, ForeignKey("split_jobs.id"), nullable=True)
    selected_time = Column(Float)
    total_duration = Column(Float)
    fraction = Column(Float)
    method = Column(String)
    was_correct = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    show_profile = relationship("ShowProfile", back_populates="history")


class WorkerNode(Base):
    __tablename__ = "worker_nodes"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    hostname = Column(String)
    port = Column(Integer, default=8001)
    status = Column(String, default="offline")
    last_heartbeat = Column(DateTime, nullable=True)
    max_concurrent_jobs = Column(Integer, default=1)


class ScanFingerprint(Base):
    """Identity of one library folder's video files.

    The name, size and mtime of every file in a folder are hashed together.
    A later scan compares that one hash: equal means no file was added,
    removed or changed, so the whole season can be skipped without touching a
    row per file. Any change to the folder changes the hash and the folder is
    crawled normally.
    """

    __tablename__ = "scan_fingerprints"
    folder_key = Column(String, primary_key=True)  # "<root_id>:<relative folder>"
    fingerprint = Column(String, nullable=False)
    file_count = Column(Integer, default=0)
    # How many files in the folder had a mapping when it was stored. A later
    # count mismatch means rows were cleaned up, so the folder is crawled again.
    mapped_count = Column(Integer, default=0)
    # Directory mtime at store time: equal mtime means no entry was added,
    # removed or renamed, so the folder can be skipped without listing it.
    dir_mtime = Column(Float, nullable=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class ScanTask(Base):
    __tablename__ = "scan_tasks"
    id = Column(Integer, primary_key=True)
    scope = Column(String)  # episode | season | show | folder
    scope_id = Column(Integer, nullable=True)
    # Metadata scans keep scope='library' for the shared one-active guard.
    # These columns record the optional show/season/episode target.
    library_id = Column(Integer, nullable=True)
    target_scope = Column(String, nullable=True)  # library | show | season | episode
    target_id = Column(Integer, nullable=True)
    status = Column(String, default="pending")  # pending | running | completed | failed | cancelled
    total_files = Column(Integer, default=0)
    processed_files = Column(Integer, default=0)
    # Files discovered but skipped because the filename has no title/SxxEyy
    # marker. Surfaced so a silent skip is visible in the UI.
    skipped_files = Column(Integer, default=0)
    # Files proven unchanged by a folder fingerprint (or a per-file stat).
    # Surfaced so a rescan visibly skips instead of silently walking.
    unchanged_files = Column(Integer, default=0)
    # Probe-only tasks skip the metadata pass and read file runtimes instead.
    probe_only = Column(Boolean, default=False, nullable=False)
    # Explicit full crawl: ignore folder fingerprints (in-place edit recovery).
    full_scan = Column(Boolean, default=False, nullable=False)
    current_file = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    worker_id = Column(String, nullable=True)  # process-local live worker token
    heartbeat_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, onupdate=func.now())
