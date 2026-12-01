import os
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, declarative_base

DATA_DIR = os.getenv("DATA_DIR", "./data")
os.makedirs(DATA_DIR, exist_ok=True)

DATABASE_URL = f"sqlite:///{DATA_DIR}/splitarr.db"
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


@event.listens_for(engine, "connect")
def _configure_sqlite(dbapi_connection, _connection_record):
    """Let the UI keep reading while a scan or split job writes.

    The default rollback journal takes an exclusive lock on every commit. A
    scan that commits per file and a split worker writing at the same moment
    then failed each other with 'database is locked'. WAL keeps readers out of
    the writer's way, and the busy timeout rides out short write bursts.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


# Lightweight, idempotent backfill for existing SQLite databases. create_all()
# never alters a table, so older installs need columns/tables/indexes added
# before any model reads them. No migration framework in this project.
_SCHEMA_ADDITIONS = {
    "series": {
        "approved": "BOOLEAN NOT NULL DEFAULT 0",
        "hidden": "BOOLEAN NOT NULL DEFAULT 0",
        "pending_hide": "BOOLEAN NOT NULL DEFAULT 0",
        "candidate_state": "VARCHAR NOT NULL DEFAULT 'off'",
        "synced_at": "DATETIME",
        "runtime_multiplier": "FLOAT",
        "runtime_min_delta_minutes": "FLOAT",
        "tvmaze_id": "INTEGER",
        "metadata_source": "VARCHAR",
        "poster_url": "VARCHAR",
        "metadata_checked_at": "DATETIME",
    },
    "seasons": {
        "runtime_multiplier": "FLOAT",
        "runtime_min_delta_minutes": "FLOAT",
    },
    "episodes": {
        "approved_as_is": "BOOLEAN NOT NULL DEFAULT 0",
        "override_point": "FLOAT",
        "reviewed_at": "DATETIME",
    },
    "episode_files": {
        "source_key": "VARCHAR",
    },
    "split_jobs": {
        "parent_job_id": "INTEGER",
        "kind": "VARCHAR NOT NULL DEFAULT 'split'",
        "archived_path": "VARCHAR",
        "publish_status": "TEXT",
    },
    "scan_tasks": {
        "worker_id": "VARCHAR",
        "heartbeat_at": "DATETIME",
        "library_id": "INTEGER",
        "target_scope": "VARCHAR",
        "target_id": "INTEGER",
        "skipped_files": "INTEGER DEFAULT 0",
        "unchanged_files": "INTEGER DEFAULT 0",
        "probe_only": "BOOLEAN NOT NULL DEFAULT 0",
        "full_scan": "BOOLEAN NOT NULL DEFAULT 0",
    },
    "scan_fingerprints": {
        "mapped_count": "INTEGER DEFAULT 0",
        "dir_mtime": "FLOAT",
    },
}

_ACTIVE_LIBRARY_SCAN_INDEX = "uq_one_active_library_scan"


def _unique_index_names_for(conn, table: str, column: str) -> list[str]:
    names = []
    for row in conn.execute(text(f"PRAGMA index_list({table})")).fetchall():
        index_name = row[1]
        if not row[2]:  # not unique
            continue
        columns = [
            info[2]
            for info in conn.execute(
                text(f"PRAGMA index_info({index_name})")
            ).fetchall()
        ]
        if columns == [column]:
            names.append(index_name)
    return names


# SQLite does not index foreign keys, so per-episode lookups scanned the whole
# table: listing one show's files meant one 64k-row scan per episode.
_FOREIGN_KEY_INDEXES = (
    ("ix_episode_files_episode_id", "episode_files", "episode_id"),
    ("ix_episode_file_sources_episode_file_id", "episode_file_sources", "episode_file_id"),
    ("ix_episodes_season_id", "episodes", "season_id"),
    ("ix_seasons_series_id", "seasons", "series_id"),
    ("ix_split_jobs_episode_file_id", "split_jobs", "episode_file_id"),
    ("ix_split_jobs_source_path", "split_jobs", "source_path"),
)


def ensure_schema() -> None:
    """Add missing columns/tables/indexes. Safe to call on every startup."""
    with engine.begin() as conn:
        tables = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            ).fetchall()
        }
        for table, columns in _SCHEMA_ADDITIONS.items():
            if table not in tables:
                continue
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
            }
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))

        if "episode_files" in tables:
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS episode_file_sources ("
                    "source_key VARCHAR PRIMARY KEY, "
                    "episode_file_id INTEGER NOT NULL "
                    "REFERENCES episode_files(id) ON DELETE CASCADE, "
                    "library_root_id INTEGER "
                    "REFERENCES library_roots(id) ON DELETE CASCADE, "
                    "file_path VARCHAR)"
                )
            )
            # Old single-key rows become the first root association. Keeping
            # only one key on EpisodeFile caused overlapping roots to steal
            # files; the mapping table now owns that identity.
            conn.execute(
                text(
                    "INSERT OR IGNORE INTO episode_file_sources"
                    "(source_key, episode_file_id, library_root_id, file_path) "
                    "SELECT source_key, id, "
                    "CASE WHEN instr(source_key, ':') > 0 THEN "
                    "CAST(substr(source_key, 1, instr(source_key, ':') - 1) AS INTEGER) "
                    "ELSE NULL END, file_path "
                    "FROM episode_files WHERE source_key IS NOT NULL"
                )
            )
            for index_name in _unique_index_names_for(
                conn, "episode_files", "source_key"
            ):
                conn.execute(text(f"DROP INDEX IF EXISTS {index_name}"))
            tables.add("episode_file_sources")

        for index_name, table, column in _FOREIGN_KEY_INDEXES:
            if table not in tables:
                continue
            conn.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS {index_name} "
                    f"ON {table}({column})"
                )
            )

        if "scan_tasks" in tables:
            active = conn.execute(
                text(
                    "SELECT id FROM scan_tasks "
                    "WHERE scope = 'library' AND status IN ('pending', 'running') "
                    "ORDER BY id"
                )
            ).fetchall()
            for row in active[1:]:
                conn.execute(
                    text(
                        "UPDATE scan_tasks SET status = 'cancelled', "
                        "error_message = 'Superseded by single-active-scan rule' "
                        "WHERE id = :id"
                    ),
                    {"id": row[0]},
                )
            conn.execute(
                text(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS {_ACTIVE_LIBRARY_SCAN_INDEX} "
                    "ON scan_tasks(scope) "
                    "WHERE scope = 'library' AND status IN ('pending', 'running')"
                )
            )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
