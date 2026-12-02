"""ORBIT device network selection, for laptop-controlled ESP32-C5 profiles.

This stores ONLY a profile name (not a Wi-Fi password). The C5 will eventually
poll this selection and use its own saved Wi-Fi credentials.
"""
import json
import os
import re
import subprocess
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/device/network", tags=["device"])
Profile = Literal["2.4GHz", "5GHz"]
STATE_FILE = Path(__file__).resolve().parents[2] / "data" / "device_network.json"
_lock = Lock()


class NetworkSelection(BaseModel):
    profile: Profile


def _selected() -> Profile:
    try:
        raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        selected = raw.get("profile")
        if selected in ("2.4GHz", "5GHz"):
            return selected
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return "5GHz"


def wlan_output(*args: str) -> str:
    return subprocess.run(
        ["netsh", "wlan", "show", *args],
        capture_output=True,
        encoding="oem",
        errors="replace",
        timeout=4,
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout


@router.get("/saved")
def saved_networks(request: Request) -> list[str]:
    if request.client is None or request.client.host not in {"127.0.0.1", "::1", "::ffff:127.0.0.1"}:
        raise HTTPException(403, "Open ORBIT on the laptop to list saved Wi-Fi networks")
    if os.name != "nt":
        raise HTTPException(501, "Saved Wi-Fi discovery requires Windows")

    try:
        names = re.findall(r"^\s*(?:All User|Current User) Profile\s*:\s*(.+)$", wlan_output("profiles"), re.M)
        ssids = set()
        for name in dict.fromkeys(name.strip() for name in names):
            try:
                profile = wlan_output("profile", f"name={name}")
            except (OSError, subprocess.SubprocessError):
                continue
            ssids.update(re.findall(r'^\s*SSID name\s*:\s*"([^"\r\n]+)"', profile, re.M))
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(503, "Couldn't read the laptop's saved Wi-Fi networks") from error
    return sorted((ssid for ssid in ssids if len(ssid.encode("utf-8")) <= 32), key=str.casefold)


@router.get("")
def get_network_selection() -> NetworkSelection:
    with _lock:
        return NetworkSelection(profile=_selected())


@router.put("")
def set_network_selection(selection: NetworkSelection) -> NetworkSelection:
    with _lock:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp_file = STATE_FILE.with_suffix(".tmp")
        temp_file.write_text(json.dumps(selection.model_dump()), encoding="utf-8")
        os.replace(temp_file, STATE_FILE)
    return selection
