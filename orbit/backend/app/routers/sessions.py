import csv
import hashlib
import io
import math
import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, update
from sqlmodel import Session, select

from .. import config
from ..db import get_db
from ..models import Measurement, SurveyPoint, SurveySession, utcnow
from ..schemas import _iso_utc, CalibrationIn, NetworkOut, SessionCreate, SessionOut, SessionUpdate, SurveyModeIn
from ..services.errors import api_error
from ..services.serialize import session_out

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

ALLOWED_FORMATS = {"PNG": ("png", "image/png"), "JPEG": ("jpg", "image/jpeg")}


def get_session_or_404(db: Session, session_id: str) -> SurveySession:
    s = db.get(SurveySession, session_id)
    if s is None:
        raise api_error(404, "session_not_found", f"session {session_id} does not exist")
    return s


@router.get("", response_model=list[SessionOut])
def list_sessions(db: Session = Depends(get_db)):
    rows = db.exec(select(SurveySession).order_by(SurveySession.updated_at.desc())).all()
    return [session_out(db, s) for s in rows]


@router.post("", response_model=SessionOut, status_code=201)
def create_session(body: SessionCreate, db: Session = Depends(get_db)):
    s = SurveySession(**body.model_dump())
    db.add(s)
    db.commit()
    db.refresh(s)
    return session_out(db, s)


@router.get("/{session_id}", response_model=SessionOut)
def get_session(session_id: str, db: Session = Depends(get_db)):
    return session_out(db, get_session_or_404(db, session_id))


@router.patch("/{session_id}", response_model=SessionOut)
def update_session(session_id: str, body: SessionUpdate, db: Session = Depends(get_db)):
    s = get_session_or_404(db, session_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "name" and v is None:
            continue
        setattr(s, k, v)
    s.updated_at = utcnow()
    db.add(s)
    db.commit()
    db.refresh(s)
    return session_out(db, s)


@router.put("/{session_id}/survey-mode", response_model=SessionOut)
def set_survey_mode(session_id: str, body: SurveyModeIn, db: Session = Depends(get_db)):
    s = get_session_or_404(db, session_id)
    result = db.execute(
        update(SurveySession)
        .where(SurveySession.id == session_id, SurveySession.floorplan_file.is_(None))
        .values(**body.model_dump(), updated_at=utcnow())
    )
    if not result.rowcount:
        raise api_error(409, "survey_mode_locked", "Start a new survey to change the mode or Wi-Fi network")
    db.commit()
    db.refresh(s)
    return session_out(db, s)


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: str, db: Session = Depends(get_db)):
    s = get_session_or_404(db, session_id)
    file = s.floorplan_file
    db.delete(s)  # points, measurements and captures cascade in SQLite
    db.commit()
    if file:
        (config.FLOORPLAN_DIR / file).unlink(missing_ok=True)


# --------------------------------------------------------------------------- floor plan


