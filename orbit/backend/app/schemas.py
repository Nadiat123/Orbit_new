"""Request / response models (validation + OpenAPI docs at /docs)."""

import re
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator, model_validator

from . import rf


def _iso_utc(d: datetime | None) -> str | None:
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UTCDatetime = Annotated[datetime, PlainSerializer(_iso_utc, return_type=str)]

MEASUREMENT_ID_RE = re.compile(r"^[A-Za-z0-9._:\-]{1,64}$")

Norm = Annotated[float, Field(ge=0.0, le=1.0)]


# --------------------------------------------------------------------------- sessions


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    site: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    target_ssid: str | None = Field(default=None, max_length=32)
    target_bssid: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v

    @field_validator("target_bssid")
    @classmethod
    def _bssid(cls, v):
        return rf.normalize_bssid(v) if v else None


class SessionUpdate(SessionCreate):
    name: str | None = Field(default=None, min_length=1, max_length=120)  # type: ignore[assignment]

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class SurveyModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    survey_mode: Literal["active", "passive"]
    survey_ssid: str | None = Field(default=None, min_length=1, max_length=32)

    @model_validator(mode="after")
    def check_network(self):
        if (self.survey_mode == "active") != bool(self.survey_ssid):
            raise ValueError("Select a Wi-Fi network for Active mode only")
        return self


class Calibration(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float
    distance: float
    unit: str
    meters_per_pixel: float


class FloorPlan(BaseModel):
    url: str
    original_name: str | None
    width_px: int
    height_px: int
    uploaded_at: UTCDatetime | None


class SessionOut(BaseModel):
    id: str
    name: str
    site: str | None
    notes: str | None
    target_ssid: str | None
    target_bssid: str | None
    survey_mode: Literal['active', 'passive'] | None = None
    survey_ssid: str | None = None
    floorplan: FloorPlan | None
    calibration: Calibration | None
    point_count: int
    measurement_count: int
    sources: list[str]  # distinct measurement sources present: demo / device / manual
    last_device_measurement_at: UTCDatetime | None
    created_at: UTCDatetime
    updated_at: UTCDatetime


class CalibrationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x1: Norm
    y1: Norm
    x2: Norm
    y2: Norm
    distance: float = Field(gt=0, le=10_000)
    unit: Literal["m", "ft"] = "m"


# --------------------------------------------------------------------------- points


class PointCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: Norm
    y: Norm
    note: str | None = Field(default=None, max_length=500)


class PointUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: Norm | None = None
    y: Norm | None = None
    note: str | None = Field(default=None, max_length=500)


class PointOut(BaseModel):
    id: str
    session_id: str
    label: str
    x: float
    y: float
    created_by: str
    note: str | None
    created_at: UTCDatetime
    measurement_count: int = 0


# --------------------------------------------------------------------------- measurements


class Reading(BaseModel):
    """One AP observation as produced by the ESP32 firmware.

    Only fields the current firmware actually produces are accepted. Unknown
    fields (e.g. rx_rate_mbps from the Raspberry Pi prototype) are rejected so
    they can't silently creep into the dataset.
    """

    model_config = ConfigDict(extra="forbid")

    measurement_id: str | None = Field(
        default=None,
        description="Device-generated idempotency key, unique per reading. Retries must reuse it.",
    )
    ssid: str = Field(max_length=32, description="Empty string allowed for hidden networks")
    bssid: str
    band: str = Field(description="2.4GHz | 5GHz | 6GHz (current ESP32 firmware: 2.4GHz only)")
    channel: int = Field(ge=1, le=233)
    frequency_mhz: int | None = Field(default=None, description="If omitted, derived from channel (IEEE table)")
    rssi_dbm: float = Field(ge=-120, le=0)
    rssi_sample_count: int = Field(default=1, ge=1, le=10_000)
    noise_dbm: float | None = Field(default=None, ge=-130, le=0, description="Provisional on ESP32")
    snr_db: float | None = Field(default=None, ge=-20, le=100, description="Provisional on ESP32")
    noise_validated: bool = Field(default=False, description="Keep false until the method is validated")
    link_rtt_ms: float | None = Field(default=None, ge=0, le=60_000)
    download_mbps: float | None = Field(default=None, ge=0, le=10_000)
    upload_mbps: float | None = Field(default=None, ge=0, le=10_000)
    link_jitter_ms: float | None = Field(default=None, ge=0, le=60_000)
    packet_loss_pct: float | None = Field(default=None, ge=0, le=100)

    @field_validator("measurement_id")
    @classmethod
    def _mid(cls, v):
        if v is not None and not MEASUREMENT_ID_RE.match(v):
            raise ValueError("measurement_id must be 1–64 chars of A-Z a-z 0-9 . _ : -")
        return v

    @field_validator("bssid")
    @classmethod
    def _bssid(cls, v):
        return rf.normalize_bssid(v)

    @field_validator("band")
    @classmethod
    def _band(cls, v):
        return rf.normalize_band(v)

    @model_validator(mode="after")
    def _channel_freq(self):
        expected = rf.frequency_for_channel(self.band, self.channel)
        if expected is None:
            raise ValueError(f"channel {self.channel} is not valid for band {self.band}")
        if self.frequency_mhz is None:
            self.frequency_mhz = expected
        elif self.frequency_mhz != expected:
            raise ValueError(
                f"frequency_mhz {self.frequency_mhz} does not match channel {self.channel} "
                f"({expected} MHz) in {self.band}"
            )
        return self


class Assignment(BaseModel):
    """Where a reading belongs. Exactly one form must be used.

    * capture_id – reply to a capture the laptop armed (recommended device flow)
    * point_id   – an existing point in the session (laptop-assigned)
    * x, y       – a new location chosen on the handheld (future Nextion flow)
    """

    model_config = ConfigDict(extra="forbid")
    capture_id: str | None = None
    point_id: str | None = None
    x: Norm | None = None
    y: Norm | None = None

    @model_validator(mode="after")
    def _one_form(self):
        forms = sum(
            [self.capture_id is not None, self.point_id is not None, self.x is not None or self.y is not None]
        )
        if forms != 1:
            raise ValueError("assignment must contain exactly one of: capture_id, point_id, or x+y")
        if (self.x is None) != (self.y is None):
            raise ValueError("x and y must be provided together")
        return self


class DeviceInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=64)
    firmware: str | None = Field(default=None, max_length=32)
    uptime_ms: int | None = Field(default=None, ge=0, description="Informational. Not a timestamp.")


