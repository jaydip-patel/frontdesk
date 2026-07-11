from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import Call, Booking, Escalation, CallStatus
from app.schemas.schemas import AnalyticsSummary, EscalationOut

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/analytics", response_model=AnalyticsSummary)
def analytics_summary(business_id: str = Query(...), db: Session = Depends(get_db)):
    calls_q = db.query(Call).filter(Call.business_id == business_id)
    total_calls = calls_q.count()
    escalated = calls_q.filter(Call.status == CallStatus.escalated).count()
    resolved_by_ai = calls_q.filter(Call.status == CallStatus.completed).count()
    bookings_made = db.query(Booking).filter(Booking.business_id == business_id).count()

    avg_duration = calls_q.with_entities(func.avg(Call.duration_seconds)).scalar() or 0
    avg_sentiment = calls_q.with_entities(func.avg(Call.sentiment_score)).scalar()

    return AnalyticsSummary(
        total_calls=total_calls,
        calls_resolved_by_ai=resolved_by_ai,
        calls_escalated=escalated,
        bookings_made=bookings_made,
        avg_call_duration_seconds=float(avg_duration),
        avg_sentiment=float(avg_sentiment) if avg_sentiment is not None else None,
    )


@router.get("/escalations", response_model=list[EscalationOut])
def list_escalations(business_id: str = Query(...), db: Session = Depends(get_db)):
    return (
        db.query(Escalation)
        .join(Call, Call.id == Escalation.call_id)
        .filter(Call.business_id == business_id)
        .order_by(Escalation.created_at.desc())
        .all()
    )
