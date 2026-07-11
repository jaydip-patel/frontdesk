from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.models import Booking, BookingStatus, Business
from app.services import calendar_service
from app.core.logging import get_logger

log = get_logger(__name__)


def list_available_slots(business: Business, date: str) -> list[dict]:
    return calendar_service.get_available_slots(date, slot_minutes=business.booking_slot_minutes)


def create_booking(
    db: Session,
    business: Business,
    call_id: str | None,
    requested_start: datetime,
    customer_name: str | None,
    customer_phone: str | None,
    notes: str | None = None,
) -> Booking:
    """Checks the slot is free, writes it to the calendar, then persists the booking.
    Raises ValueError if the slot is no longer available (double-booking guard)."""
    end_time = requested_start + timedelta(minutes=business.booking_slot_minutes)

    same_day = requested_start.strftime("%Y-%m-%d")
    open_slots = calendar_service.get_available_slots(same_day, business.booking_slot_minutes)
    slot_is_free = any(s["start"] == requested_start for s in open_slots)
    if not slot_is_free:
        raise ValueError("Requested slot is no longer available")

    # Belt-and-suspenders check against our own DB — the source of truth when
    # CALENDAR_PROVIDER=mock (no external calendar to check busy blocks against),
    # and a safety net even when a real calendar is wired up.
    conflict = (
        db.query(Booking)
        .filter(
            Booking.business_id == business.id,
            Booking.status != BookingStatus.cancelled,
            Booking.start_time < end_time,
            Booking.end_time > requested_start,
        )
        .first()
    )
    if conflict:
        raise ValueError("Requested slot is no longer available")

    calendar_event_id = calendar_service.create_calendar_event(
        start=requested_start,
        end=end_time,
        summary=f"{business.name} appointment — {customer_name or 'Phone booking'}",
        description=f"Booked via FrontDesk AI. Phone: {customer_phone or 'n/a'}. Notes: {notes or ''}",
    )

    booking = Booking(
        business_id=business.id,
        call_id=call_id,
        customer_name=customer_name,
        customer_phone=customer_phone,
        start_time=requested_start,
        end_time=end_time,
        status=BookingStatus.confirmed,
        calendar_event_id=calendar_event_id,
        notes=notes,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    log.info("Booking confirmed for business=%s at %s", business.id, requested_start)
    return booking


def cancel_booking(db: Session, booking: Booking) -> Booking:
    if booking.calendar_event_id:
        calendar_service.cancel_calendar_event(booking.calendar_event_id)
    booking.status = BookingStatus.cancelled
    db.commit()
    db.refresh(booking)
    return booking
