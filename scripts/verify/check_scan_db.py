import sqlite3

connection = sqlite3.connect("/app/data/splitarr.db")
connection.row_factory = sqlite3.Row

files = connection.execute(
    "select file_path, duration_seconds, last_probed_at from episode_files"
).fetchall()
assert len(files) == 2, f"expected 2 episode files, got {len(files)}"
for row in files:
    assert row["duration_seconds"] is not None, f"no duration for {row['file_path']}"
    assert row["last_probed_at"] is not None, f"no probe time for {row['file_path']}"

jobs = connection.execute(
    "select source_path, status, expected_episodes from split_jobs"
).fetchall()
assert len(jobs) == 1, f"expected 1 split job, got {len(jobs)}"
job = jobs[0]
assert job["source_path"] == "/media/Show.S01E01E02.mkv", dict(job)
assert job["status"] == "awaiting_review", dict(job)
assert job["expected_episodes"] == 2, dict(job)

print("SCAN_DB_OK files=%d jobs=%d" % (len(files), len(jobs)))
