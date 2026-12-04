import io
import csv
from app import db as dbmod
from tests.conftest import png_bytes, reading

DEVICE = {"device_id": "orbit-esp32-01", "firmware": "0.3.1", "uptime_ms": 12345}


def add_point(client, sid, x=0.5, y=0.5):
    r = client.post(f"/api/sessions/{sid}/points", json={"x": x, "y": y})
    assert r.status_code == 201, r.text
    return r.json()


# --------------------------------------------------------------------------- sessions & floor plan


def test_create_and_list_sessions(client):
    assert client.get("/api/sessions").json() == []
    r = client.post("/api/sessions", json={"name": "  Room 2.01  ", "target_bssid": "aa-bb-cc-dd-ee-ff"})
    assert r.status_code == 201
    s = r.json()
    assert s["name"] == "Room 2.01"
    assert s["target_bssid"] == "AA:BB:CC:DD:EE:FF"
    assert s["floorplan"] is None and s["point_count"] == 0
    assert [x["id"] for x in client.get("/api/sessions").json()] == [s["id"]]


def test_blank_name_rejected(client):
    assert client.post("/api/sessions", json={"name": "   "}).status_code == 422


def test_floorplan_upload_validation(client):
    sid = client.post("/api/sessions", json={"name": "x"}).json()["id"]
    bad = client.post(f"/api/sessions/{sid}/floorplan", files={"file": ("plan.png", b"not an image", "image/png")})
    assert bad.status_code == 415
    gif = client.post(f"/api/sessions/{sid}/floorplan", files={"file": ("a.gif", png_bytes(fmt="GIF"), "image/gif")})
    assert gif.status_code == 415
    missing = client.post(f"/api/sessions/{sid}/floorplan")
    assert missing.status_code == 422
    ok = client.post(f"/api/sessions/{sid}/floorplan", files={"file": ("p.jpg", png_bytes(fmt="JPEG"), "image/jpeg")})
    assert ok.status_code == 200
    fp = ok.json()["floorplan"]
    assert (fp["width_px"], fp["height_px"]) == (400, 250)
    img = client.get(fp["url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"


def test_replacing_floorplan_with_points_requires_confirmation(client, survey):
    add_point(client, survey["id"])
    url = f"/api/sessions/{survey['id']}/floorplan"
    r = client.post(url, files={"file": ("p.png", png_bytes(), "image/png")})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "floorplan_has_points"
    r = client.post(url + "?confirm_replace=true", files={"file": ("p.png", png_bytes(), "image/png")})
    assert r.status_code == 200


def test_calibration(client, survey):
    sid = survey["id"]
    r = client.put(
        f"/api/sessions/{sid}/calibration",
        json={"x1": 0.0, "y1": 0.5, "x2": 1.0, "y2": 0.5, "distance": 20, "unit": "m"},
    )
    assert r.status_code == 200
    assert abs(r.json()["calibration"]["meters_per_pixel"] - 20 / 400) < 1e-9
    r = client.put(
        f"/api/sessions/{sid}/calibration",
        json={"x1": 0.5, "y1": 0.5, "x2": 0.501, "y2": 0.5, "distance": 1, "unit": "m"},
    )
    assert r.status_code == 422
    assert client.delete(f"/api/sessions/{sid}/calibration").json()["calibration"] is None


# --------------------------------------------------------------------------- points


def test_points_need_floorplan_and_valid_coords(client):
    sid = client.post("/api/sessions", json={"name": "x"}).json()["id"]
    assert client.post(f"/api/sessions/{sid}/points", json={"x": 0.1, "y": 0.1}).status_code == 409


def test_point_labels_are_stable_and_never_reused(client, survey):
    sid = survey["id"]
    assert client.post(f"/api/sessions/{sid}/points", json={"x": 1.2, "y": 0.1}).status_code == 422
    p1, p2 = add_point(client, sid), add_point(client, sid, 0.2, 0.3)
    assert (p1["label"], p2["label"]) == ("P01", "P02")
    assert client.delete(f"/api/sessions/{sid}/points/{p2['id']}").status_code == 204
    assert add_point(client, sid)["label"] == "P03"


def test_point_from_other_session_rejected(client, survey):
    other = client.post("/api/sessions", json={"name": "other"}).json()
    p = add_point(client, survey["id"])
    assert client.delete(f"/api/sessions/{other['id']}/points/{p['id']}").status_code == 409


# --------------------------------------------------------------------------- ingestion


def test_ingest_by_point_id(client, survey):
    sid = survey["id"]
    p = add_point(client, sid, 0.25, 0.75)
    r = client.post(
        "/api/measurements",
        json={
            "session_id": sid,
            "assignment": {"point_id": p["id"]},
            "device": DEVICE,
            "readings": [reading(measurement_id="esp-1", noise_dbm=-92, snr_db=36.5), reading(bssid="aa:bb:cc:dd:ee:02", channel=11, rssi_dbm=-71)],
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["point_label"] == "P01" and len(r.json()["created"]) == 2
    ms = client.get(f"/api/sessions/{sid}/measurements", params={"point_id": p["id"]}).json()
    m = next(x for x in ms if x["measurement_id"] == "esp-1")
    assert m["frequency_mhz"] == 2437  # derived from channel 6
    assert m["x_coordinate"] == 0.25 and m["y_coordinate"] == 0.75
    assert m["noise_validated"] is False and m["noise_dbm"] == -92
    assert m["timestamp_source"] == "server" and m["source"] == "device"
    sess = client.get(f"/api/sessions/{sid}").json()
    assert sess["sources"] == ["device"] and sess["last_device_measurement_at"]


def test_no_noise_values_are_invented(client, survey):
    p = add_point(client, survey["id"])
    client.post("/api/measurements", json={"session_id": survey["id"], "assignment": {"point_id": p["id"]}, "device": DEVICE, "readings": [reading()]})
    m = client.get(f"/api/sessions/{survey['id']}/measurements").json()[0]
    assert m["noise_dbm"] is None and m["snr_db"] is None


def test_ingest_validation_errors(client, survey):
    sid = survey["id"]
    p = add_point(client, sid)
    base = {"session_id": sid, "assignment": {"point_id": p["id"]}, "device": DEVICE}
    cases = [
        {**base, "readings": [reading(frequency_mhz=2412)]},  # mismatched channel/frequency
        {**base, "readings": [reading(channel=40)]},  # 5 GHz channel claimed as 2.4
        {**base, "readings": [reading(rx_rate_mbps=72)]},  # Pi-only field
        {**base, "readings": [reading(bssid="nope")]},
        {**base, "readings": [reading(rssi_dbm=12)]},
        {**base, "readings": []},
        {**base, "timestamp": "2026-10-21T10:00:00", "readings": [reading()]},  # no timezone
        {"session_id": sid, "assignment": {"point_id": p["id"]}, "readings": [reading()]},  # device missing
        {**base, "assignment": {"point_id": p["id"], "x": 0.1, "y": 0.1}, "readings": [reading()]},
        {**base, "assignment": {}, "readings": [reading()]},
    ]
    for body in cases:
        r = client.post("/api/measurements", json=body)
        assert r.status_code == 422, (body, r.text)
    # Malformed JSON
    r = client.post("/api/measurements", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_ingest_wrong_identifiers(client, survey):
    sid = survey["id"]
    other = client.post("/api/sessions", json={"name": "other"}).json()
    p = add_point(client, sid)
    body = {"assignment": {"point_id": p["id"]}, "device": DEVICE, "readings": [reading()]}
    assert client.post("/api/measurements", json={**body, "session_id": "ses_missing"}).status_code == 404
    assert client.post("/api/measurements", json={**body, "session_id": other["id"]}).status_code == 409
    r = client.post("/api/measurements", json={**body, "session_id": sid, "assignment": {"point_id": "pt_missing"}})
    assert r.status_code == 404


def test_idempotent_retry_and_conflict(client, survey):
    sid = survey["id"]
    p = add_point(client, sid)
    body = {"session_id": sid, "assignment": {"point_id": p["id"]}, "device": DEVICE, "readings": [reading(measurement_id="esp-42")]}
    assert client.post("/api/measurements", json=body).status_code == 201
    retry = client.post("/api/measurements", json=body)
    assert retry.status_code == 200 and retry.json()["duplicates"] == ["esp-42"]
    assert len(client.get(f"/api/sessions/{sid}/measurements").json()) == 1
    changed = {**body, "readings": [reading(measurement_id="esp-42", rssi_dbm=-80)]}
    assert client.post("/api/measurements", json=changed).status_code == 409


def test_capture_flow_rejects_late_readings(client, survey):
    sid = survey["id"]
    p1, p2 = add_point(client, sid, 0.1, 0.1), add_point(client, sid, 0.9, 0.9)
    assert client.get("/api/device/pending-capture").status_code == 204

    c1 = client.post(f"/api/sessions/{sid}/captures", json={"point_id": p1["id"]}).json()
    assert client.get("/api/device/pending-capture").json()["id"] == c1["id"]
    # User moves on and arms P02 before the device answered for P01.
    c2 = client.post(f"/api/sessions/{sid}/captures", json={"point_id": p2["id"]}).json()
    late = client.post("/api/measurements", json={"session_id": sid, "assignment": {"capture_id": c1["id"]}, "device": DEVICE, "readings": [reading(measurement_id="late-1")]})
    assert late.status_code == 409 and late.json()["detail"]["code"] == "capture_cancelled"

    body = {"session_id": sid, "assignment": {"capture_id": c2["id"]}, "device": DEVICE, "readings": [reading(measurement_id="good-1")]}
    ok = client.post("/api/measurements", json=body)
    assert ok.status_code == 201 and ok.json()["point_id"] == p2["id"]
    assert client.get(f"/api/sessions/{sid}/captures/{c2['id']}").json()["status"] == "fulfilled"
    # Retry after fulfilment is recognised as a duplicate, not an error.
    assert client.post("/api/measurements", json=body).status_code == 200
    # A *new* reading against a fulfilled capture is rejected.
    again = {**body, "readings": [reading(measurement_id="good-2")]}
    assert client.post("/api/measurements", json=again).json()["detail"]["code"] == "capture_fulfilled"
    assert client.get(f"/api/sessions/{sid}/measurements", params={"point_id": p1["id"]}).json() == []


def test_capture_from_other_session_rejected(client, survey):
    other = client.post("/api/sessions", json={"name": "o"}).json()
    p = add_point(client, survey["id"])
    c = client.post(f"/api/sessions/{survey['id']}/captures", json={"point_id": p["id"]}).json()
    r = client.post("/api/measurements", json={"session_id": other["id"], "assignment": {"capture_id": c["id"]}, "device": DEVICE, "readings": [reading()]})
    assert r.status_code == 409


def test_capture_expiry(client, survey, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "CAPTURE_TTL_SECONDS", -1)
    p = add_point(client, survey["id"])
    c = client.post(f"/api/sessions/{survey['id']}/captures", json={"point_id": p["id"]}).json()
    r = client.post("/api/measurements", json={"session_id": survey["id"], "assignment": {"capture_id": c["id"]}, "device": DEVICE, "readings": [reading()]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "capture_expired"


def test_coordinate_assignment_creates_device_point(client, survey):
    r = client.post("/api/measurements", json={"session_id": survey["id"], "assignment": {"x": 0.3, "y": 0.4}, "device": DEVICE, "readings": [reading(measurement_id="xy-1")]})
    assert r.status_code == 201
    pts = client.get(f"/api/sessions/{survey['id']}/points").json()
    assert len(pts) == 1 and pts[0]["created_by"] == "device" and pts[0]["x"] == 0.3
    # retry must not create a second point
    client.post("/api/measurements", json={"session_id": survey["id"], "assignment": {"x": 0.3, "y": 0.4}, "device": DEVICE, "readings": [reading(measurement_id="xy-1")]})
    assert len(client.get(f"/api/sessions/{survey['id']}/points").json()) == 1


def test_device_timestamps(client, survey):
    p = add_point(client, survey["id"])
    base = {"session_id": survey["id"], "assignment": {"point_id": p["id"]}, "device": DEVICE, "readings": [reading()]}
    assert client.post("/api/measurements", json={**base, "timestamp": "1970-01-01T00:00:12Z"}).status_code == 422
    assert client.post("/api/measurements", json={**base, "timestamp": "2099-01-01T00:00:00Z"}).status_code == 422
    r = client.post("/api/measurements", json={**base, "timestamp": "2026-10-21T21:25:00+04:00"})
    assert r.status_code == 201
    m = client.get(f"/api/sessions/{survey['id']}/measurements").json()[0]
    assert m["timestamp"] == "2026-10-21T17:25:00Z" and m["timestamp_source"] == "device"


def test_point_with_measurements_cannot_move_and_deletes_cascade(client, survey):
    sid = survey["id"]
    p = add_point(client, sid)
    client.post(f"/api/sessions/{sid}/points/{p['id']}/demo-measurements", json={"seed": 1})
    assert client.patch(f"/api/sessions/{sid}/points/{p['id']}", json={"x": 0.2}).status_code == 409
    assert client.patch(f"/api/sessions/{sid}/points/{p['id']}", json={"note": "by door"}).status_code == 200
    client.delete(f"/api/sessions/{sid}/points/{p['id']}")
    assert client.get(f"/api/sessions/{sid}/measurements").json() == []


# --------------------------------------------------------------------------- demo, networks, export, persistence


def test_demo_measurements_are_labelled(client, survey):
    sid = survey["id"]
    p = add_point(client, sid, 0.2, 0.3)
    r = client.post(f"/api/sessions/{sid}/points/{p['id']}/demo-measurements", json={"seed": 7})
    assert r.status_code == 201
    ms = client.get(f"/api/sessions/{sid}/measurements").json()
    assert ms and all(m["source"] == "demo" for m in ms)
    assert all(m["ssid"].startswith("DEMO-") and m["bssid"].startswith("02:0D:E0") for m in ms)
    assert all(m["noise_dbm"] is None and m["snr_db"] is None for m in ms)
    assert all(m["band"] == "2.4GHz" for m in ms)
    nets = client.get(f"/api/sessions/{sid}/networks").json()
    assert {n["bssid"] for n in nets} <= {"02:0D:E0:00:00:01", "02:0D:E0:00:00:02", "02:0D:E0:00:00:03"}


def test_csv_export(client, survey):
    p = add_point(client, survey["id"])
    client.post(f"/api/sessions/{survey['id']}/points/{p['id']}/demo-measurements")
    r = client.get(f"/api/sessions/{survey['id']}/export.csv")
    assert r.status_code == 200
    header = r.text.splitlines()[0].split(",")
    for f in [
        "timestamp", "session_id", "point_id", "x_coordinate", "rssi_dbm", "source",
        "link_rtt_ms", "download_mbps", "upload_mbps", "link_jitter_ms", "packet_loss_pct",
    ]:
        assert f in header
    assert "noise_validated" not in header


def test_csv_export_anonymizes_network_identifiers_by_default(client, survey):
    p = add_point(client, survey["id"])
    client.post(f"/api/sessions/{survey['id']}/points/{p['id']}/demo-measurements")
    raw = client.get(f"/api/sessions/{survey['id']}/export.csv?anonymize=false").text
    anon = client.get(f"/api/sessions/{survey['id']}/export.csv").text
    assert "02:0D:E0" in raw
    assert "02:0D:E0" not in anon
    rows = list(csv.DictReader(io.StringIO(anon)))
    assert rows and all(r["bssid"].startswith("AP-") for r in rows)
    # same access point keeps the same alias, so coverage can still be analysed
    assert len({r["bssid"] for r in rows}) == len({r["bssid"] for r in csv.DictReader(io.StringIO(raw))})


def test_data_persists_across_restart(client, survey):
    sid = survey["id"]
    p = add_point(client, sid, 0.33, 0.66)
    client.post(f"/api/sessions/{sid}/points/{p['id']}/demo-measurements")
    dbmod.reset_engine()  # simulate server restart
    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as c2:
        s = c2.get(f"/api/sessions/{sid}").json()
        assert s["floorplan"] and s["point_count"] == 1 and s["measurement_count"] >= 1
        assert c2.get(s["floorplan"]["url"]).status_code == 200
        assert c2.get(f"/api/sessions/{sid}/points").json()[0]["x"] == 0.33


def test_delete_session_removes_file(client, survey, data_dir):
    files = list((data_dir / "floorplans").iterdir())
    assert len(files) == 1
    assert client.delete(f"/api/sessions/{survey['id']}").status_code == 204
    assert list((data_dir / "floorplans").iterdir()) == []
    assert client.get(f"/api/sessions/{survey['id']}").status_code == 404


def test_seed_demo(data_dir):
    from app.seed_demo import WALK, seed
    from sqlmodel import Session, select

    from app.models import Measurement

    sid = seed()
    with Session(dbmod.get_engine()) as db:
        ms = db.exec(select(Measurement).where(Measurement.session_id == sid)).all()
    assert len({m.point_id for m in ms}) == len(WALK)
    assert all(m.source == "demo" for m in ms)