class MeasurementIngest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    session_id: str
    assignment: Assignment
    source: Literal["device", "manual", "demo"] = "device"
    device: DeviceInfo | None = None
    timestamp: datetime | None = Field(
        default=None,
        description="ISO-8601 with timezone if the device has a real clock (NTP). Omit otherwise; "
        "the server stamps receipt time in UTC.",
    )
    readings: list[Reading] = Field(min_length=1, max_length=64)

    @field_validator("timestamp")
    @classmethod
    def _tz(cls, v):
        if v is not None and v.tzinfo is None:
            raise ValueError("timestamp must include a timezone, e.g. 2026-10-21T17:25:00Z")
        return v

    @model_validator(mode="after")
    def _device_required(self):
        if self.source == "device" and self.device is None:
            raise ValueError("device info is required when source is 'device'")
        ids = [r.measurement_id for r in self.readings if r.measurement_id]
        if len(ids) != len(set(ids)):
            raise ValueError("measurement_id values must be unique within a request")
        return self


class MeasurementOut(BaseModel):
    """Flattened measurement: includes the owning point's label and coordinates."""

    measurement_id: str
    session_id: str
    point_id: str
    point_label: str
    x_coordinate: float
    y_coordinate: float
    capture_id: str | None
    timestamp: UTCDatetime
    timestamp_source: str
    received_at: UTCDatetime
    source: str
    device_id: str | None
    ssid: str
    bssid: str
    band: str
    channel: int
    frequency_mhz: int
    rssi_dbm: float
    rssi_sample_count: int
    noise_dbm: float | None
    snr_db: float | None
    noise_validated: bool
    link_rtt_ms: float | None = None
    download_mbps: float | None = None
    upload_mbps: float | None = None
    link_jitter_ms: float | None = None
    packet_loss_pct: float | None = None


class IngestResult(BaseModel):
    session_id: str
    point_id: str
    point_label: str
    capture_id: str | None
    created: list[str]
    duplicates: list[str]


class NetworkOut(BaseModel):
    ssid: str
    bssid: str
    band: str
    channel: int
    measurement_count: int
    point_count: int
    sources: list[str]
    best_rssi_dbm: float


class DemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seed: int | None = Field(default=None, description="Optional for reproducible demo values")


# --------------------------------------------------------------------------- captures


class CaptureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    point_id: str


class CaptureOut(BaseModel):
    id: str
    session_id: str
    point_id: str
    point_label: str
    status: str
    created_at: UTCDatetime
    expires_at: UTCDatetime
    resolved_at: UTCDatetime | None