@router.post("/{session_id}/floorplan", response_model=SessionOut)
async def upload_floorplan(
    session_id: str,
    file: UploadFile = File(..., description="PNG or JPG floor plan"),
    confirm_replace: bool = Query(False, description="Required if the session already has points"),
    db: Session = Depends(get_db),
):
    s = get_session_or_404(db, session_id)

    if s.floorplan_file:
        n_points = db.exec(
            select(func.count()).select_from(SurveyPoint).where(SurveyPoint.session_id == s.id)
        ).one()
        if n_points and not confirm_replace:
            raise api_error(
                409,
                "floorplan_has_points",
                f"this survey has {n_points} points placed on the current floor plan; "
                "replacing it may misalign them. Re-send with confirm_replace=true to proceed.",
            )

    data = await file.read(config.MAX_FLOORPLAN_BYTES + 1)
    if not data:
        raise api_error(422, "empty_file", "no image data received")
    if len(data) > config.MAX_FLOORPLAN_BYTES:
        raise api_error(413, "file_too_large", f"floor plan must be under {config.MAX_FLOORPLAN_BYTES // 2**20} MB")

    # Trust the bytes, not the file name or browser-supplied MIME type.
    try:
        Image.MAX_IMAGE_PIXELS = config.MAX_FLOORPLAN_PIXELS
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            width, height = img.size
            img.verify()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError):
        raise api_error(415, "unsupported_file_type", "file is not a readable PNG or JPG image")
    if fmt not in ALLOWED_FORMATS:
        raise api_error(415, "unsupported_file_type", f"{fmt} images are not supported; use PNG or JPG")
    if width < 50 or height < 50:
        raise api_error(422, "image_too_small", "floor plan must be at least 50×50 pixels")

    ext, _ = ALLOWED_FORMATS[fmt]
    filename = f"{s.id}_{uuid.uuid4().hex[:8]}.{ext}"
    config.FLOORPLAN_DIR.mkdir(parents=True, exist_ok=True)
    (config.FLOORPLAN_DIR / filename).write_bytes(data)

    old = s.floorplan_file
    s.floorplan_file = filename
    s.floorplan_original_name = (file.filename or "floorplan")[:200]
    s.floorplan_width_px = width
    s.floorplan_height_px = height
    s.floorplan_uploaded_at = utcnow()
    # Calibration is in image pixels; a new image invalidates it.
    s.calib_x1 = s.calib_y1 = s.calib_x2 = s.calib_y2 = None
    s.calib_distance = s.calib_unit = s.meters_per_pixel = None
    s.updated_at = utcnow()
    db.add(s)
    db.commit()
    db.refresh(s)
    if old and old != filename:
        (config.FLOORPLAN_DIR / old).unlink(missing_ok=True)
    return session_out(db, s)


@router.get("/{session_id}/floorplan", response_class=FileResponse)
def get_floorplan(session_id: str, db: Session = Depends(get_db)):
    s = get_session_or_404(db, session_id)
    if not s.floorplan_file:
        raise api_error(404, "no_floorplan", "this survey has no floor plan yet")
    path = config.FLOORPLAN_DIR / s.floorplan_file
    if not path.exists():
        raise api_error(410, "floorplan_missing_on_disk", "floor plan file is missing from the data folder")
    media = "image/png" if path.suffix == ".png" else "image/jpeg"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "max-age=31536000, immutable"})


# --------------------------------------------------------------------------- calibration


@router.put("/{session_id}/calibration", response_model=SessionOut)
def set_calibration(session_id: str, body: CalibrationIn, db: Session = Depends(get_db)):
    s = get_session_or_404(db, session_id)
    if not s.floorplan_file:
        raise api_error(409, "no_floorplan", "upload a floor plan before calibrating")
    px = math.hypot((body.x2 - body.x1) * s.floorplan_width_px, (body.y2 - body.y1) * s.floorplan_height_px)
    if px < 5:
        raise api_error(422, "segment_too_short", "calibration points are too close together")
    meters = body.distance * (0.3048 if body.unit == "ft" else 1.0)
    s.calib_x1, s.calib_y1, s.calib_x2, s.calib_y2 = body.x1, body.y1, body.x2, body.y2
    s.calib_distance, s.calib_unit = body.distance, body.unit
    s.meters_per_pixel = meters / px
    s.updated_at = utcnow()
    db.add(s)
    db.commit()
    db.refresh(s)
    return session_out(db, s)


@router.delete("/{session_id}/calibration", response_model=SessionOut)
def clear_calibration(session_id: str, db: Session = Depends(get_db)):
    s = get_session_or_404(db, session_id)
    s.calib_x1 = s.calib_y1 = s.calib_x2 = s.calib_y2 = None
    s.calib_distance = s.calib_unit = s.meters_per_pixel = None
    s.updated_at = utcnow()
    db.add(s)
    db.commit()
    db.refresh(s)
    return session_out(db, s)


# --------------------------------------------------------------------------- networks & export


