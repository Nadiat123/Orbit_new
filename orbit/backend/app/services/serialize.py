"""Convert ORM rows into API response models."""

from sqlalchemy import func
from sqlmodel import Session, select

from ..models import CaptureRequest, Measurement, SurveyPoint, SurveySession
from ..schemas import Calibration, CaptureOut, FloorPlan, MeasurementOut, PointOut, SessionOut


def session_out(db: Session, s: SurveySession) -> SessionOut:
    point_count = db.exec(select(func.count()).select_from(SurveyPoint).where(SurveyPoint.session_id == s.id)).one()
    measurement_count = db.exec(
        select(func.count()).select_from(Measurement).where(Measurement.session_id == s.id)
    ).one()
    sources = sorted(db.exec(select(Measurement.source).where(Measurement.session_id == s.id).distinct()).all())
    last_device = db.exec(
        select(func.max(Measurement.received_at)).where(
            Measurement.session_id == s.id, Measurement.source == "device"
        )
    ).one()

    floorplan = None
    if s.floorplan_file:
        stamp = int(s.floorplan_uploaded_at.timestamp()) if s.floorplan_uploaded_at else 0
        floorplan = FloorPlan(
            url=f"/api/sessions/{s.id}/floorplan?v={stamp}",
            original_name=s.floorplan_original_name,
            width_px=s.floorplan_width_px,
            height_px=s.floorplan_height_px,
            uploaded_at=s.floorplan_uploaded_at,
        )

    calibration = None
    if s.meters_per_pixel:
        calibration = Calibration(
            x1=s.calib_x1,
            y1=s.calib_y1,
            x2=s.calib_x2,
            y2=s.calib_y2,
            distance=s.calib_distance,
            unit=s.calib_unit,
            meters_per_pixel=s.meters_per_pixel,
        )

    target_ssid, target_bssid = s.target_ssid, s.target_bssid
    if s.survey_mode == "active":
        target_ssid = s.survey_ssid
        target_bssid = db.exec(
            select(Measurement.bssid)
            .where(Measurement.session_id == s.id, Measurement.ssid == target_ssid, Measurement.source == "device")
            .group_by(Measurement.bssid)
            .order_by(func.count(func.distinct(Measurement.point_id)).desc(), func.avg(Measurement.rssi_dbm).desc(), Measurement.bssid)
            .limit(1)
        ).first()

    return SessionOut(
        id=s.id,
        name=s.name,
        site=s.site,
        notes=s.notes,
        target_ssid=target_ssid,
        target_bssid=target_bssid,
        survey_mode=s.survey_mode,
        survey_ssid=s.survey_ssid,
        floorplan=floorplan,
        calibration=calibration,
        point_count=point_count,
        measurement_count=measurement_count,
        sources=sources,
        last_device_measurement_at=last_device,
        created_at=s.created_at,
        updated_at=s.updated_at,
    )


def point_out(p: SurveyPoint, measurement_count: int = 0) -> PointOut:
    return PointOut(
        id=p.id,
        session_id=p.session_id,
        label=p.label,
        x=p.x,
        y=p.y,
        created_by=p.created_by,
        note=p.note,
        created_at=p.created_at,
        measurement_count=measurement_count,
    )


def measurement_out(m: Measurement, p: SurveyPoint) -> MeasurementOut:
    return MeasurementOut(
        measurement_id=m.measurement_id,
        session_id=m.session_id,
        point_id=m.point_id,
        point_label=p.label,
        x_coordinate=p.x,
        y_coordinate=p.y,
        capture_id=m.capture_id,
        timestamp=m.timestamp,
        timestamp_source=m.timestamp_source,
        received_at=m.received_at,
        source=m.source,
        device_id=m.device_id,
        ssid=m.ssid,
        bssid=m.bssid,
        band=m.band,
        channel=m.channel,
        frequency_mhz=m.frequency_mhz,
        rssi_dbm=m.rssi_dbm,
        rssi_sample_count=m.rssi_sample_count,
        noise_dbm=m.noise_dbm,
        snr_db=m.snr_db,
        noise_validated=m.noise_validated,
        link_rtt_ms=m.link_rtt_ms,
        download_mbps=m.download_mbps,
        upload_mbps=m.upload_mbps,
        link_jitter_ms=m.link_jitter_ms,
        packet_loss_pct=m.packet_loss_pct,
    )


def capture_out(c: CaptureRequest, p: SurveyPoint) -> CaptureOut:
    return CaptureOut(
        id=c.id,
        session_id=c.session_id,
        point_id=c.point_id,
        point_label=p.label,
        status=c.status,
        created_at=c.created_at,
        expires_at=c.expires_at,
        resolved_at=c.resolved_at,
    )
