from sqlmodel import Session

from ..models import SurveyPoint, SurveySession, utcnow


def create_point(db: Session, s: SurveySession, x: float, y: float, created_by: str, note: str | None = None) -> SurveyPoint:
    """Create a point with the next stable label (P01, P02, …). Labels are never reused,
    even after deletion, so 'P03' always means the same physical spot in a session."""
    label = f"P{s.next_point_seq:02d}"
    s.next_point_seq += 1
    s.updated_at = utcnow()
    p = SurveyPoint(session_id=s.id, label=label, x=x, y=y, created_by=created_by, note=note)
    db.add(s)
    db.add(p)
    return p
