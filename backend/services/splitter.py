import logging
import os
import subprocess
import uuid
from typing import List, Optional

from sqlalchemy.orm import Session

from database import SessionLocal
from models import EpisodeFile, MediaFile, SplitJob
from services import archive, publish
from services.detector import probe_duration
from services.renamer import rename_output_files

logger = logging.getLogger("splitarr.splitter")


def _remove_files(paths: List[str]) -> None:
    for path in paths:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def _ffmpeg_error(stderr: str) -> str:
    stderr = (stderr or "").strip()
    return stderr[-2000:] if stderr else "ffmpeg failed without stderr output"


def _concat_path(path: str) -> str:
    """Escape one path for a line in an ffmpeg concat demuxer list."""
    return str(path).replace("\\", "\\\\").replace("'", "'\\''")


def _write_concat_list(list_path: str, paths: List[str]) -> None:
    with open(list_path, "w", encoding="utf-8") as handle:
        for path in paths:
            handle.write(f"file '{_concat_path(path)}'\n")


def _stream_copy(
    source: str,
    destination: str,
    *,
    seek: Optional[float] = None,
    limit: Optional[float] = None,
) -> None:
    """Run one lossless ffmpeg cut. Seeking stays after -i (output seeking)."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-i", source,
        "-map", "0", "-c", "copy",
    ]
    if seek is not None:
        cmd += ["-ss", f"{seek:.3f}"]
    if limit is not None:
        cmd += ["-t", f"{limit:.3f}"]
    cmd += ["-avoid_negative_ts", "make_zero", destination]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg stream copy failed: {_ffmpeg_error(result.stderr)}")


def _concat_stream_copy(list_path: str, destination: str) -> None:
    """Join segments through the concat demuxer without re-encoding."""
    cmd = [
        "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", list_path,
        "-map", "0", "-c", "copy", "-avoid_negative_ts", "make_zero",
        destination,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg concat failed: {_ffmpeg_error(result.stderr)}")


def _job_outputs(db: Session, job_id: int) -> List[MediaFile]:
    return (
        db.query(MediaFile)
        .filter(MediaFile.split_job_id == job_id)
        .order_by(MediaFile.id)
        .all()
    )


def _run_resplit(db: Session, job_id: int) -> bool:
    """Rebuild a completed split at the child job's boundary via stream copy."""
    job = db.get(SplitJob, job_id)
    if not job:
        return False

    cleanup_paths: List[str] = []
    canonical1 = canonical2 = backup1 = backup2 = None
    install1 = install2 = None
    moved = False
    installed = False

    try:
        if job.selected_point is None:
            raise ValueError("No split point selected")
        new_point = float(job.selected_point)
        if new_point <= 0:
            raise ValueError("Split point must be greater than 0 seconds")
        if not job.parent_job_id:
            raise ValueError("Resplit job has no parent job")

        parent = db.get(SplitJob, job.parent_job_id)
        if not parent or parent.status != "completed":
            raise ValueError("Resplit parent job is not completed")
        if parent.selected_point is None:
            raise ValueError("Resplit parent job has no split point")
        parent_point = float(parent.selected_point)

        outputs = _job_outputs(db, parent.id)
        if len(outputs) != 2:
            raise ValueError("Resplit parent job must have two output files")
        part1, part2 = outputs
        canonical1, canonical2 = part1.final_path, part2.final_path
        if not canonical1 or not canonical2:
            raise ValueError("Resplit parent output is missing a path")
        if not os.path.exists(canonical1) or not os.path.exists(canonical2):
            raise FileNotFoundError("Resplit parent output file is missing")

        # The original may already be archived (or purged), so the two parts
        # are the authoritative length of the pre-split file.
        duration = probe_duration(canonical1) + probe_duration(canonical2)
        if new_point >= duration - 0.5:
            raise ValueError(
                f"Split point {new_point:.3f}s is outside the media duration ({duration:.3f}s)"
            )

        ext1 = os.path.splitext(canonical1)[1] or ".mkv"
        ext2 = os.path.splitext(canonical2)[1] or ext1
        # A re-split publishes like a split: beside the source file when that
        # folder is writable. Jobs split before source placement existed left
        # their parts in the output folder, where Plex never looks, so the
        # rebuilt parts are moved into the library.
        output_dir, placement = publish.resolve_output_dir(
            db, job.source_path or canonical1
        )
        os.makedirs(output_dir, exist_ok=True)
        install1 = os.path.join(output_dir, os.path.basename(canonical1))
        install2 = os.path.join(output_dir, os.path.basename(canonical2))
        token = uuid.uuid4().hex
        prefix = os.path.join(output_dir, f".resplit_{job_id}_{token}")

        temp1 = f"{prefix}_new1{ext1}"
        temp2 = f"{prefix}_new2{ext2}"
        segment = f"{prefix}_segment{ext1}"
        list1 = f"{prefix}_part1.txt"
        list2 = f"{prefix}_part2.txt"
        # Backups stay beside the files they replace: an old part can live on
        # another mount (the output folder), where renaming across to the
        # library would fail with EXDEV.
        backup1 = f"{canonical1}.{token}.bak"
        backup2 = f"{canonical2}.{token}.bak"
        cleanup_paths = [temp1, temp2, segment, list1, list2, backup1, backup2]
        _remove_files(cleanup_paths)

        if new_point > parent_point:
            tail = new_point - parent_point
            _stream_copy(canonical2, segment, limit=tail)
            _write_concat_list(list1, [canonical1, segment])
            _concat_stream_copy(list1, temp1)
            _stream_copy(canonical2, temp2, seek=tail)
        elif new_point < parent_point:
            _stream_copy(canonical1, temp1, limit=new_point)
            _stream_copy(canonical1, segment, seek=new_point)
            _write_concat_list(list2, [segment, canonical2])
            _concat_stream_copy(list2, temp2)
        else:
            raise ValueError("Resplit point matches the parent split point")

        rebuilt1 = probe_duration(temp1)
        rebuilt2 = probe_duration(temp2)
        expected2 = max(0.0, duration - new_point)
        if abs(rebuilt1 - new_point) > 0.5:
            raise ValueError(
                f"Rebuilt part 1 duration {rebuilt1:.3f}s differs from {new_point:.3f}s"
            )
        if abs(rebuilt2 - expected2) > 0.5:
            raise ValueError(
                f"Rebuilt part 2 duration {rebuilt2:.3f}s differs from {expected2:.3f}s"
            )

        # Originals stay in place until both rebuilt files pass verification.
        os.replace(canonical1, backup1)
        os.replace(canonical2, backup2)
        moved = True
        os.replace(temp1, install1)
        os.replace(temp2, install2)
        installed = True

        rebuilt_durations = (rebuilt1, rebuilt2)
        rebuilt_paths = (install1, install2)
        for index, parent_media in enumerate(outputs):
            # The parent rows describe the same two parts, so they follow the
            # files into their published folder.
            parent_media.final_path = rebuilt_paths[index]
            parent_media.file_size = (
                os.path.getsize(rebuilt_paths[index])
                if os.path.exists(rebuilt_paths[index])
                else None
            )
            db.add(
                MediaFile(
                    split_job_id=job.id,
                    episode_file_id=parent_media.episode_file_id,
                    final_path=rebuilt_paths[index],
                    series_title=parent_media.series_title,
                    season=parent_media.season,
                    episode_numbers=parent_media.episode_numbers,
                    file_size=(
                        os.path.getsize(rebuilt_paths[index])
                        if os.path.exists(rebuilt_paths[index])
                        else None
                    ),
                    duration_seconds=rebuilt_durations[index],
                )
            )

        job.status = "completed"
        job.error_message = None
        db.commit()
        _remove_files([backup1, backup2])

        # Archive a pre-split original that is still in place, then ask Plex
        # to rescan the folder the parts landed in.
        try:
            job.publish_status = publish.after_split(
                db,
                job,
                job.source_path or install1,
                list(rebuilt_paths),
                placement,
            )
            db.commit()
        except Exception:
            logger.warning("Post-resplit publishing failed", exc_info=True)
            db.rollback()
        return True

    except Exception as exc:
        if installed:
            _remove_files([path for path in (install1, install2) if path])
        if moved and canonical1 and canonical2 and backup1 and backup2:
            for backup, canonical in ((backup1, canonical1), (backup2, canonical2)):
                if os.path.exists(backup) and not os.path.exists(canonical):
                    os.replace(backup, canonical)
        _remove_files(cleanup_paths)
        db.rollback()
        failed_job = db.get(SplitJob, job_id)
        if failed_job:
            failed_job.status = "failed"
            failed_job.error_message = str(exc)
            db.commit()
        return False


