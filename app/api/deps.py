from fastapi import HTTPException, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import Business


def get_business_by_number(twilio_number: str, db: Session = Depends(get_db)) -> Business:
    business = db.query(Business).filter(Business.twilio_number == twilio_number).first()
    if not business:
        raise HTTPException(status_code=404, detail=f"No business configured for number {twilio_number}")
    return business


def get_business_or_404(business_id: str, db: Session) -> Business:
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    return business
