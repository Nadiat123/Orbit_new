from fastapi import APIRouter, Depends, Query, Response
from sqlmodel import Session, select

from ..db import get_db
from ..models import Measurement, SurveyPoint, SurveySession, utcnow
from ..schemas import IngestResult, MeasurementIngest, MeasurementOut
from ..services.errors import api_error
from ..services.ingest import ingest
from ..services.serialize import measurement_out
from .sessions import get_session_or_404

router = APIRouter(tags=["measurements"])


@router.post(
    "/api/measurements",
    response_model=IngestResult,
    status_code=201,
    responses={
        200: {"description": "Every reading was a retry of one already stored; nothing written"},
        404: {"description": "Unknown session, point or capture"},
        409: {"description": "Identifiers inconsistent, capture not pending, or conflicting retry"},
        422: {"description": "Payload failed validation"},
    },
)
def post_measurements(payload: MeasurementIngest, response: Response, db: Session = Depends(get_db)):
    """Device ingestion endpoint (ESP32, manual tools, demo generator).

    See docs/INGESTION_CONTRACT.md for the full contract and examples/.
    """
    result, created_any = ingest(db, payload)
    if not created_any:
        response.status_code = 200
    return result


@router.get("/api/sessions/{session_id}/measurements", response_model=list[MeasurementOut])
def list_measurements(
    session_id: str,
    point_id: str | None = Query(None),
    bssid: str | None = Query(None),
    source: str | None = Query(None, description="demo | device | manual"),
    db: Session = Depends(get_db),
):
    get_session_or_404(db, session_id)
    q = (
        select(Measurement, SurveyPoint)
        .join(SurveyPoint, SurveyPoint.id == Measurement.point_id)
        .where(Measurement.session_id == session_id)
    )
    if point_id:
        q = q.where(Measurement.point_id == point_id)
    if bssid:
        q = q.where(Measurement.bssid == bssid.upper())
    if source:
        q = q.where(Measurement.source == source)
    rows = db.exec(q.order_by(Measurement.timestamp.desc())).all()
    return [measurement_out(m, p) for m, p in rows]


@router.delete("/api/sessions/{session_id}/measurements/{measurement_id}", status_code=204)
def delete_measurement(session_id: str, measurement_id: str, db: Session = Depends(get_db)):
    m = db.get(Measurement, measurement_id)
    if m is None:
        raise api_error(404, "measurement_not_found", f"measurement {measurement_id} does not exist")
    if m.session_id != session_id:
        raise api_error(409, "measurement_session_mismatch", "measurement belongs to a different session")
    db.delete(m)
    s = db.get(SurveySession, session_id)
    s.updated_at = utcnow()
    db.add(s)
    db.commit()
