from fastapi import APIRouter, Depends, Response
from sqlmodel import Session

from ..db import get_db
from ..models import CaptureRequest, SurveyPoint, utcnow
from ..schemas import CaptureCreate, CaptureOut
from ..services import captures
from ..services.errors import api_error
from ..services.serialize import capture_out
from .points import get_point_or_404
from .sessions import get_session_or_404

router = APIRouter(tags=["captures"])


@router.post("/api/sessions/{session_id}/captures", response_model=CaptureOut, status_code=201)
def arm_capture(session_id: str, body: CaptureCreate, db: Session = Depends(get_db)):
    """Mark a point as 'awaiting measurement'. Cancels any other pending capture."""
    get_session_or_404(db, session_id)
    p = get_point_or_404(db, session_id, body.point_id)
    cap = captures.arm(db, session_id, p.id)
    return capture_out(cap, p)


@router.get("/api/sessions/{session_id}/captures/active", response_model=CaptureOut | None)
def get_active_capture(session_id: str, db: Session = Depends(get_db)):
    get_session_or_404(db, session_id)
    cap = captures.active(db, session_id)
    if cap is None:
        return None
    return capture_out(cap, db.get(SurveyPoint, cap.point_id))


@router.get("/api/sessions/{session_id}/captures/{capture_id}", response_model=CaptureOut)
def get_capture(session_id: str, capture_id: str, db: Session = Depends(get_db)):
    captures.expire_stale(db)
    cap = db.get(CaptureRequest, capture_id)
    if cap is None or cap.session_id != session_id:
        raise api_error(404, "capture_not_found", f"capture {capture_id} not found in this session")
    return capture_out(cap, db.get(SurveyPoint, cap.point_id))


@router.delete("/api/sessions/{session_id}/captures/{capture_id}", response_model=CaptureOut)
def cancel_capture(session_id: str, capture_id: str, db: Session = Depends(get_db)):
    cap = db.get(CaptureRequest, capture_id)
    if cap is None or cap.session_id != session_id:
        raise api_error(404, "capture_not_found", f"capture {capture_id} not found in this session")
    if cap.status == "pending":
        cap.status = "cancelled"
        cap.resolved_at = utcnow()
        db.add(cap)
        db.commit()
        db.refresh(cap)
    return capture_out(cap, db.get(SurveyPoint, cap.point_id))


@router.get(
    "/api/device/pending-capture",
    response_model=CaptureOut,
    tags=["device"],
    responses={204: {"description": "Nothing is armed; the device should not send readings"}},
)
def device_pending_capture(db: Session = Depends(get_db)):
    """Polled by the handheld: which point (if any) is the laptop waiting on?"""
    cap = captures.active(db)
    if cap is None:
        return Response(status_code=204)
    return capture_out(cap, db.get(SurveyPoint, cap.point_id))