def _run_merge(db: Session, job_id: int) -> bool:
    """Rebuild the pre-split original from a completed split's two parts.

    The archived original is restored when it is still inside the retention
    window (an instant rename). Otherwise the parts are concatenated
    losslessly. A fresh review job is queued on the merged file so the user can
    pick a new split point straight away.
    """
    job = db.get(SplitJob, job_id)
    if not job or not job.parent_job_id:
        return False

    temp_path = list_path = None
    target = None

    try:
        parent = db.get(SplitJob, job.parent_job_id)
        if not parent or parent.status != "completed":
            raise ValueError("Merge parent job is not completed")

        outputs = _job_outputs(db, parent.id)
        if len(outputs) != 2:
            raise ValueError("Merge parent job must have two output files")
        part_paths = [media.final_path for media in outputs]
        if any(not path or not os.path.exists(path) for path in part_paths):
            raise FileNotFoundError("A merge parent output file is missing")

        target = parent.source_path
        if not target and parent.episode_file_id:
            episode_file = db.get(EpisodeFile, parent.episode_file_id)
            target = episode_file.file_path if episode_file else None
        if not target:
            raise ValueError("Merge parent has no original path to restore")
        if os.path.exists(target):
            raise ValueError(f"Original file is still in place: {target}")

        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)

        # Fast path: the original is still archived, so move it back untouched.
        restored = archive.restore_original(db, target)
        if restored:
            merged_from = "archived original restored"
        else:
            ext = os.path.splitext(target)[1] or os.path.splitext(part_paths[0])[1]
            prefix = os.path.join(
                os.path.dirname(os.path.abspath(target)),
                f".merge_{job_id}_{uuid.uuid4().hex}",
            )
            temp_path = f"{prefix}{ext}"
            list_path = f"{prefix}.txt"
            _write_concat_list(list_path, part_paths)
            _concat_stream_copy(list_path, temp_path)

            expected = sum(probe_duration(path) for path in part_paths)
            merged_duration = probe_duration(temp_path)
            if abs(merged_duration - expected) > 1.0:
                raise ValueError(
                    f"Merged duration {merged_duration:.3f}s differs from "
                    f"the parts total {expected:.3f}s"
                )
            os.replace(temp_path, target)
            merged_from = "two parts joined"

        # The parts are redundant once the dual-episode file is back. A
        # re-split child row describes the same two parts as its parent, so
        # both sets of rows go with the files into the archive.
        for media in outputs:
            archive.archive_file(db, media.final_path, split_job_id=parent.id)
        owners = {parent.id}
        if parent.parent_job_id:
            owners.add(parent.parent_job_id)
        for owner_id in owners:
            db.query(MediaFile).filter(
                MediaFile.split_job_id == owner_id
            ).delete(synchronize_session=False)

        if parent.episode_file_id:
            episode_file = db.get(EpisodeFile, parent.episode_file_id)
            episode = episode_file.episode if episode_file else None
            if episode is not None:
                episode.approved_as_is = False
                episode.override_point = None
                episode.reviewed_at = None

        review = SplitJob(
            source_path=target,
            original_filename=parent.original_filename or os.path.basename(target),
            episode_file_id=parent.episode_file_id,
            status="awaiting_review",
            expected_episodes=parent.expected_episodes,
            detection_method=parent.detection_method,
            split_points_json=parent.split_points_json,
            selected_point=parent.selected_point,
            kind="split",
        )
        db.add(review)
        db.flush()

        summary = (
            f"merged back to {os.path.basename(target)} ({merged_from}); "
            f"job {review.id} waits for a new split point"
        )
        parent.status = "merged"
        parent.publish_status = summary
        # A re-split child replaced its ancestor's parts, so once those parts
        # are archived the ancestor has no outputs of its own either.
        if parent.parent_job_id and getattr(parent, "kind", "split") == "split":
            ancestor = db.get(SplitJob, parent.parent_job_id)
            if ancestor is not None:
                ancestor.status = "merged"
                ancestor.publish_status = summary
        job.status = "completed"
        job.publish_status = summary
        job.error_message = None
        db.commit()

        try:
            publish.refresh_plex(db, [os.path.dirname(os.path.abspath(target))])
        except Exception:
            logger.warning("Post-merge Plex refresh failed", exc_info=True)
        return True

    except Exception as exc:
        _remove_files([path for path in (temp_path, list_path) if path])
        db.rollback()
        failed_job = db.get(SplitJob, job_id)
        if failed_job:
            failed_job.status = "failed"
            failed_job.error_message = str(exc)
            db.commit()
        return False


