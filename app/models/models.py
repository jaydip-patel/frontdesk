import uuid
import enum
from datetime import datetime

from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Enum, Integer, Boolean, Float
)
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.session import Base


def gen_uuid():
    return str(uuid.uuid4())


class CallStatus(str, enum.Enum):
    in_progress = "in_progress"
    completed = "completed"
    escalated = "escalated"
    failed = "failed"


class CallIntent(str, enum.Enum):
    faq = "faq"
    booking = "booking"
    complaint = "complaint"
    message = "message"
    unknown = "unknown"


class BookingStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    cancelled = "cancelled"


class Business(Base):
    """A client (clinic, salon, hotel, etc.) using the AI receptionist."""
    __tablename__ = "businesses"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False)
    twilio_number = Column(String, unique=True, nullable=False)
    timezone = Column(String, default="UTC")
    greeting_script = Column(Text, default="Thanks for calling! How can I help you today?")
    escalation_phone = Column(String, nullable=True)
    booking_slot_minutes = Column(Integer, default=30)
    created_at = Column(DateTime, default=datetime.utcnow)

    faqs = relationship("FAQ", back_populates="business", cascade="all, delete-orphan")
    calls = relationship("Call", back_populates="business", cascade="all, delete-orphan")
    bookings = relationship("Booking", back_populates="business", cascade="all, delete-orphan")


class FAQ(Base):
    """Business-specific knowledge used by the FAQ / RAG layer."""
    __tablename__ = "faqs"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    business_id = Column(UUID(as_uuid=False), ForeignKey("businesses.id"), nullable=False)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    business = relationship("Business", back_populates="faqs")


class Call(Base):
    """One inbound phone call and everything that happened on it."""
    __tablename__ = "calls"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    business_id = Column(UUID(as_uuid=False), ForeignKey("businesses.id"), nullable=False)
    twilio_call_sid = Column(String, unique=True, nullable=True)
    caller_number = Column(String, nullable=True)
    status = Column(Enum(CallStatus), default=CallStatus.in_progress)
    intent = Column(Enum(CallIntent), default=CallIntent.unknown)
    transcript = Column(Text, default="")
    summary = Column(Text, nullable=True)
    sentiment_score = Column(Float, nullable=True)   # -1 (negative) to 1 (positive)
    duration_seconds = Column(Integer, nullable=True)
    escalated = Column(Boolean, default=False)
    started_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    raw_metadata = Column(JSON, nullable=True)

    business = relationship("Business", back_populates="calls")
    booking = relationship("Booking", back_populates="call", uselist=False)
    messages = relationship("CallMessage", back_populates="call", cascade="all, delete-orphan")


class CallMessage(Base):
    """Individual turn in the conversation (for transcript viewer)."""
    __tablename__ = "call_messages"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    call_id = Column(UUID(as_uuid=False), ForeignKey("calls.id"), nullable=False)
    role = Column(String, nullable=False)   # "caller" | "agent"
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)

    call = relationship("Call", back_populates="messages")


class Booking(Base):
    """A confirmed or pending appointment created during a call."""
    __tablename__ = "bookings"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    business_id = Column(UUID(as_uuid=False), ForeignKey("businesses.id"), nullable=False)
    call_id = Column(UUID(as_uuid=False), ForeignKey("calls.id"), nullable=True)
    customer_name = Column(String, nullable=True)
    customer_phone = Column(String, nullable=True)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    status = Column(Enum(BookingStatus), default=BookingStatus.pending)
    calendar_event_id = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    business = relationship("Business", back_populates="bookings")
    call = relationship("Call", back_populates="booking")


class Escalation(Base):
    """Record every time a call was handed off to a human."""
    __tablename__ = "escalations"

    id = Column(UUID(as_uuid=False), primary_key=True, default=gen_uuid)
    call_id = Column(UUID(as_uuid=False), ForeignKey("calls.id"), nullable=False)
    reason = Column(String, nullable=False)   # "unresolved" | "negative_sentiment" | "explicit_request"
    sms_sent = Column(Boolean, default=False)
    notified_number = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
