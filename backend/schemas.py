from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from typing import Annotated, Literal, Optional

from services.runtime_heuristic import DEFAULT_MIN_DELTA_MINUTES, DEFAULT_MULTIPLIER


# --- Watched Folders ---

class WatchedFolderCreate(BaseModel):
    path: str
    recursive: bool = True
    enabled: bool = True


class WatchedFolderOut(WatchedFolderCreate):
    id: int
    model_config = {"from_attributes": True}


# --- Split Jobs ---

class SplitJobOut(BaseModel):
    id: int
    source_path: Optional[str] = None
    original_filename: Optional[str] = None
    status: str
    expected_episodes: int
    detection_method: Optional[str] = None
    split_points_json: str = "[]"
    selected_point: Optional[float] = None
    parent_job_id: Optional[int] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class ApproveRequest(BaseModel):
    selected_time: Optional[float] = None


class ManualSplitRequest(BaseModel):
    selected_time: float


class ResplitRequest(BaseModel):
    # Non-positive points are rejected by the endpoint so callers get the same
    # 400 as other invalid boundaries instead of a schema-validation 422.
    selected_point: float = Field(allow_inf_nan=False)


class ResplitOut(BaseModel):
    status: str
    job_id: int
    parent_job_id: int
    selected_point: float


# --- Show Profiles ---

class SplitPointHistoryOut(BaseModel):
    id: int
    split_job_id: Optional[int] = None
    selected_time: Optional[float] = None
    total_duration: Optional[float] = None
    fraction: Optional[float] = None
    method: Optional[str] = None
    was_correct: bool
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class ShowProfileOut(BaseModel):
    id: int
    series_id: int
    auto_split_enabled: int
    preference: str
    median_fraction: Optional[float] = None
    fraction_count: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    history: list[SplitPointHistoryOut] = Field(default_factory=list)
    model_config = {"from_attributes": True}


class ShowProfileUpdate(BaseModel):
    auto_split_enabled: int = Field(ge=-1, le=1)
    preference: Literal["split_always", "split_never", "review_first"]


# --- Series ---

class SeriesOut(BaseModel):
    id: int
    tmdb_id: Optional[int] = None
    title: str
    overview: Optional[str] = None
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    first_air_date: Optional[str] = None
    vote_average: Optional[float] = None
    model_config = {"from_attributes": True}


# --- Episodes ---

class EpisodeReviewFields(BaseModel):
    approved_as_is: bool = False
    override_point: Optional[float] = None
    reviewed_at: Optional[datetime] = None


class EpisodeOut(EpisodeReviewFields):
    id: int
    episode_number: Optional[int] = None
    title: Optional[str] = None
    overview: Optional[str] = None
    runtime_minutes: Optional[int] = None
    air_date: Optional[str] = None
    has_files: bool = False
    is_split: bool = False
    potential_double: bool = False
    model_config = {"from_attributes": True}


class EpisodeOverrideRequest(BaseModel):
    selected_time: float = Field(gt=0, allow_inf_nan=False)


class EpisodeReviewOut(EpisodeReviewFields):
    id: int
    potential_double: bool = False
    model_config = {"from_attributes": True}


# --- Scan Tasks ---

class ScanTaskOut(BaseModel):
    id: int
    scope: str
    status: str
    total_files: int
    processed_files: int
    current_file: Optional[str] = None
    model_config = {"from_attributes": True}


# --- Settings ---

class SettingUpdate(BaseModel):
    value: dict


# --- Libraries (core metadata slice) ---

class LibraryCreate(BaseModel):
    name: str = Field(min_length=1)


class LibraryOut(BaseModel):
    id: int
    name: str
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class LibraryRootCreate(BaseModel):
    path: str = Field(min_length=1)


class LibraryRootOut(BaseModel):
    id: int
    library_id: int
    path: str
    model_config = {"from_attributes": True}


