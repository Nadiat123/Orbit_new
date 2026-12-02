"""Measurement ingestion: the single code path used by the ESP32, manual entry and demo data.

Rules (enforced here, documented in docs/INGESTION_CONTRACT.md):

1. session_id must exist.
2. The assignment is resolved explicitly; the server never guesses a point.
   * capture_id must be pending, unexpired and belong to session_id.
   * point_id must belong to session_id.
   * x/y creates a new point (future handheld flow).
3. Readings with a measurement_id already stored are retries:
   * identical payload → reported as duplicate, nothing written (HTTP 200)
   * different payload → 409 conflict
   A retry is recognised before the capture check, so a retry that arrives after
   its capture was fulfilled is still answered correctly.
4. The whole request is atomic: either every new reading is stored or none.
"""

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlmodel import Session

from .. import config
from ..models import CaptureRequest, Measurement, SurveyPoint, SurveySession, utcnow
from ..schemas import IngestResult, MeasurementIngest, Reading
from . import captures
from .errors import api_error
from .points import create_point


LINK_METRICS = ("link_rtt_ms", "download_mbps", "upload_mbps", "link_jitter_ms", "packet_loss_pct")


def _fingerprint(payload: MeasurementIngest, r: Reading) -> str:
    body = {
        "session_id": payload.session_id,
        "source": payload.source,
        "device_id": payload.device.device_id if payload.device else None,
        "timestamp": payload.timestamp.astimezone(timezone.utc).isoformat() if payload.timestamp else None,
        "ssid": r.ssid,
        "bssid": r.bssid,
        "band": r.band,
        "channel": r.channel,
        "frequency_mhz": r.frequency_mhz,
        "rssi_dbm": r.rssi_dbm,
        "rssi_sample_count": r.rssi_sample_count,
        "noise_dbm": r.noise_dbm,
        "snr_db": r.snr_db,
        "noise_validated": r.noise_validated,
    }
    for key in LINK_METRICS:
        value = getattr(r, key)
        if value is not None:
            body[key] = value
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def _resolve_timestamp(payload: MeasurementIngest) -> tuple[datetime, str]:
    now = utcnow()
    if payload.timestamp is None:
        return now, "server"
    ts = payload.timestamp.astimezone(timezone.utc)
    if ts > now + timedelta(seconds=config.MAX_FUTURE_SKEW_SECONDS):
        raise api_error(422, "timestamp_in_future", "timestamp is in the future; is the device clock set?")
    if ts.year < 2024:
        # A device without NTP usually reports 1970 — that is uptime, not wall-clock time.
        raise api_error(
            422, "timestamp_implausible", "timestamp predates 2024; omit it if the device has no real clock"
        )
    return ts, "device"


