"""End-to-end check of merge + re-split on a real dual-episode split.

Copies a real pair of split outputs (default: Curious George S01E05/E06) into a
throwaway folder, rebuilds the pre-split file from the parts, then splits it
again at a new point. Runs against its own DATA_DIR, so the app database is not
touched.

Usage inside the app container:

    DATA_DIR=/tmp/merge-verify PYTHONPATH=/app/backend \
        python3 /tmp/merge_resplit_check.py

Options (env): VERIFY_SOURCE_DIR (default /output),
VERIFY_WORK_DIR (default <source>/_merge_verify).
"""
import os
import shutil
import sys
from pathlib import Path

SOURCE_DIR = Path(os.getenv("VERIFY_SOURCE_DIR", "/output"))
WORK_DIR = Path(os.getenv("VERIFY_WORK_DIR", str(SOURCE_DIR / "_merge_verify")))
PART1 = SOURCE_DIR / "Curious.George.S01E05.mkv"
PART2 = SOURCE_DIR / "Curious.George.S01E06.mkv"

os.environ.setdefault("DATA_DIR", "/tmp/merge-verify")

sys.path.insert(0, os.getenv("PYTHONPATH", "/app/backend"))

from database import Base, SessionLocal, engine  # noqa: E402
from models import ArchivedFile, MediaFile, SplitJob  # noqa: E402
from services.detector import probe_duration  # noqa: E402
from services import splitter  # noqa: E402


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def main() -> None:
    if not PART1.exists() or not PART2.exists():
        fail(f"missing inputs: {PART1} / {PART2}")

    shutil.rmtree(WORK_DIR, ignore_errors=True)
    WORK_DIR.mkdir(parents=True)
    part1 = WORK_DIR / PART1.name
    part2 = WORK_DIR / PART2.name
    shutil.copy2(PART1, part1)
    shutil.copy2(PART2, part2)

    original_path = str(WORK_DIR / "Curious.George.S01E05-E06.mkv")
    duration1 = probe_duration(str(part1))
    duration2 = probe_duration(str(part2))
    expected = duration1 + duration2
    print(f"parts: {duration1:.3f}s + {duration2:.3f}s = {expected:.3f}s")

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        parent = SplitJob(
            source_path=original_path,
            original_filename="Curious.George.S01E05-E06.mkv",
            status="completed",
            expected_episodes=2,
            detection_method="blackframe",
            split_points_json="[]",
            selected_point=duration1,
        )
        session.add(parent)
        session.flush()
        for path, duration in ((part1, duration1), (part2, duration2)):
            session.add(
                MediaFile(
                    split_job_id=parent.id,
                    final_path=str(path),
                    duration_seconds=duration,
                )
            )
        merge = SplitJob(
            source_path=original_path,
            original_filename="Curious.George.S01E05-E06.mkv",
            status="processing",
            expected_episodes=2,
            detection_method="blackframe",
            split_points_json="[]",
            selected_point=duration1,
            parent_job_id=parent.id,
            kind="merge",
        )
        session.add(merge)
        session.commit()
        merge_id = merge.id

        print("running merge…")
        if not splitter.run_split(merge_id, session):
            session.expire_all()
            fail(f"merge failed: {session.get(SplitJob, merge_id).error_message}")
        session.expire_all()

        merged = Path(original_path)
        if not merged.exists():
            fail("merged original was not written")
        merged_duration = probe_duration(str(merged))
        print(f"merged: {merged_duration:.3f}s (expected {expected:.3f}s)")
        if abs(merged_duration - expected) > 1.0:
            fail("merged duration is off by more than 1s")
        if part1.exists() or part2.exists():
            fail("split parts are still in the library folder")

        review = (
            session.query(SplitJob)
            .filter(SplitJob.source_path == original_path, SplitJob.status == "awaiting_review")
            .order_by(SplitJob.id.desc())
            .first()
        )
        if review is None:
            fail("merge did not queue a review job for the merged file")

        new_point = duration1 - 2.0
        print(f"re-splitting at {new_point:.3f}s…")
        review.selected_point = new_point
        session.commit()
        if not splitter.run_split(review.id, session):
            session.expire_all()
            fail(f"re-split failed: {session.get(SplitJob, review.id).error_message}")
        session.expire_all()

        new_part1 = WORK_DIR / "Curious.George.S01E05.mkv"
        new_part2 = WORK_DIR / "Curious.George.S01E06.mkv"
        for path in (new_part1, new_part2):
            if not path.exists():
                fail(f"re-split output missing: {path}")
        got1 = probe_duration(str(new_part1))
        got2 = probe_duration(str(new_part2))
        print(f"re-split: {got1:.3f}s + {got2:.3f}s = {got1 + got2:.3f}s")
        if abs(got1 - new_point) > 0.5 or abs(got2 - (expected - new_point)) > 0.5:
            fail("re-split durations do not match the new point")

        archived = session.query(ArchivedFile).all()
        print(f"archive rows: {[(Path(row.archive_path).name) for row in archived]}")
        print("PASS: merge + re-split round-trip works")
    finally:
        session.close()


if __name__ == "__main__":
    main()
