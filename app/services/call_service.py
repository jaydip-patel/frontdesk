from datetime import datetime

from sqlalchemy.orm import Session

from app.models.models import Call, CallMessage, CallStatus, CallIntent, Business
from app.schemas.schemas import VoiceWebhookEvent
from app.services import intent_service, faq_service, escalation_service, voice_service
from app.services.llm_client import llm_client
from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

UNRESOLVED_TURN_THRESHOLD = 3


def get_or_create_call(db: Session, business: Business, event: VoiceWebhookEvent) -> Call:
    call = db.query(Call).filter(Call.twilio_call_sid == event.call_sid).first()
    if call:
        return call
    call = Call(
        business_id=business.id,
        twilio_call_sid=event.call_sid,
        caller_number=event.caller_number,
        status=CallStatus.in_progress,
        intent=CallIntent.unknown,
        started_at=datetime.utcnow(),
    )
    db.add(call)
    db.commit()
    db.refresh(call)
    return call


async def handle_transcript_update(db: Session, business: Business, call: Call, event: VoiceWebhookEvent) -> None:
    """Phase 1-3 core loop: log the turn, classify intent, decide FAQ vs escalate."""
    if event.transcript_chunk:
        msg = CallMessage(
            call_id=call.id,
            role=event.speaker or "caller",
            content=event.transcript_chunk,
        )
        db.add(msg)
        call.transcript = (call.transcript or "") + f"\n{event.speaker}: {event.transcript_chunk}"
        db.commit()

    if event.speaker != "caller" or not event.transcript_chunk:
        return  # only reason about new caller input

    # --- Intent classification ---
    intent_result = await intent_service.classify_intent(call.transcript)
    call.intent = CallIntent(intent_result.get("intent", "unknown"))
    db.commit()

    # --- Sentiment check (Phase 3) ---
    sentiment_result = await intent_service.analyze_sentiment(call.transcript)
    call.sentiment_score = sentiment_result.get("sentiment_score")
    db.commit()

    unresolved_turns = call.transcript.count("caller:")
    escalate, reason = escalation_service.should_escalate(intent_result, sentiment_result, unresolved_turns)
    if escalate:
        await escalation_service.escalate_call(db, call, business, reason)
        await voice_service.push_agent_response(
            settings.voice_provider, call.twilio_call_sid,
            "I'm connecting you with a team member who can help further right now.",
        )
        return

    # --- Route by intent ---
    if call.intent == CallIntent.faq:
        answer = await faq_service.answer_faq(db, business, event.transcript_chunk)
        await voice_service.push_agent_response(settings.voice_provider, call.twilio_call_sid, answer)
        db.add(CallMessage(call_id=call.id, role="agent", content=answer))
        db.commit()
    # booking intent is handled by the /bookings routes triggered from the provider's
    # function-calling config (see README) — this keeps calendar writes idempotent
    # and outside the webhook's hot path.


async def handle_call_ended(db: Session, call: Call, event: VoiceWebhookEvent) -> None:
    call.status = CallStatus.completed if not call.escalated else CallStatus.escalated
    call.ended_at = datetime.utcnow()
    call.duration_seconds = event.duration_seconds
    if event.full_transcript:
        call.transcript = event.full_transcript

    call.summary = await _summarize_call(call.transcript)
    db.commit()


async def _summarize_call(transcript: str) -> str:
    if not transcript.strip():
        return "No conversation recorded."
    system_prompt = (
        "Summarize this phone call transcript in 1-2 short sentences for a business "
        "owner reviewing their call log. Mention the caller's need and the outcome."
    )
    return await llm_client.complete(system_prompt, transcript, max_tokens=120)