def ingest(db: Session, payload: MeasurementIngest) -> tuple[IngestResult, bool]:
    """Returns (result, created_any)."""
    s = db.get(SurveySession, payload.session_id)
    if s is None:
        raise api_error(404, "session_not_found", f"session {payload.session_id} does not exist")

    if payload.source == "device" and s.survey_mode == "active":
        if any(r.ssid != s.survey_ssid or r.link_rtt_ms is None for r in payload.readings):
            raise api_error(422, "active_survey_required", "Active readings require the selected SSID and measured link RTT")
    elif s.survey_mode == "passive":
        if any(getattr(r, key) is not None for r in payload.readings for key in LINK_METRICS):
            raise api_error(422, "passive_survey_required", "Passive surveys accept discovery readings only")

    # ---- 1. split retries from new readings
    fps = [_fingerprint(payload, r) for r in payload.readings]
    new_items: list[tuple[Reading, str]] = []
    duplicates: list[Measurement] = []
    for r, fp in zip(payload.readings, fps):
        existing = db.get(Measurement, r.measurement_id) if r.measurement_id else None
        if existing is None:
            new_items.append((r, fp))
            continue
        if existing.session_id != payload.session_id or existing.fingerprint != fp:
            raise api_error(
                409,
                "measurement_id_conflict",
                f"measurement_id {r.measurement_id} already exists with different content",
            )
        duplicates.append(existing)

    dup_points = {m.point_id for m in duplicates}
    if len(dup_points) > 1:
        raise api_error(409, "inconsistent_retry", "retried readings belong to different points")

    a = payload.assignment

    # ---- 2. pure retry: answer from what is stored, write nothing
    if not new_items:
        point = db.get(SurveyPoint, duplicates[0].point_id)
        return (
            IngestResult(
                session_id=s.id,
                point_id=point.id,
                point_label=point.label,
                capture_id=duplicates[0].capture_id,
                created=[],
                duplicates=[m.measurement_id for m in duplicates],
            ),
            False,
        )

    # ---- 3. resolve assignment for new readings
    capture: CaptureRequest | None = None
    if a.capture_id is not None:
        captures.expire_stale(db)
        capture = db.get(CaptureRequest, a.capture_id)
        if capture is None:
            raise api_error(404, "capture_not_found", f"capture {a.capture_id} does not exist")
        if capture.session_id != s.id:
            raise api_error(409, "capture_session_mismatch", "capture belongs to a different session")
        if capture.status != "pending":
            raise api_error(
                409,
                f"capture_{capture.status}",
                f"capture {capture.id} is {capture.status}; re-arm the point on the laptop and measure again",
            )
        point = db.get(SurveyPoint, capture.point_id)
    elif a.point_id is not None:
        point = db.get(SurveyPoint, a.point_id)
        if point is None:
            raise api_error(404, "point_not_found", f"point {a.point_id} does not exist")
        if point.session_id != s.id:
            raise api_error(409, "point_session_mismatch", "point belongs to a different session")
    else:
        if not s.floorplan_file:
            raise api_error(409, "no_floorplan", "session has no floor plan; coordinates would be meaningless")
        point = None

    if point is not None and dup_points and point.id not in dup_points:
        raise api_error(409, "inconsistent_retry", "retried readings belong to a different point")

    if point is None:  # x/y form
        if dup_points:
            point = db.get(SurveyPoint, next(iter(dup_points)))
        else:
            point = create_point(db, s, a.x, a.y, created_by="device")
            db.flush()

    # ---- 4. write
    ts, ts_source = _resolve_timestamp(payload)
    created: list[str] = []
    for r, fp in new_items:
        mid = r.measurement_id or f"ms_{uuid.uuid4().hex[:20]}"
        db.add(
            Measurement(
                measurement_id=mid,
                session_id=s.id,
                point_id=point.id,
                capture_id=capture.id if capture else None,
                timestamp=ts,
                timestamp_source=ts_source,
                source=payload.source,
                device_id=payload.device.device_id if payload.device else None,
                device_uptime_ms=payload.device.uptime_ms if payload.device else None,
                ssid=r.ssid,
                bssid=r.bssid,
                band=r.band,
                channel=r.channel,
                frequency_mhz=r.frequency_mhz,
                rssi_dbm=r.rssi_dbm,
                rssi_sample_count=r.rssi_sample_count,
                noise_dbm=r.noise_dbm,
                snr_db=r.snr_db,
                noise_validated=r.noise_validated,
                link_rtt_ms=r.link_rtt_ms,
                download_mbps=r.download_mbps,
                upload_mbps=r.upload_mbps,
                link_jitter_ms=r.link_jitter_ms,
                packet_loss_pct=r.packet_loss_pct,
                fingerprint=fp,
            )
        )
        created.append(mid)

    if capture is not None:
        capture.status = "fulfilled"
        capture.resolved_at = utcnow()
        db.add(capture)

    s.updated_at = utcnow()
    db.add(s)
    db.commit()
    db.refresh(point)

    return (
        IngestResult(
            session_id=s.id,
            point_id=point.id,
            point_label=point.label,
            capture_id=capture.id if capture else None,
            created=created,
            duplicates=[m.measurement_id for m in duplicates],
        ),
        True,
    )

