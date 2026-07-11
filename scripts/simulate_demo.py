"""
Zero-cost demo simulator.

Populates the dashboard with realistic data by running fabricated calls through
the SAME service functions a real webhook would call (call_service, escalation_service,
faq_service, booking_service) — just with LLM_PROVIDER=mock and CALENDAR_PROVIDER=mock
so nothing here touches Anthropic, OpenAI, Twilio, Retell/VAPI, or Google Calendar.

Run it with:
    docker-compose exec api python scripts/simulate_demo.py

Safe to run more than once — it reuses the demo business if it already exists,
and each run adds a fresh batch of calls so you can see the log grow.
"""
import asyncio
import sys
import os
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import Base, engine, SessionLocal
from app.models.models import Business, FAQ
from app.schemas.schemas import VoiceWebhookEvent
from app.services import call_service, booking_service
from app.core.config import settings
from app.core.logging import setup_logging, get_logger

setup_logging()
log = get_logger("simulate_demo")

DEMO_BUSINESS_NUMBER = "+15550001111"

DEMO_FAQS = [
    ("What are your hours?", "We're open Monday to Friday, 9am to 5pm, and closed on weekends."),
    ("Do you take walk-ins?", "We do take walk-ins, but booking ahead means a shorter wait."),
    ("Do you accept insurance?", "Yes, we accept most major dental insurance plans — bring your card to your visit."),
    ("Is there parking available?", "Yes, there's free parking right behind the building."),
]

# Each call is a list of (speaker, text) turns fed through the webhook handler,
# exactly like a real Retell/VAPI transcript_update event would.
DEMO_CALLS = [
    {
        "caller": "+15551230001",
        "turns": [
            ("caller", "Hi, what are your hours on Sundays?"),
            ("agent", "Let me check that for you."),
        ],
        "duration": 42,
    },
    {
        "caller": "+15551230002",
        "turns": [
            ("caller", "I'd like to book an appointment for a cleaning next week."),
            ("agent", "Sure, let me look at what's open."),
        ],
        "duration": 65,
        "book_after": True,
    },
    {
        "caller": "+15551230003",
        "turns": [
            ("caller", "This is the third time I've called about this and it's unacceptable, I want a refund."),
            ("agent", "I understand your frustration, let me get someone on the line."),
        ],
        "duration": 88,
    },
    {
        "caller": "+15551230004",
        "turns": [
            ("caller", "Can you have Dr. Patel call me back about my prescription?"),
            ("agent", "Of course, I'll pass that along."),
        ],
        "duration": 30,
    },
    {
        "caller": "+15551230005",
        "turns": [
            ("caller", "Do you accept insurance and is there parking nearby?"),
            ("agent", "Yes to both — here are the details."),
        ],
        "duration": 51,
    },
]


def ensure_demo_business(db) -> Business:
    business = db.query(Business).filter(Business.twilio_number == DEMO_BUSINESS_NUMBER).first()
    if business:
        log.info("Reusing existing demo business: %s (%s)", business.name, business.id)
        return business

    business = Business(
        name="Riverside Dental Studio",
        twilio_number=DEMO_BUSINESS_NUMBER,
        timezone="America/New_York",
        greeting_script="Thanks for calling Riverside Dental Studio! How can I help you today?",
        escalation_phone="+15559998888",
        booking_slot_minutes=30,
    )
    db.add(business)
    db.commit()
    db.refresh(business)
    log.info("Created demo business: %s (%s)", business.name, business.id)

    for question, answer in DEMO_FAQS:
        db.add(FAQ(business_id=business.id, question=question, answer=answer))
    db.commit()
    log.info("Seeded %d FAQ entries", len(DEMO_FAQS))
    return business


async def simulate_call(db, business: Business, call_def: dict, call_index: int):
    call_sid = f"mock-call-{call_index}-{int(datetime.utcnow().timestamp())}"
    event = VoiceWebhookEvent(
        call_sid=call_sid,
        business_twilio_number=business.twilio_number,
        caller_number=call_def["caller"],
        event_type="call_started",
    )
    call = call_service.get_or_create_call(db, business, event)

    for speaker, text in call_def["turns"]:
        turn_event = VoiceWebhookEvent(
            call_sid=call_sid,
            business_twilio_number=business.twilio_number,
            caller_number=call_def["caller"],
            event_type="transcript_update",
            transcript_chunk=text,
            speaker=speaker,
        )
        await call_service.handle_transcript_update(db, business, call, turn_event)

    full_transcript = "\n".join(f"{s}: {t}" for s, t in call_def["turns"])
    end_event = VoiceWebhookEvent(
        call_sid=call_sid,
        business_twilio_number=business.twilio_number,
        caller_number=call_def["caller"],
        event_type="call_ended",
        full_transcript=full_transcript,
        duration_seconds=call_def["duration"],
    )
    await call_service.handle_call_ended(db, call, end_event)
    log.info("Simulated call %s -> intent=%s status=%s", call_sid, call.intent.value, call.status.value)

    if call_def.get("book_after"):
        tomorrow = (datetime.utcnow() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        try:
            booking = booking_service.create_booking(
                db=db,
                business=business,
                call_id=call.id,
                requested_start=tomorrow,
                customer_name="Jordan Lee",
                customer_phone=call_def["caller"],
                notes="Routine cleaning, booked via AI receptionist demo call.",
            )
            log.info("Created demo booking %s at %s", booking.id, booking.start_time)
        except ValueError as e:
            log.warning("Could not create demo booking (%s) — probably already exists from a prior run", e)


async def main():
    if settings.llm_provider != "mock":
        log.warning(
            "LLM_PROVIDER is '%s', not 'mock' — this will try to call a real LLM API "
            "and may fail or cost money. Set LLM_PROVIDER=mock in .env for the zero-cost demo.",
            settings.llm_provider,
        )
    if settings.calendar_provider != "mock":
        log.warning(
            "CALENDAR_PROVIDER is '%s', not 'mock' — booking will try to call Google Calendar. "
            "Set CALENDAR_PROVIDER=mock in .env for the zero-cost demo.",
            settings.calendar_provider,
        )

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        business = ensure_demo_business(db)
        for i, call_def in enumerate(DEMO_CALLS):
            await simulate_call(db, business, call_def, i)
        print("\nDone. Open http://localhost:8000 and select "
              f"'{business.name}' to see the results.\n")
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
