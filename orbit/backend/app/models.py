"""Database tables.

Three core entities, deliberately kept separate:

    SurveySession 1 ── * SurveyPoint 1 ── * Measurement

Coordinates live on SurveyPoint only (normalized 0–1 relative to the floor-plan
image). Measurements reference a point and never carry their own x/y, so a
reading can't drift away from the location it was taken at.

CaptureRequest is the "selected point awaiting measurement" contract used by
the device flow (see docs/INGESTION_CONTRACT.md).

All datetimes are timezone-aware UTC (sqlmodel's UTCDateTime type).
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey, String, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


class SurveySession(SQLModel, table=True):
    __tablename__ = "survey_session"

    id: str = Field(default_factory=lambda: new_id("ses"), primary_key=True)
    name: str
    site: str | None = None  # building / room, free text
    notes: str | None = None

    # Target access point for the heatmap. SSID alone can be served by several
    # APs, so the heatmap is always drawn for one BSSID.
    target_ssid: str | None = None
    target_bssid: str | None = None
    survey_mode: str | None = None
    survey_ssid: str | None = None

    # Floor plan (stored on disk under data/floorplans/)
    floorplan_file: str | None = None
    floorplan_original_name: str | None = None
    floorplan_width_px: int | None = None
    floorplan_height_px: int | None = None
    floorplan_uploaded_at: datetime | None = None

    # Calibration: two normalized points + their real-world distance.
    calib_x1: float | None = None
    calib_y1: float | None = None
    calib_x2: float | None = None
    calib_y2: float | None = None
    calib_distance: float | None = None
    calib_unit: str | None = None  # "m" or "ft"
    meters_per_pixel: float | None = None  # derived, in floor-plan image pixels

    next_point_seq: int = 1  # point labels P01, P02 … are never reused

    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class SurveyPoint(SQLModel, table=True):
    __tablename__ = "survey_point"
    __table_args__ = (UniqueConstraint("session_id", "label", name="uq_point_label"),)

    id: str = Field(default_factory=lambda: new_id("pt"), primary_key=True)
    session_id: str = Field(
        sa_column=Column(String, ForeignKey("survey_session.id", ondelete="CASCADE"), index=True, nullable=False)
    )
    label: str  # human-facing stable ID, e.g. "P01"
    x: float  # 0–1, fraction of floor-plan width
    y: float  # 0–1, fraction of floor-plan height
    created_by: str = "laptop"  # "laptop" | "device"
    note: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class Measurement(SQLModel, table=True):
    __tablename__ = "measurement"

    # Idempotency key. Devices should send their own stable ID so a retried
    # HTTP POST never creates a second row. The server generates one otherwise.
    measurement_id: str = Field(primary_key=True)
    session_id: str = Field(
        sa_column=Column(String, ForeignKey("survey_session.id", ondelete="CASCADE"), index=True, nullable=False)
    )
    point_id: str = Field(
        sa_column=Column(String, ForeignKey("survey_point.id", ondelete="CASCADE"), index=True, nullable=False)
    )
    capture_id: str | None = None

    # Wall-clock time of the reading (UTC). If the device has no real clock,
    # this is the server receipt time and timestamp_source = "server".
    timestamp: datetime
    timestamp_source: str = "server"  # "device" | "server"
    received_at: datetime = Field(default_factory=utcnow)

    # Origin of the data: "demo" (synthetic), "device" (ESP32/hardware), "manual".
    source: str
    device_id: str | None = None
    device_uptime_ms: int | None = None  # informational only, never used as time

    ssid: str
    bssid: str = Field(index=True)
    band: str
    channel: int
    frequency_mhz: int
    rssi_dbm: float
    rssi_sample_count: int = 1

    # Provisional on current ESP32 firmware. Never auto-filled.
    noise_dbm: float | None = None
    snr_db: float | None = None
    noise_validated: bool = False
    link_rtt_ms: float | None = None
    download_mbps: float | None = None
    upload_mbps: float | None = None
    link_jitter_ms: float | None = None
    packet_loss_pct: float | None = None

    fingerprint: str  # hash of the payload, used to detect conflicting retries


class CaptureRequest(SQLModel, table=True):
    __tablename__ = "capture_request"

    id: str = Field(default_factory=lambda: new_id("cap"), primary_key=True)
    session_id: str = Field(
        sa_column=Column(String, ForeignKey("survey_session.id", ondelete="CASCADE"), index=True, nullable=False)
    )
    point_id: str = Field(
        sa_column=Column(String, ForeignKey("survey_point.id", ondelete="CASCADE"), index=True, nullable=False)
    )
    status: str = "pending"  # pending | fulfilled | cancelled | expired
    created_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime
    resolved_at: datetime | None = None
