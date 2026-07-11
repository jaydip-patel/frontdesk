from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import Business, FAQ
from app.schemas.schemas import BusinessCreate, BusinessOut, BusinessUpdate, FAQCreate, FAQOut
from app.services import voice_service
from app.core.config import settings

router = APIRouter(prefix="/businesses", tags=["businesses"])


@router.post("", response_model=BusinessOut)
async def create_business(payload: BusinessCreate, db: Session = Depends(get_db)):
    existing = db.query(Business).filter(Business.twilio_number == payload.twilio_number).first()
    if existing:
        raise HTTPException(status_code=400, detail="A business is already registered on this number")

    business = Business(**payload.model_dump(exclude_none=True))
    db.add(business)
    db.commit()
    db.refresh(business)

    # Point the Twilio number at our webhook so calls start flowing immediately
    webhook_url = f"{settings.allowed_origins.split(',')[0]}/webhooks/twilio/voice"
    try:
        await voice_service.configure_business_number(business.twilio_number, webhook_url)
    except Exception:
        pass  # non-fatal in dev; number can be configured manually in Twilio console

    return business


@router.get("", response_model=list[BusinessOut])
def list_businesses(db: Session = Depends(get_db)):
    return db.query(Business).all()


@router.get("/{business_id}", response_model=BusinessOut)
def get_business(business_id: str, db: Session = Depends(get_db)):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    return business


@router.patch("/{business_id}", response_model=BusinessOut)
def update_business(business_id: str, payload: BusinessUpdate, db: Session = Depends(get_db)):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(business, field, value)
    db.commit()
    db.refresh(business)
    return business


@router.post("/{business_id}/faqs", response_model=FAQOut)
def add_faq(business_id: str, payload: FAQCreate, db: Session = Depends(get_db)):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    faq = FAQ(business_id=business_id, **payload.model_dump())
    db.add(faq)
    db.commit()
    db.refresh(faq)
    return faq


@router.get("/{business_id}/faqs", response_model=list[FAQOut])
def list_faqs(business_id: str, db: Session = Depends(get_db)):
    return db.query(FAQ).filter(FAQ.business_id == business_id).all()


@router.delete("/{business_id}/faqs/{faq_id}")
def delete_faq(business_id: str, faq_id: str, db: Session = Depends(get_db)):
    faq = db.query(FAQ).filter(FAQ.id == faq_id, FAQ.business_id == business_id).first()
    if not faq:
        raise HTTPException(status_code=404, detail="FAQ not found")
    db.delete(faq)
    db.commit()
    return {"status": "deleted", "id": faq_id}
