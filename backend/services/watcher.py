"""
Debounced folder watcher for splitarr.

Monitors enabled watched folders and triggers a background scan when new or
modified video files appear. Disabled when ``SPLITARR_ENABLE_WATCHDOG`` is not
set to ``1`` (defaults off so tests don't spawn background scans).
"""
import logging
import os
import threading
import time
from typing import Dict, Optional

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from database import SessionLocal
from models import ScanTask, WatchedFolder
from services.scanner import background_scan, is_video_file

logger = logging.getLogger("splitarr.watcher")

debounce_lock = threading.Lock()
_last_event: Dict[str, float] = {}
_DEBOUNCE_SEC = 2.0


class _ScanHandler(FileSystemEventHandler):
    """Watchdog event handler that debounces and triggers a rescan."""

    def on_any_event(self, event):
        if getattr(event, "is_directory", False):
            return
        if not is_video_file(event.src_path):
            return
        now = time.monotonic()
        with debounce_lock:
            last = _last_event.get(event.src_path, 0.0)
            if now - last < _DEBOUNCE_SEC:
                return
            _last_event[event.src_path] = now
        threading.Thread(target=_trigger_scan, daemon=True).start()


def _trigger_scan():
    db = SessionLocal()
    try:
        task = ScanTask(scope="folder", status="pending")
        db.add(task)
        db.commit()
        db.refresh(task)
        background_scan(db, task)
    except Exception:
        logger.exception("watcher scan failed")
    finally:
        db.close()


class WatchdogManager:
    def __init__(self):
        self._observer: Optional[Observer] = None
        self._lock = threading.Lock()

    def _enabled(self) -> bool:
        return os.getenv("SPLITARR_ENABLE_WATCHDOG", "0") == "1"

    def stop(self):
        with self._lock:
            if self._observer:
                self._observer.stop()
                self._observer.join(timeout=5)
                self._observer = None

    def refresh(self, db=None):
        """Rebuild observers based on current enabled watched folders."""
        if not self._enabled():
            return
        paths: list[tuple[str, bool]] = []
        session = db or SessionLocal()
        try:
            rows = session.query(WatchedFolder).filter(
                WatchedFolder.enabled == True  # noqa: E712
            ).all()
            for row in rows:
                if os.path.isdir(row.path):
                    paths.append((row.path, row.recursive))
        finally:
            if db is None:
                session.close()

        self.stop()
        if not paths:
            return
        observer = Observer()
        for p, rec in paths:
            observer.schedule(_ScanHandler(), p, recursive=rec)
        observer.daemon = True
        observer.start()
        with self._lock:
            self._observer = observer
        logger.info("watching %d folder(s): %s", len(paths), [p for p, _ in paths])

    def start(self):
        """Called at app startup; no-op unless SPLITARR_ENABLE_WATCHDOG=1."""
        if not self._enabled():
            return
        self.refresh()

    def stop_all(self):
        self.stop()


manager = WatchdogManager()


def start_watchers():
    """Start watching enabled folders. No-op when the env gate is off."""
    manager.start()


def stop_watchers():
    """Stop the watcher (app shutdown)."""
    manager.stop_all()


def refresh_watchers(db=None):
    """Rebuild the watcher after a folder add/delete/update."""
    manager.refresh(db)
