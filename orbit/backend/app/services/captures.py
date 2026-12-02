"""'Selected point awaiting measurement' state.

Flow: the laptop arms a capture for one point → the device asks which capture is
pending (or the laptop tells it) → the device POSTs readings quoting capture_id.
Only one capture can be pending at a time. Arming a new one cancels the old
one, so a late reading for the previous point is rejected (409) rather than
landing on the newly selected point.
"""

from datetime import timedelta

from sqlmodel import Session, select

from .. import config
from ..models import CaptureRequest, utcnow


def expire_stale(db: Session) -> None:
    now = utcnow()
    stale = db.exec(
        select(CaptureRequest).where(CaptureRequest.status == "pending", CaptureRequest.expires_at < now)
    ).all()
    for c in stale:
        c.status = "expired"
        c.resolved_at = now
        db.add(c)
    if stale:
        db.commit()


def cancel_pending(db: Session) -> None:
    now = utcnow()
    for c in db.exec(select(CaptureRequest).where(CaptureRequest.status == "pending")).all():
        c.status = "cancelled"
        c.resolved_at = now
        db.add(c)


def arm(db: Session, session_id: str, point_id: str) -> CaptureRequest:
    expire_stale(db)
    cancel_pending(db)
    now = utcnow()
    cap = CaptureRequest(
        session_id=session_id,
        point_id=point_id,
        created_at=now,
        expires_at=now + timedelta(seconds=config.CAPTURE_TTL_SECONDS),
    )
    db.add(cap)
    db.commit()
    db.refresh(cap)
    return cap


def active(db: Session, session_id: str | None = None) -> CaptureRequest | None:
    expire_stale(db)
    q = select(CaptureRequest).where(CaptureRequest.status == "pending")
    if session_id:
        q = q.where(CaptureRequest.session_id == session_id)
    return db.exec(q.order_by(CaptureRequest.created_at.desc())).first()
