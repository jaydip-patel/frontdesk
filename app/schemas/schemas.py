from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


# ---------- Business ----------

class BusinessCreate(BaseModel):
    name: str
    twilio_number: str
    timezone: str = "UTC"
    greeting_script: Optional[str] = None
    escalation_phone: Optional[str] = None
    booking_slot_minutes: int = 30


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    twilio_number: str
    timezone: str
    greeting_script: str
    escalation_phone: Optional[str]
    booking_slot_minutes: int


# ---------- FAQ ----------

class FAQCreate(BaseModel):
    question: str
    answer: str


class FAQOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    question: str
    answer: str


class BusinessUpdate(BaseModel):
    name: Optional[str] = None
    timezone: Optional[str] = None
    greeting_script: Optional[str] = None
    escalation_phone: Optional[str] = None
    booking_slot_minutes: Optional[int] = None


# ---------- Call ----------

class CallMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    role: str
    content: str
    timestamp: datetime


class CallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    business_id: str
    caller_number: Optional[str]
    status: str
    intent: str
    summary: Optional[str]
    sentiment_score: Optional[float]
    duration_seconds: Optional[int]
    escalated: bool
    started_at: datetime
    ended_at: Optional[datetime]


class CallDetailOut(CallOut):
    transcript: str
    messages: List[CallMessageOut] = []


# ---------- Webhook payloads (from Twilio / Retell / VAPI) ----------

class VoiceWebhookEvent(BaseModel):
    """Normalized event shape our webhook handler produces internally,
    after translating whichever provider payload came in (Retell or VAPI)."""
    call_sid: str
    business_twilio_number: str
    caller_number: Optional[str] = None
    event_type: str          # "call_started" | "transcript_update" | "call_ended"
    transcript_chunk: Optional[str] = None
    speaker: Optional[str] = None   # "caller" | "agent"
    full_transcript: Optional[str] = None
    duration_seconds: Optional[int] = None


# ---------- Booking ----------

class BookingRequest(BaseModel):
    call_id: str
    business_id: str
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    requested_start: datetime
    notes: Optional[str] = None


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    business_id: str
    customer_name: Optional[str]
    customer_phone: Optional[str]
    start_time: datetime
    end_time: datetime
    status: str
    calendar_event_id: Optional[str]


class AvailabilityQuery(BaseModel):
    business_id: str
    date: str   # YYYY-MM-DD


class AvailableSlot(BaseModel):
    start: datetime
    end: datetime


# ---------- Escalation ----------

class EscalationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    call_id: str
    reason: str
    sms_sent: bool
    created_at: datetime


# ---------- Analytics ----------

class AnalyticsSummary(BaseModel):
    total_calls: int
    calls_resolved_by_ai: int
    calls_escalated: int
    bookings_made: int
    avg_call_duration_seconds: float
    avg_sentiment: Optional[float]
