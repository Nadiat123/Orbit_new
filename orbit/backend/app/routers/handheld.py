
"""Local-network handheld survey sync. Not exposed to the internet.

The browser activates a survey; the ESP32 polls the active survey and downloads
a floorplan. JPEG and RGB565 formats are supported.
Readings use the existing ingestion API.
"""

import io
import json
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel
from sqlmodel import Session, select
from sqlalchemy import func

from .. import config
from ..db import get_db
from ..models import SurveySession, SurveyPoint, Measurement


router = APIRouter(prefix="/api/device/survey", tags=["handheld"])

_lock = Lock()

STATE_FILE = config.DATA_DIR / "handheld_active.json"

DEVICE_TOKEN = os.getenv(
    "ORBIT_DEVICE_TOKEN",
    "orbit-local-demo-change-me"
)


class Activate(BaseModel):
    session_id: str | None = None


def require_device(
    x_orbit_device_token: str | None = Header(default=None)
):
    if x_orbit_device_token != DEVICE_TOKEN:
        raise HTTPException(
            401,
            "Device token missing or incorrect"
        )


def active_state():
    with _lock:
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf8"))
            return state if isinstance(state, dict) else {}
        except (OSError, ValueError):
            return {}


def active_id():
    return active_state().get("session_id")


@router.post("/activate")
def activate(
    body: Activate,
    db: Session = Depends(get_db)
):
    if body.session_id is not None:
        s = db.get(SurveySession, body.session_id)

        if s is None:
            raise HTTPException(404, "Survey not found")

        if not s.floorplan_file:
            raise HTTPException(
                409,
                "Upload a floor plan first"
            )

    config.ensure_dirs()

    with _lock:
        temp = STATE_FILE.with_suffix(".tmp")

        temp.write_text(
            json.dumps({"session_id": body.session_id, "activation_id": uuid4().hex}),
            encoding="utf8"
        )

        os.replace(temp, STATE_FILE)

    return {"session_id": body.session_id}


@router.get("/status")
def active_status():
    return {"session_id": active_id()}


@router.get("")
def get_for_device(
    _auth=Depends(require_device),
    db: Session = Depends(get_db)
):
    state = active_state()
    sid = state.get("session_id")
    activation_id = state.get("activation_id")
    s = db.get(SurveySession, sid) if sid else None

    if s is None or not s.floorplan_file:
        return {"active": False, "activation_id": activation_id}

    fp = config.FLOORPLAN_DIR / s.floorplan_file

    if not fp.is_file():
        return {"active": False, "activation_id": activation_id}

    try:
        with Image.open(fp) as img:
            original_width, original_height = img.size
    except OSError:
        return {"active": False, "activation_id": activation_id}

    w, h = fit_dimensions(
        original_width,
        original_height
    )

    return {
        "active": True,
        "activation_id": activation_id,
        "session_id": s.id,
        "name": s.name,
        "survey_mode": s.survey_mode,
        "survey_ssid": s.survey_ssid,
        "floorplan_url": "/api/device/survey/floorplan",
        "floorplan_width": w,
        "floorplan_height": h,
        "floorplan_revision":
            s.floorplan_file + ":landscape-v2"
    }


def fit_dimensions(
    w: int,
    h: int
) -> tuple[int, int]:

    scale = min(380 / w, 260 / h)

    return (
        max(1, round(w * scale)),
        max(1, round(h * scale))
    )


# ======================================
# ORIGINAL JPEG FLOORPLAN ENDPOINT
# PRESERVED
# ======================================