def _run_split(db: Session, job_id: int) -> bool:
    job = db.get(SplitJob, job_id)
    if not job:
        return False

    if getattr(job, "kind", "split") == "merge":
        return _run_merge(db, job_id)
    if job.parent_job_id is not None:
        return _run_resplit(db, job_id)

    temp_paths: List[str] = []
    try:
        if job.selected_point is None:
            raise ValueError("No split point selected")

        split_point = float(job.selected_point)
        source = job.source_path
        if not source or not os.path.exists(source):
            raise FileNotFoundError(f"Source file not found: {source}")

        duration = probe_duration(source)
        if split_point <= 0:
            raise ValueError("Split point must be greater than 0 seconds")
        if split_point >= duration - 0.5:
            raise ValueError(
                f"Split point {split_point:.3f}s is outside the media duration ({duration:.3f}s)"
            )

        output_dir, placement = publish.resolve_output_dir(db, source)
        os.makedirs(output_dir, exist_ok=True)

        base, ext = os.path.splitext(os.path.basename(source))
        temp1 = os.path.join(output_dir, f".{base}.part1{ext}")
        temp2 = os.path.join(output_dir, f".{base}.part2{ext}")
        temp_paths = [temp1, temp2]
        _remove_files(temp_paths)

        # Lossless cuts. Part 2 uses output seeking so the first frames after
        # the split point are not skipped to the previous keyframe.
        cmd1 = [
            "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", source,
            "-map", "0", "-c", "copy", "-t", f"{split_point:.3f}",
            "-avoid_negative_ts", "make_zero",
            temp1,
        ]
        result1 = subprocess.run(cmd1, capture_output=True, text=True)
        if result1.returncode != 0:
            raise RuntimeError(f"ffmpeg part 1 failed: {_ffmpeg_error(result1.stderr)}")

        cmd2 = [
            "ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", source,
            "-map", "0", "-c", "copy", "-ss", f"{split_point:.3f}",
            "-avoid_negative_ts", "make_zero",
            temp2,
        ]
        result2 = subprocess.run(cmd2, capture_output=True, text=True)
        if result2.returncode != 0:
            raise RuntimeError(f"ffmpeg part 2 failed: {_ffmpeg_error(result2.stderr)}")

        final_paths = rename_output_files(
            temp1,
            temp2,
            job.original_filename or os.path.basename(source),
            source,
            output_dir=output_dir,
        )

        part_durations = (split_point, max(0.0, duration - split_point))
        for index, final_path in enumerate(final_paths):
            media = MediaFile(
                split_job_id=job.id,
                episode_file_id=job.episode_file_id,
                final_path=final_path,
                file_size=os.path.getsize(final_path) if os.path.exists(final_path) else None,
                duration_seconds=part_durations[index] if index < len(part_durations) else None,
            )
            db.add(media)

        job.status = "completed"
        job.error_message = None
        db.commit()

        # Archive + Plex run after the split is safe on disk. A failure here
        # is reported on the job, never raised as a failed split.
        try:
            job.publish_status = publish.after_split(
                db, job, source, final_paths, placement
            )
            db.commit()
        except Exception as exc:
            logger.warning("Post-split publishing failed", exc_info=True)
            db.rollback()
            job = db.get(SplitJob, job.id)
            if job:
                job.publish_status = f"post-split actions failed: {exc}"
                db.commit()
        return True

    except Exception as exc:
        _remove_files(temp_paths)
        db.rollback()
        failed_job = db.get(SplitJob, job_id)
        if failed_job:
            failed_job.status = "failed"
            failed_job.error_message = str(exc)
            db.commit()
        return False


def run_split(job_id: int, db: Optional[Session] = None) -> bool:
    """
    Execute a split or merge job. When called from a background task, the job
    opens its own session; request-scoped sessions must not cross thread
    boundaries.
    """
    own_session = db is None
    session = db or SessionLocal()
    try:
        return _run_split(session, job_id)
    finally:
        if own_session:
            session.close()
