"""Runtime configuration. Everything can be overridden with environment variables."""

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Where the SQLite file and uploaded floor plans live. Kept outside app/ so it
# survives code changes and is easy to back up or delete.
DATA_DIR = Path(os.getenv("ORBIT_DATA_DIR", BACKEND_DIR / "data"))
FLOORPLAN_DIR = DATA_DIR / "floorplans"
DB_PATH = Path(os.getenv("ORBIT_DB_PATH", DATA_DIR / "orbit.db"))

# CORS: local development only. The Vite dev server runs on 5173.
# This is NOT a production setting; for anything beyond a laptop demo, list
# explicit origins and put the API behind proper auth.
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ORBIT_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if o.strip()
]

# Floor-plan upload limits.
MAX_FLOORPLAN_BYTES = int(os.getenv("ORBIT_MAX_FLOORPLAN_MB", "15")) * 1024 * 1024
MAX_FLOORPLAN_PIXELS = 60_000_000  # guards against decompression bombs

# How long an armed "awaiting measurement" capture stays valid. Readings that
# reference an expired capture are rejected instead of being attached to a
# point the user has since walked away from.
CAPTURE_TTL_SECONDS = int(os.getenv("ORBIT_CAPTURE_TTL_SECONDS", "180"))

# Device timestamps more than this far in the future are rejected (bad clock).
MAX_FUTURE_SKEW_SECONDS = 300


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    FLOORPLAN_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
