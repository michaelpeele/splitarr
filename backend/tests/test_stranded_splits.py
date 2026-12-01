"""Startup recovery for splits abandoned by a dead worker process.

A split runs as an in-process thread, so recreating the container kills the
work while the row still says ``processing``. Nothing may resume that state on
its own, and the queue treats it as live, so the job has to come back to review.
"""
from services import scanner


def _make_job(tmp_path, status):
    from database import SessionLocal
    from models import SplitJob

    with SessionLocal() as db:
        job = SplitJob(
            source_path=str(tmp_path / f"{status}.mkv"),
            original_filename=f"{status}.mkv",
            status=status,
            expected_episodes=2,
            split_points_json="[]",
            error_message="worker died",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job.id


def test_recover_stranded_splits_returns_processing_jobs_to_review(tmp_path):
    from database import SessionLocal
    from models import SplitJob

    job_id = _make_job(tmp_path, "processing")

    assert scanner.recover_stranded_splits() >= 1

    with SessionLocal() as db:
        job = db.get(SplitJob, job_id)
        assert job.status == "awaiting_review"
        assert job.error_message is None
        assert job.updated_at is not None


def test_recover_stranded_splits_leaves_pending_jobs_alone(tmp_path):
    from database import SessionLocal
    from models import SplitJob

    job_id = _make_job(tmp_path, "pending")

    scanner.recover_stranded_splits()

    with SessionLocal() as db:
        assert db.get(SplitJob, job_id).status == "pending"
