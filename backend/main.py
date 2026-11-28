import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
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
)
from services.library_scan import reclaim_stale_library_scans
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


@asynccontextmanager
async def lifespan(_: FastAPI):
    start_watchers()
    try:
        yield
    finally:
        stop_watchers()


app = FastAPI(title="Splitarr", version="0.1.0", lifespan=lifespan)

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
