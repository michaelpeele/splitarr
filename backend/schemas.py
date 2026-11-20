from datetime import datetime
from pydantic import BaseModel
from typing import Optional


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
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class ApproveRequest(BaseModel):
    selected_time: Optional[float] = None


class ManualSplitRequest(BaseModel):
    selected_time: float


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

class EpisodeOut(BaseModel):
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
