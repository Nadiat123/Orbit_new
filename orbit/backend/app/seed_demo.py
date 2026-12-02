"""OPT-IN demo seeding. Never runs automatically.

    python -m app.seed_demo                 # create one labelled [DEMO] survey
    python -m app.seed_demo --floorplan-only ../examples/sample_floorplan.png

Every reading created here has source="demo", a DEMO- SSID and a locally
administered BSSID (02:0D:E0:…). The survey name is prefixed with [DEMO].
"""

import argparse
import io
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from sqlmodel import Session

from . import config
from .db import get_engine, init_db
from .models import SurveySession, utcnow
from .services import demo
from .services.ingest import ingest
from .services.points import create_point

W, H = 1600, 1000
PX_PER_M = 50  # the drawn plan is 32 m × 20 m


def _font(size: int):
    for name in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_floorplan() -> bytes:
    """A simple, original classroom-block plan: 3 classrooms, a lab, a corridor."""
    img = Image.new("RGB", (W, H), "#FBFBFA")
    d = ImageDraw.Draw(img)
    grid = "#EEEEEA"
    for x in range(0, W, PX_PER_M):
        d.line([(x, 0), (x, H)], fill=grid, width=1)
    for y in range(0, H, PX_PER_M):
        d.line([(0, y), (W, y)], fill=grid, width=1)

    wall, thick = "#2E3238", 8
    m = 50
    d.rectangle([m, m, W - m, H - m], outline=wall, width=thick)
    cy1, cy2 = 450, 600  # corridor band
    d.line([(m, cy1), (W - m, cy1)], fill=wall, width=thick)
    d.line([(m, cy2), (W - m, cy2)], fill=wall, width=thick)
    for x in (550, 1050):
        d.line([(x, m), (x, cy1)], fill=wall, width=thick)
    d.line([(800, cy2), (800, H - m)], fill=wall, width=thick)

    # doorways (gaps) + swing arcs
    door = "#FBFBFA"
    for x0 in (250, 750, 1250):
        d.line([(x0, cy1), (x0 + 60, cy1)], fill=door, width=thick + 2)
        d.arc([x0 - 60, cy1 - 60, x0 + 60, cy1 + 60], 270, 360, fill="#9AA0A6", width=2)
    for x0 in (350, 1150):
        d.line([(x0, cy2), (x0 + 60, cy2)], fill=door, width=thick + 2)
        d.arc([x0 - 60, cy2 - 60, x0 + 60, cy2 + 60], 0, 90, fill="#9AA0A6", width=2)
    d.line([(W - m, 490), (W - m, 560)], fill=door, width=thick + 2)  # corridor exit

    # furniture hints
    desk = "#D9DCE0"
    for rx0, rx1 in ((m, 550), (550, 1050), (1050, W - m)):
        for row in range(3):
            for col in range(3):
                x = rx0 + 70 + col * ((rx1 - rx0 - 140) // 3)
                y = m + 90 + row * 100
                d.rectangle([x, y, x + 90, y + 40], fill=desk)
    for i in range(5):
        d.rectangle([m + 80 + i * 130, 700, m + 180 + i * 130, 760], fill=desk)
    d.rectangle([900, 680, 1500, 720], fill=desk)
    d.rectangle([900, 820, 1500, 860], fill=desk)

    label, f, fs = "#5F6670", _font(26), _font(18)
    for text, (x, y) in {
        "Classroom 2.01": (190, 410),
        "Classroom 2.02": (690, 410),
        "Classroom 2.03": (1200, 410),
        "Corridor": (740, 512),
        "Computer Lab 2.04": (300, 900),
        "Project Studio 2.05": (1050, 900),
    }.items():
        d.text((x, y), text, fill=label, font=f)
    d.text((m + 10, H - 38), "SAMPLE FLOOR PLAN · not a real building · grid = 1 m", fill="#8A9099", font=fs)
    d.line([(W - 360, H - 25), (W - 110, H - 25)], fill=wall, width=3)
    d.text((W - 330, H - 50), "5 m (250 px)", fill=label, font=fs)

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# A walk through the rooms and corridor (normalized coordinates).
WALK = [
    (0.14, 0.20), (0.24, 0.36), (0.42, 0.22), (0.58, 0.20), (0.76, 0.34), (0.90, 0.22),
    (0.08, 0.52), (0.30, 0.52), (0.50, 0.52), (0.70, 0.52), (0.92, 0.52),
    (0.16, 0.74), (0.40, 0.86), (0.62, 0.74), (0.80, 0.86), (0.93, 0.72),
]


def seed() -> str:
    init_db()
    config.ensure_dirs()
    with Session(get_engine()) as db:
        s = SurveySession(
            name="[DEMO] Engineering Block · Level 2",
            site="Sample building (synthetic)",
            notes="Seeded with SYNTHETIC demo readings (python -m app.seed_demo). Not hardware data.",
            target_ssid="DEMO-ORBIT-Lab",
            target_bssid="02:0D:E0:00:00:01",
        )
        db.add(s)
        db.flush()
        filename = f"{s.id}_{uuid.uuid4().hex[:8]}.png"
        (config.FLOORPLAN_DIR / filename).write_bytes(draw_floorplan())
        s.floorplan_file = filename
        s.floorplan_original_name = "sample_floorplan.png"
        s.floorplan_width_px, s.floorplan_height_px = W, H
        s.floorplan_uploaded_at = utcnow()
        # Calibrate on the drawn 5 m scale bar.
        s.calib_x1, s.calib_y1 = (W - 360) / W, (H - 25) / H
        s.calib_x2, s.calib_y2 = (W - 110) / W, (H - 25) / H
        s.calib_distance, s.calib_unit = 5.0, "m"
        s.meters_per_pixel = 5.0 / 250
        db.add(s)
        db.commit()

        for i, (x, y) in enumerate(WALK):
            p = create_point(db, s, x, y, created_by="laptop")
            db.commit()
            db.refresh(p)
            db.refresh(s)
            ingest(db, demo.build_demo_ingest(s, p, seed=1000 + i))
            db.refresh(s)
        return s.id


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--floorplan-only", metavar="PATH", help="just write the sample floor-plan PNG to PATH")
    args = ap.parse_args()
    if args.floorplan_only:
        Path(args.floorplan_only).write_bytes(draw_floorplan())
        print(f"Wrote sample floor plan to {args.floorplan_only}")
        return
    sid = seed()
    print(f"Created demo survey {sid} with {len(WALK)} points of SYNTHETIC readings in {config.DB_PATH}")


if __name__ == "__main__":
    main()
