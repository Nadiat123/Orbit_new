import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config, db


@pytest.fixture()
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "FLOORPLAN_DIR", tmp_path / "floorplans")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    db.reset_engine()
    yield tmp_path
    db.reset_engine()


@pytest.fixture()
def client(data_dir):
    from app.main import app

    with TestClient(app) as c:
        yield c


def png_bytes(w=400, h=250, fmt="PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, fmt)
    return buf.getvalue()


@pytest.fixture()
def survey(client):
    """A session with a 400×250 floor plan."""
    s = client.post("/api/sessions", json={"name": "Test survey"}).json()
    r = client.post(f"/api/sessions/{s['id']}/floorplan", files={"file": ("plan.png", png_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    return r.json()


def reading(**kw):
    base = {"ssid": "LabNet", "bssid": "aa:bb:cc:dd:ee:01", "band": "2.4GHz", "channel": 6, "rssi_dbm": -55.5}
    base.update(kw)
    return base
