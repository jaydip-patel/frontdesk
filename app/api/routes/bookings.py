from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import Business, Booking
from app.schemas.schemas import BookingRequest, BookingOut, AvailableSlot
from app.services import booking_service

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("/availability", response_model=list[AvailableSlot])
def get_availability(business_id: str = Query(...), date: str = Query(..., description="YYYY-MM-DD"), db: Session = Depends(get_db)):
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    slots = booking_service.list_available_slots(business, date)
    return [{"start": s["start"], "end": s["end"]} for s in slots]


@router.post("", response_model=BookingOut)
def book_slot(payload: BookingRequest, db: Session = Depends(get_db)):
    business = db.query(Business).filter(Business.id == payload.business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    try:
        booking = booking_service.create_booking(
            db=db,
            business=business,
            call_id=payload.call_id,
            requested_start=payload.requested_start,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            notes=payload.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return booking


@router.get("", response_model=list[BookingOut])
def list_bookings(business_id: str = Query(...), db: Session = Depends(get_db)):
    return db.query(Booking).filter(Booking.business_id == business_id).order_by(Booking.start_time).all()


@router.delete("/{booking_id}", response_model=BookingOut)
def cancel_booking(booking_id: str, db: Session = Depends(get_db)):
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    return booking_service.cancel_booking(db, booking)
