"""Small, deterministic Wi-Fi helpers (no guessing, no invented metrics)."""

import re

BSSID_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")

BANDS = ("2.4GHz", "5GHz", "6GHz")


def normalize_bssid(value: str) -> str:
    v = value.strip().replace("-", ":").upper()
    if not BSSID_RE.match(v):
        raise ValueError("bssid must look like AA:BB:CC:DD:EE:FF")
    return v


def normalize_band(value: str) -> str:
    v = value.strip().lower().replace(" ", "").replace("ghz", "")
    mapping = {"2.4": "2.4GHz", "2": "2.4GHz", "5": "5GHz", "6": "6GHz"}
    if v not in mapping:
        raise ValueError("band must be one of 2.4GHz, 5GHz, 6GHz")
    return mapping[v]


def frequency_for_channel(band: str, channel: int) -> int | None:
    """IEEE 802.11 channel centre frequency. Returns None if channel is not valid for band."""
    if band == "2.4GHz":
        if 1 <= channel <= 13:
            return 2407 + 5 * channel
        if channel == 14:
            return 2484
        return None
    if band == "5GHz":
        if 32 <= channel <= 177:
            return 5000 + 5 * channel
        return None
    if band == "6GHz":
        if 1 <= channel <= 233:
            return 5950 + 5 * channel
        return None
    return None