@router.get("/floorplan")
def handheld_floorplan(
    _auth=Depends(require_device),
    db: Session = Depends(get_db)
):
    sid = active_id()
    s = db.get(SurveySession, sid) if sid else None

    if s is None or not s.floorplan_file:
        raise HTTPException(
            404,
            "No active floorplan"
        )

    fp = config.FLOORPLAN_DIR / s.floorplan_file

    try:
        with Image.open(fp) as img:
            img = img.convert("RGB")

            w, h = fit_dimensions(*img.size)

            img = img.resize(
                (w, h),
                Image.Resampling.LANCZOS
            )

            output = io.BytesIO()

            img.save(
                output,
                format="JPEG",
                quality=94,
                subsampling=0,
                optimize=True
            )

    except OSError:
        raise HTTPException(
            404,
            "Floorplan unavailable"
        )

    return Response(
        content=output.getvalue(),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"}
    )


# ======================================
# NEW ESP32-C5 RGB565 FLOORPLAN ENDPOINT
# NO JPEG DECODING REQUIRED ON ESP32
# ======================================

@router.get("/floorplan.rgb565")
def handheld_floorplan_rgb565(
    _auth=Depends(require_device),
    db: Session = Depends(get_db)
):
    return render_rgb565(db, 300)


@router.get("/floorplan.compact.rgb565")
def handheld_floorplan_compact_rgb565(
    session_id: str | None = None,
    _auth=Depends(require_device),
    db: Session = Depends(get_db)
):
    return render_rgb565(db, 280, session_id)


def checked_active_id(expected: str | None):
    sid = active_id()
    if expected is not None and sid != expected:
        raise HTTPException(409, "Active survey changed")
    return sid


def render_rgb565(db: Session, height: int, session_id: str | None = None):
    sid = checked_active_id(session_id)
    s = db.get(SurveySession, sid) if sid else None

    if s is None or not s.floorplan_file:
        raise HTTPException(
            404,
            "No active floorplan"
        )

    fp = config.FLOORPLAN_DIR / s.floorplan_file

    if not fp.is_file():
        raise HTTPException(
            404,
            "Floorplan file missing"
        )

    WIDTH = 480

    try:
        with Image.open(fp) as img:

            img = img.convert("RGB")

            # Resize for the ESP32-C5 TFT.
            img = img.resize(
                (WIDTH, height),
                Image.Resampling.LANCZOS
            )

            rgb = img.tobytes()

    except (OSError, ValueError):
        raise HTTPException(
            404,
            "Floorplan unavailable"
        )

    # RGB565 uses 16 bits (2 bytes) per pixel.
    # Little-endian byte order.
    result = bytearray(WIDTH * height * 2)

    for i in range(WIDTH * height):

        r = rgb[i * 3]
        g = rgb[i * 3 + 1]
        b = rgb[i * 3 + 2]

        pixel = (
            ((r >> 3) << 11)
            | ((g >> 2) << 5)
            | (b >> 3)
        )

        result[i * 2] = pixel & 0xFF
        result[i * 2 + 1] = (pixel >> 8) & 0xFF

    return Response(
        content=bytes(result),
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Image-Width": str(WIDTH),
            "X-Image-Height": str(height),
            "X-Pixel-Format": "RGB565-LE"
        }
    )


# ======================================
# ORIGINAL SURVEY POINTS ENDPOINT
# PRESERVED
# ======================================

@router.get("/points")
def handheld_points(
    session_id: str | None = None,
    _auth=Depends(require_device),
    db: Session = Depends(get_db)
):
    """Authoritative point list, including
    unmeasured laptop-created points."""

    sid = checked_active_id(session_id)

    if not sid or db.get(SurveySession, sid) is None:
        raise HTTPException(
            404,
            "No active survey"
        )

    points = db.exec(
        select(SurveyPoint)
        .where(SurveyPoint.session_id == sid)
        .order_by(SurveyPoint.label)
    ).all()

    counts = dict(
        db.exec(
            select(
                Measurement.point_id,
                func.count()
            )
            .where(Measurement.session_id == sid)
            .group_by(Measurement.point_id)
        ).all()
    )

    return [
        {
            "id": p.id,
            "label": p.label,
            "x": p.x,
            "y": p.y,
            "measurement_count": counts.get(p.id, 0)
        }
        for p in points
    ]