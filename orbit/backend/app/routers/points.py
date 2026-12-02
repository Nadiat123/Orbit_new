from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlmodel import Session, select

from ..db import get_db
from ..models import Measurement, SurveyPoint, SurveySession, utcnow
from ..schemas import DemoRequest, IngestResult, PointCreate, PointOut, PointUpdate
from ..services import demo
from ..services.errors import api_error
from ..services.ingest import ingest
from ..services.points import create_point
from ..services.serialize import point_out
from .sessions import get_session_or_404

router = APIRouter(prefix="/api/sessions/{session_id}/points", tags=["points"])


def get_point_or_404(db: Session, session_id: str, point_id: str) -> SurveyPoint:
    p = db.get(SurveyPoint, point_id)
    if p is None:
        raise api_error(404, "point_not_found", f"point {point_id} does not exist")
    if p.session_id != session_id:
        raise api_error(409, "point_session_mismatch", "point belongs to a different session")
    return p


def _count(db: Session, point_id: str) -> int:
    return db.exec(select(func.count()).select_from(Measurement).where(Measurement.point_id == point_id)).one()


@router.get("", response_model=list[PointOut])
def list_points(session_id: str, db: Session = Depends(get_db)):
    get_session_or_404(db, session_id)
    counts = dict(
        db.exec(
            select(Measurement.point_id, func.count())
            .where(Measurement.session_id == session_id)
            .group_by(Measurement.point_id)
        ).all()
    )
    points = db.exec(select(SurveyPoint).where(SurveyPoint.session_id == session_id).order_by(SurveyPoint.label)).all()
    return [point_out(p, counts.get(p.id, 0)) for p in points]


@router.post("", response_model=PointOut, status_code=201)
def add_point(session_id: str, body: PointCreate, db: Session = Depends(get_db)):
    s = get_session_or_404(db, session_id)
    if not s.floorplan_file:
        raise api_error(409, "no_floorplan", "upload a floor plan before placing points")
    p = create_point(db, s, body.x, body.y, created_by="laptop", note=body.note)
    db.commit()
    db.refresh(p)
    return point_out(p)


@router.patch("/{point_id}", response_model=PointOut)
def update_point(session_id: str, point_id: str, body: PointUpdate, db: Session = Depends(get_db)):
    p = get_point_or_404(db, session_id, point_id)
    data = body.model_dump(exclude_unset=True)
    n = _count(db, p.id)
    if ("x" in data or "y" in data) and n:
        raise api_error(
            409,
            "point_has_measurements",
            "this point already has readings taken at its location; delete them before moving it",
        )
    for k, v in data.items():
        if v is not None or k == "note":
            setattr(p, k, v)
    db.add(p)
    s = db.get(SurveySession, session_id)
    s.updated_at = utcnow()
    db.add(s)
    db.commit()
    db.refresh(p)
    return point_out(p, n)


@router.delete("/{point_id}", status_code=204)
def delete_point(session_id: str, point_id: str, db: Session = Depends(get_db)):
    p = get_point_or_404(db, session_id, point_id)
    db.delete(p)  # its measurements and captures cascade
    db.flush()
    s = db.get(SurveySession, session_id)
    remaining = db.exec(select(SurveyPoint).where(SurveyPoint.session_id == session_id)).all()
    if not remaining:
        # Empty survey: a newly placed point should be P01 again.
        s.next_point_seq = 1
    s.updated_at = utcnow()
    db.add(s)
    db.commit()


@router.post("/{point_id}/demo-measurements", response_model=IngestResult, status_code=201)
def add_demo_measurement(
    session_id: str, point_id: str, body: DemoRequest | None = None, db: Session = Depends(get_db)
):
    """Generate a clearly-labelled SYNTHETIC reading for this point (source = "demo").

    Uses the same ingestion path as the device so demo data exercises the real
    validation and storage code.
    """
    s = get_session_or_404(db, session_id)
    p = get_point_or_404(db, session_id, point_id)
    payload = demo.build_demo_ingest(s, p, seed=body.seed if body else None)
    result, _ = ingest(db, payload)
    return result
