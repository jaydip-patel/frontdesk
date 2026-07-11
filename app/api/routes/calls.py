from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import Call
from app.schemas.schemas import CallOut, CallDetailOut

router = APIRouter(prefix="/calls", tags=["calls"])


@router.get("", response_model=list[CallOut])
def list_calls(
    business_id: str = Query(...),
    status: str | None = None,
    intent: str | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(Call).filter(Call.business_id == business_id)
    if status:
        query = query.filter(Call.status == status)
    if intent:
        query = query.filter(Call.intent == intent)
    return query.order_by(Call.started_at.desc()).all()


@router.get("/{call_id}", response_model=CallDetailOut)
def get_call(call_id: str, db: Session = Depends(get_db)):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    return call
