"""Synthetic DEMO readings — clearly labelled, never mistaken for hardware data.

Three virtual access points are placed on the floor plan and RSSI is computed
with a log-distance path-loss model plus Gaussian shadowing. This produces a
plausible, spatially consistent signal so the heatmap can be demonstrated
before the ESP32 link exists.

Labelling, so demo rows can never pass as real:
  * source = "demo" on every row (the UI badges it everywhere)
  * SSIDs start with "DEMO-"
  * BSSIDs use the locally-administered prefix 02:0D:E0 (not a real vendor OUI)
  * noise_dbm / snr_db are left null — we don't fabricate unvalidated metrics
"""

import math
import random
import uuid

from ..models import SurveyPoint, SurveySession
from ..schemas import Assignment, MeasurementIngest, Reading

# Two BSSIDs share one SSID on purpose: it demonstrates why the heatmap is
# always drawn per-BSSID instead of mixing APs that merely share a name.
DEMO_APS = [
    {"ssid": "DEMO-ORBIT-Lab", "bssid": "02:0D:E0:00:00:01", "channel": 1, "x": 0.20, "y": 0.32, "p0": -31.0},
    {"ssid": "DEMO-ORBIT-Lab", "bssid": "02:0D:E0:00:00:02", "channel": 6, "x": 0.80, "y": 0.66, "p0": -33.0},
    {"ssid": "DEMO-Campus-Guest", "bssid": "02:0D:E0:00:00:03", "channel": 11, "x": 0.52, "y": 0.08, "p0": -35.0},
]

PATH_LOSS_EXPONENT = 2.7  # indoor classroom/corridor, mostly line-of-sight
SHADOWING_SIGMA_DB = 2.5
ASSUMED_FLOOR_WIDTH_M = 30.0  # used only if the map is not calibrated
DETECTION_FLOOR_DBM = -94.0


def _meters_per_unit(s: SurveySession) -> tuple[float, float]:
    """Metres per normalized unit along x and y."""
    w = s.floorplan_width_px or 1000
    h = s.floorplan_height_px or 700
    if s.meters_per_pixel:
        return w * s.meters_per_pixel, h * s.meters_per_pixel
    mpp = ASSUMED_FLOOR_WIDTH_M / w
    return w * mpp, h * mpp


def demo_rssi(s: SurveySession, ap: dict, x: float, y: float, rng: random.Random) -> float:
    mx, my = _meters_per_unit(s)
    d = math.hypot((x - ap["x"]) * mx, (y - ap["y"]) * my)
    d = max(d, 1.0)
    rssi = ap["p0"] - 10 * PATH_LOSS_EXPONENT * math.log10(d) + rng.gauss(0, SHADOWING_SIGMA_DB)
    return round(max(min(rssi, -20.0), -110.0), 1)


def build_demo_ingest(s: SurveySession, p: SurveyPoint, seed: int | None = None) -> MeasurementIngest:
    rng = random.Random(seed)
    readings = []
    for ap in DEMO_APS:
        rssi = demo_rssi(s, ap, p.x, p.y, rng)
        if rssi < DETECTION_FLOOR_DBM:
            continue
        readings.append(
            Reading(
                measurement_id=f"demo_{uuid.uuid4().hex[:20]}",
                ssid=ap["ssid"],
                bssid=ap["bssid"],
                band="2.4GHz",
                channel=ap["channel"],
                rssi_dbm=rssi,
                rssi_sample_count=8,
            )
        )
    if not readings:  # extremely far from everything; still record the strongest
        ap = DEMO_APS[0]
        readings.append(
            Reading(
                measurement_id=f"demo_{uuid.uuid4().hex[:20]}",
                ssid=ap["ssid"],
                bssid=ap["bssid"],
                band="2.4GHz",
                channel=ap["channel"],
                rssi_dbm=DETECTION_FLOOR_DBM,
                rssi_sample_count=8,
            )
        )
    return MeasurementIngest(
        session_id=s.id,
        assignment=Assignment(point_id=p.id),
        source="demo",
        readings=readings,
    )
