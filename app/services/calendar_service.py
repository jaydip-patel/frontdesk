"""
Phase 2: calendar integration.

Two providers:
- "google": real Google Calendar via a service account (needs Cloud setup + billing-free
  quota, but requires a Google account and a shared calendar).
- "mock": zero-cost, zero-setup in-memory business-hours generator. Used for local demos.
  Double-booking protection for "mock" happens in booking_service against our own DB,
  since there's no external calendar to check against.

Swap this module out for Calendly's API if a business prefers that instead —
booking_service only depends on the three functions below.
"""
from datetime import datetime, timedelta

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _get_calendar_service():
    # Imported lazily so the google-api packages aren't required at all in mock mode.
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    credentials = service_account.Credentials.from_service_account_file(
        settings.google_calendar_credentials_json, scopes=SCOPES
    )
    return build("calendar", "v3", credentials=credentials)


def get_available_slots(date: str, slot_minutes: int = 30, business_hours=(9, 17)) -> list[dict]:
    """Return open slots for a given YYYY-MM-DD date within business hours."""
    if settings.calendar_provider == "mock":
        return _mock_available_slots(date, slot_minutes, business_hours)
    return _google_available_slots(date, slot_minutes, business_hours)


def _mock_available_slots(date: str, slot_minutes: int, business_hours: tuple) -> list[dict]:
    day_start = datetime.fromisoformat(date).replace(hour=business_hours[0], minute=0, second=0, microsecond=0)
    day_end = datetime.fromisoformat(date).replace(hour=business_hours[1], minute=0, second=0, microsecond=0)
    slots = []
    cursor = day_start
    delta = timedelta(minutes=slot_minutes)
    while cursor + delta <= day_end:
        slots.append({"start": cursor, "end": cursor + delta})
        cursor += delta
    return slots


def _google_available_slots(date: str, slot_minutes: int, business_hours: tuple) -> list[dict]:
    service = _get_calendar_service()
    day_start = datetime.fromisoformat(date).replace(hour=business_hours[0], minute=0, second=0)
    day_end = datetime.fromisoformat(date).replace(hour=business_hours[1], minute=0, second=0)

    events_result = service.events().list(
        calendarId=settings.google_calendar_id,
        timeMin=day_start.isoformat() + "Z",
        timeMax=day_end.isoformat() + "Z",
        singleEvents=True,
        orderBy="startTime",
    ).execute()
    busy_blocks = [
        (datetime.fromisoformat(e["start"]["dateTime"]), datetime.fromisoformat(e["end"]["dateTime"]))
        for e in events_result.get("items", [])
        if "dateTime" in e.get("start", {})
    ]

    slots = []
    cursor = day_start
    delta = timedelta(minutes=slot_minutes)
    while cursor + delta <= day_end:
        slot_end = cursor + delta
        overlaps = any(cursor < b_end and slot_end > b_start for b_start, b_end in busy_blocks)
        if not overlaps:
            slots.append({"start": cursor, "end": slot_end})
        cursor = slot_end
    return slots


def create_calendar_event(start: datetime, end: datetime, summary: str, description: str = "") -> str:
    """Create the event and return its calendar_event_id."""
    if settings.calendar_provider == "mock":
        log.info("[mock calendar] would create event '%s' from %s to %s", summary, start, end)
        return f"mock-event-{start.strftime('%Y%m%dT%H%M')}"

    service = _get_calendar_service()
    event = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
    }
    created = service.events().insert(calendarId=settings.google_calendar_id, body=event).execute()
    return created["id"]


def cancel_calendar_event(calendar_event_id: str) -> None:
    if settings.calendar_provider == "mock":
        log.info("[mock calendar] would cancel event %s", calendar_event_id)
        return
    service = _get_calendar_service()
    service.events().delete(calendarId=settings.google_calendar_id, eventId=calendar_event_id).execute()