@router.get("/{session_id}/networks", response_model=list[NetworkOut])
def list_networks(session_id: str, db: Session = Depends(get_db)):
    """Distinct access points observed in this session (one row per SSID+BSSID)."""
    get_session_or_404(db, session_id)
    rows = db.exec(select(Measurement).where(Measurement.session_id == session_id)).all()
    groups: dict[tuple[str, str], list[Measurement]] = {}
    for m in rows:
        groups.setdefault((m.bssid, m.ssid), []).append(m)
    out = []
    for (bssid, ssid), ms in groups.items():
        latest = max(ms, key=lambda m: m.timestamp)
        out.append(
            NetworkOut(
                ssid=ssid,
                bssid=bssid,
                band=latest.band,
                channel=latest.channel,
                measurement_count=len(ms),
                point_count=len({m.point_id for m in ms}),
                sources=sorted({m.source for m in ms}),
                best_rssi_dbm=max(m.rssi_dbm for m in ms),
            )
        )
    out.sort(key=lambda n: (-n.point_count, -n.best_rssi_dbm))
    return out


CSV_FIELDS = [
    "timestamp", "timestamp_source", "session_id", "point_id", "point_label", "x_coordinate", "y_coordinate",
    "ssid", "bssid", "band", "rssi_dbm", "frequency_mhz", "channel", "noise_dbm", "snr_db",
    "rssi_sample_count", "source", "device_id", "measurement_id", "link_rtt_ms",
    "download_mbps", "upload_mbps", "link_jitter_ms", "packet_loss_pct",
]


def _pseudonym(prefix: str, value: str, salt: str) -> str:
    """Stable short alias for a network identifier, so the same AP keeps the same alias within a session export."""
    if not value:
        return ""
    digest = hashlib.sha256(f"{salt}:{value.strip().lower()}".encode()).hexdigest()
    return f"{prefix}-{digest[:8]}"


@router.get("/{session_id}/export.csv")
def export_csv(session_id: str, anonymize: bool = True, db: Session = Depends(get_db)):
    """Export readings as CSV. Third-party SSIDs/BSSIDs are replaced by stable aliases unless anonymize=false."""
    s = get_session_or_404(db, session_id)
    rows = db.exec(
        select(Measurement, SurveyPoint)
        .join(SurveyPoint, SurveyPoint.id == Measurement.point_id)
        .where(Measurement.session_id == session_id)
        .order_by(SurveyPoint.label, Measurement.timestamp)
    ).all()
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS)
    w.writeheader()
    for m, p in rows:
        w.writerow(
            {
                "timestamp": _iso_utc(m.timestamp),
                "timestamp_source": m.timestamp_source,
                "session_id": m.session_id,
                "point_id": p.id,
                "point_label": p.label,
                "x_coordinate": f"{p.x:.6f}",
                "y_coordinate": f"{p.y:.6f}",
                "ssid": _pseudonym("SSID", m.ssid, session_id) if anonymize else m.ssid,
                "bssid": _pseudonym("AP", m.bssid, session_id) if anonymize else m.bssid,
                "band": m.band,
                "rssi_dbm": m.rssi_dbm,
                "frequency_mhz": m.frequency_mhz,
                "channel": m.channel,
                "noise_dbm": "" if m.noise_dbm is None else m.noise_dbm,
                "snr_db": "" if m.snr_db is None else m.snr_db,
                "rssi_sample_count": m.rssi_sample_count,
                "source": m.source,
                "device_id": m.device_id or "",
                "measurement_id": m.measurement_id,
                "link_rtt_ms": "" if m.link_rtt_ms is None else m.link_rtt_ms,
                "download_mbps": m.download_mbps,
                "upload_mbps": m.upload_mbps,
                "link_jitter_ms": m.link_jitter_ms,
                "packet_loss_pct": m.packet_loss_pct,
            }
        )
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in s.name)[:60] or "survey"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="orbit_{safe}.csv"'},
    )
