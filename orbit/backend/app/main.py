"""ORBIT backend entry point.

Run (from backend/):  uvicorn app.main:app --reload --port 8000
Docs:                 http://127.0.0.1:8000/docs
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__, config
from .db import init_db
from .routers import captures, measurements, points, sessions, device_network, handheld, link


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    echo = await link.start_link_echo()
    _app.state.link_udp_port = link.UDP_PORT if echo is not None else None
    try:
        yield
    finally:
        if echo is not None:
            echo.close()


app = FastAPI(
    title="ORBIT Survey API",
    version=__version__,
    description=(
        "Local backend for the ORBIT Wi-Fi survey app. Stores survey sessions, floor plans, "
        "points and RSSI measurements in SQLite. `POST /api/measurements` is the ingestion "
        "endpoint for the (future) ESP32 handheld — see docs/INGESTION_CONTRACT.md."
    ),
    lifespan=lifespan,
)

# Local development CORS only — explicit origins, not "*". See config.CORS_ORIGINS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)

app.include_router(sessions.router)
app.include_router(points.router)
app.include_router(measurements.router)
app.include_router(captures.router)
app.include_router(device_network.router)
app.include_router(handheld.router)
app.include_router(link.router)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok", "version": __version__, "database": str(config.DB_PATH.name)}