class LibraryScanOut(BaseModel):
    id: int
    scope: str
    scope_id: Optional[int] = None
    status: str
    total_files: int = 0
    processed_files: int = 0
    current_file: Optional[str] = None
    error_message: Optional[str] = None
    model_config = {"from_attributes": True}


class ScopedScanRequest(BaseModel):
    library_id: int


class SyncResult(BaseModel):
    synced: int
    hidden: int


# --- Shows (core metadata slice; separate from split-flow Series/EpisodeOut) ---

CandidateState = Literal["off", "pending", "ready"]
CANDIDATE_STATES = ("off", "pending", "ready")


def _normalize_candidate_state(value):
    return value if value in CANDIDATE_STATES else "off"


class _CandidateStateMixin(BaseModel):
    candidate_state: CandidateState = "off"

    @field_validator("candidate_state", mode="before")
    @classmethod
    def _valid_candidate_state(cls, value):
        return _normalize_candidate_state(value)


ThresholdSource = Literal["global", "show", "season"]


class RuntimeThresholdMixin(BaseModel):
    runtime_multiplier: float = DEFAULT_MULTIPLIER
    runtime_min_delta_minutes: float = DEFAULT_MIN_DELTA_MINUTES
    runtime_multiplier_source: ThresholdSource = "global"
    runtime_min_delta_minutes_source: ThresholdSource = "global"


class ShowOut(_CandidateStateMixin, RuntimeThresholdMixin):
    id: int
    tmdb_id: Optional[int] = None
    title: Optional[str] = None
    overview: Optional[str] = None
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    first_air_date: Optional[str] = None
    vote_average: Optional[float] = None
    approved: bool = False
    hidden: bool = False
    pending_hide: bool = False
    synced_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class LibraryEpisodeFileOut(BaseModel):
    id: int
    file_path: str
    source_key: Optional[str] = None
    source_keys: list[str] = []
    file_size: Optional[int] = None
    duration_seconds: Optional[float] = None
    last_probed_at: Optional[datetime] = None
    potential_double: bool = False
    model_config = {"from_attributes": True}


class LibraryEpisodeOut(EpisodeReviewFields):
    id: int
    season_id: int
    episode_number: Optional[int] = None
    tmdb_id: Optional[int] = None
    title: Optional[str] = None
    overview: Optional[str] = None
    runtime_minutes: Optional[int] = None
    air_date: Optional[str] = None
    files: list[LibraryEpisodeFileOut] = []
    potential_double: bool = False
    model_config = {"from_attributes": True}


class LibrarySeasonOut(RuntimeThresholdMixin):
    id: int
    series_id: int
    season_number: Optional[int] = None
    tmdb_id: Optional[int] = None
    episodes: list[LibraryEpisodeOut] = []
    model_config = {"from_attributes": True}


class ShowDetailOut(ShowOut):
    seasons: list[LibrarySeasonOut] = []


class ShowStateUpdate(BaseModel):
    candidate_state: CandidateState


class ShowActionResponse(_CandidateStateMixin):
    id: int
    approved: bool
    hidden: bool
    pending_hide: bool
    model_config = {"from_attributes": True}


# --- Runtime threshold overrides ---

PositiveFloat = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class RuntimeThresholdUpdate(BaseModel):
    """Only supplied fields change; explicit null clears an override."""

    runtime_multiplier: Optional[PositiveFloat] = None
    runtime_min_delta_minutes: Optional[PositiveFloat] = None
    model_config = {"extra": "forbid"}


class ShowRuntimeThresholdOut(RuntimeThresholdMixin):
    show_id: int
    runtime_multiplier_override: Optional[float] = None
    runtime_min_delta_minutes_override: Optional[float] = None


class SeasonRuntimeThresholdOut(RuntimeThresholdMixin):
    season_id: int
    show_id: Optional[int] = None
    season_runtime_multiplier_override: Optional[float] = None
    season_runtime_min_delta_minutes_override: Optional[float] = None
    show_runtime_multiplier_override: Optional[float] = None
    show_runtime_min_delta_minutes_override: Optional[float] = None
