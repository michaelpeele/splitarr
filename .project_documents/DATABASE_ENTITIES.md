# Splitarr — Database Entities

> Living document — last updated: initial v1. Schema implementation is in
> `backend/models.py`; PostgreSQL-flavored SQL below is intent-level.

SQLite via SQLAlchemy. The database lives at `./data/splitarr.db` (override with
`DATA_DIR` env var).

---

## settings

Key/value store. Values are JSON-encoded strings.

| Column | Type | Notes |
|--------|------|-------|
| key | String (PK) | Setting name |
| value | Text | JSON-encoded value |

---

## watched_folders

Watch folders the scanner polls for new media.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| path | String (unique, not null) | Folder path |
| recursive | Boolean | Walk subfolders (default true) |
| enabled | Boolean | Active toggle (default true) |

---

## series

A TV show, from TMDB and the user's library.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| tmdb_id | Integer | TMDB id (nullable) |
| title | String | |
| overview | Text | |
| poster_path | String | TMDB poster path |
| backdrop_path | String | TMDB backdrop path |
| first_air_date | String | |
| vote_average | Float | |
| created_at | DateTime | server default now() |

Relationships: `seasons` (1..n), `profile` (1:1 ShowProfile).

---

## seasons

A season within a series.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| series_id | Integer (FK → series.id, not null) | |
| season_number | Integer | |
| tmdb_id | Integer | |

Relationships: `series`, `episodes` (1..n, cascade delete).

---

## episodes

An episode within a season.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| season_id | Integer (FK → seasons.id, not null) | |
| episode_number | Integer | |
| tmdb_id | Integer | |
| title | String | |
| overview | Text | |
| runtime_minutes | Integer | |
| air_date | String | |

Relationships: `season`, `files` (1..n EpisodeFile, cascade delete).

---

## episode_files

A discovered media file on disk and its cached metadata.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| episode_id | Integer (FK → episodes.id, nullable) | Linked when matched to a show |
| file_path | String (unique, not null) | Absolute path |
| file_size | Integer | Bytes |
| duration_seconds | Float | Populated only when probed |
| mtime | Float | File mtime at scan time |
| last_probed_at | DateTime | Last ffprobe run |
| is_split | Boolean | True if produced by Splitarr |
| potential_double | Boolean | Duration flagged as a double episode |

Relationships: `episode`, `split_jobs` (1..n, cascade delete).

---

## split_jobs

The core job-tracking table. One row per file being reviewed/split.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| source_path | String | Absolute source path |
| original_filename | String | Filename as found |
| episode_file_id | Integer (FK → episode_files.id) | |
| status | String | pending/analyzing/awaiting_review/processing/completed/failed/cancelled |
| expected_episodes | Integer | Default 2 |
| detection_method | String | chapters/blackframe/silence/manual/logodetection |
| split_points_json | Text | JSON list of detected timestamps |
| approved_points_json | Text | Reserved |
| selected_point | Float | The approved/used split time |
| error_message | Text | Populated on failure |
| parent_job_id | Integer | For re-splits |
| assigned_worker_id | Integer | For distributed mode |
| created_at | DateTime | server default now() |
| updated_at | DateTime | on update |

**Status lifecycle:**
```
pending → analyzing → awaiting_review → processing → completed
                                             ↘ failed
      any of pending/analyzing/awaiting_review/processing → cancelled
```

---

## media_files

Produced files (outputs) after a successful split.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| split_job_id | Integer (FK → split_jobs.id) | |
| episode_file_id | Integer (FK → episode_files.id) | |
| final_path | String | Final output path |
| series_title | String | |
| season | String | |
| episode_numbers | String | |
| file_size | Integer | |
| duration_seconds | Float | |
| created_at | DateTime | |

---

## show_profiles

Per-show learning configuration.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| series_id | Integer (FK → series.id) | |
| auto_split_enabled | Integer | 0=global, 1=always, -1=never |
| preference | String | split_always/split_never/review_first |
| created_at | DateTime | |
| updated_at | DateTime | |

Relationships: `series` (1:1), `history` (1..n SplitPointHistory).

---

## split_point_history

Every approved/marked-wrong split decision, for learning.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| show_profile_id | Integer (FK → show_profiles.id) | |
| split_job_id | Integer (FK → split_jobs.id) | |
| selected_time | Float | |
| total_duration | Float | |
| fraction | Float | selected_time / total_duration |
| method | String | |
| was_correct | Boolean | 1=approved/correct, 0=marked wrong |
| created_at | DateTime | |

---

## worker_nodes

Distributed-mode worker registrations (Phase 4 / optional).

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| name | String | |
| hostname | String | |
| port | Integer | Default 8001 |
| status | String | online/offline |
| last_heartbeat | DateTime | |
| max_concurrent_jobs | Integer | Default 1 |

---

## scan_tasks

Background scan progress tracking.

| Column | Type | Notes |
|--------|------|-------|
| id | Integer (PK) | |
| scope | String | episode/season/show/folder |
| scope_id | Integer | |
| status | String | pending/running/completed/failed/cancelled |
| total_files | Integer | Default 0 |
| processed_files | Integer | Default 0 |
| current_file | String | |
| error_message | Text | |
| created_at | DateTime | |
| updated_at | DateTime | on update |
