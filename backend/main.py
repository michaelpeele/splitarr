import logging
import os
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from database import Base, SessionLocal, engine, ensure_schema
from routers import (
    queue,
    settings,
    folders,
    frames,
    libraries,
    shows,
    runtime_thresholds,
    episodes,
    scoped_scans,
    profiles,
    plex,
    archive as archive_router,
)
from services import archive
from services.library_scan import reclaim_stale_library_scans
from services.scanner import recover_stranded_splits, resume_interrupted_analyses
from services.seed import seed_from_file
from services.watcher import start_watchers, stop_watchers, refresh_watchers

logger = logging.getLogger(__name__)

# Create tables, then backfill columns on databases created by older versions.
Base.metadata.create_all(bind=engine)
ensure_schema()
_startup_db = SessionLocal()
try:
    reclaim_stale_library_scans(_startup_db)
    seed_file = os.getenv("SPLITARR_SEED_FILE", "").strip()
    if seed_file:
        try:
            counts = seed_from_file(_startup_db, seed_file)
            logger.info("Seed file %s applied: %s", seed_file, counts)
        except Exception:
            logger.warning("Seed file %s failed; startup continues", seed_file, exc_info=True)
finally:
    _startup_db.close()


def _purge_archives() -> None:
    """Delete archived originals past the retention window."""
    session = SessionLocal()
    try:
        removed = archive.purge_expired(session)
        if removed:
            logger.info("Purged %s expired archive file(s)", len(removed))
    except Exception:
        logger.warning("Archive purge failed", exc_info=True)
    finally:
        session.close()


def _start_archive_sweep() -> threading.Event:
    """Hourly retention sweep; the archive outlives a single split job."""
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(3600):
            _purge_archives()

    threading.Thread(target=loop, name="archive-sweep", daemon=True).start()
    return stop


@asynccontextmanager
async def lifespan(_: FastAPI):
    recovered = recover_stranded_splits()
    if recovered:
        logger.info("Returned %s stranded split job(s) to review", recovered)
    resumed = resume_interrupted_analyses()
    if resumed:
        logger.info("Resuming %s interrupted split analysis job(s)", resumed)
    start_watchers()
    _purge_archives()
    stop_archive_sweep = _start_archive_sweep()
    try:
        yield
    finally:
        stop_archive_sweep.set()
        stop_watchers()


app = FastAPI(title="Splitarr", version="0.3.0", lifespan=lifespan)


@app.middleware("http")
async def static_cache_headers(request: Request, call_next):
    """Keep the SPA shell fresh without penalising hashed assets.

    Without an explicit Cache-Control, iOS home-screen web clips are free to
    keep serving a heuristically cached index.html, so a rebuilt bundle is not
    picked up until the icon is deleted and re-added.
    """
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/"):
        return response
    if path.startswith("/assets/"):
        # Vite asset filenames contain a content hash, so they never change.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        # index.html and the SPA fallback: always revalidate (cheap 304).
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response

# CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routers
app.include_router(queue.router, prefix="/api/v1/queue", tags=["queue"])
app.include_router(settings.router, prefix="/api/v1/settings", tags=["settings"])
app.include_router(folders.router, prefix="/api/v1/folders", tags=["folders"])
app.include_router(frames.router, prefix="/api/v1/frames", tags=["frames"])
app.include_router(libraries.router, prefix="/api/v1/libraries", tags=["libraries"])
app.include_router(
    libraries.scan_router, prefix="/api/v1/library-scans", tags=["library-scans"]
)
app.include_router(shows.router, prefix="/api/v1/shows", tags=["shows"])
app.include_router(profiles.router, prefix="/api/v1/shows", tags=["shows"])
app.include_router(
    runtime_thresholds.shows_router, prefix="/api/v1/shows", tags=["shows"]
)
app.include_router(
    runtime_thresholds.seasons_router, prefix="/api/v1/seasons", tags=["seasons"]
)
app.include_router(episodes.router, prefix="/api/v1/episodes", tags=["episodes"])
app.include_router(scoped_scans.router, tags=["scoped-scans"])
app.include_router(plex.router, prefix="/api/v1/plex", tags=["plex"])
app.include_router(archive_router.router, prefix="/api/v1/archive", tags=["archive"])


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Serve built frontend if it exists. The catch-all keeps BrowserRouter routes
# (for example /queue) working on a hard refresh.
FRONTEND_DIST = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "dist")
if os.path.isdir(FRONTEND_DIST):

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = os.path.abspath(os.path.join(FRONTEND_DIST, full_path))
        if candidate.startswith(os.path.abspath(FRONTEND_DIST)) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))

    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
