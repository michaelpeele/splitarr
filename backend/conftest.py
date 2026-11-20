"""
Session-wide environment setup for all splitarr backend tests.

Pins DATA_DIR / OUTPUT_DIR to predictable, writable paths BEFORE any test
module imports database, models, main or services — so every pytest collector
and every TestClient shares the SAME engine and the same sqlite file.

The unit tests in test_renamer.py and test_detector.py do not import database
at all and are unaffected.
"""
import os
import sys
from pathlib import Path

# Make `services.*` importable regardless of how pytest is invoked
# (`pytest tests/`, `pytest -k foo`, etc.).
SPLITARR_BACKEND = Path(__file__).resolve().parent
if str(SPLITARR_BACKEND) not in sys.path:
    sys.path.insert(0, str(SPLITARR_BACKEND))

# Pin env vars *before* anything else touches them. A fresh directory per
# pytest session keeps the SQLite database free of leftovers from earlier runs.
import tempfile

DATA_DIR = tempfile.mkdtemp(prefix="splitarr-test-data-")
OUTPUT_DIR = tempfile.mkdtemp(prefix="splitarr-test-output-")
os.environ["DATA_DIR"] = DATA_DIR
os.environ["OUTPUT_DIR"] = OUTPUT_DIR
# Keep the folder watcher off in tests (no background scans from FS events).
os.environ["SPLITARR_ENABLE_WATCHDOG"] = "0"

# Import database early (creates engine / metadata against our dirs),
# then models + main so tables are created exactly once per session.
import database  # noqa: E402
import models    # noqa: E402
database.Base.metadata.create_all(bind=database.engine)
import main     # noqa: E402

APP = main.app
