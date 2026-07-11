from sqlalchemy.orm import Session

from app.models.models import Call, Business, Escalation, CallStatus
from app.services.voice_service import get_twilio_client
from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)


async def escalate_call(db: Session, call: Call, business: Business, reason: str) -> Escalation:
    """
    Marks the call escalated, notifies staff via SMS with a summary.
    reason: "unresolved" | "negative_sentiment" | "explicit_request"
    """
    target_number = business.escalation_phone or settings.escalation_phone_number
    sms_sent = False

    if target_number and settings.escalation_sms_enabled:
        sms_sent = _send_escalation_sms(target_number, business.name, call)

    escalation = Escalation(
        call_id=call.id,
        reason=reason,
        sms_sent=sms_sent,
        notified_number=target_number,
    )
    db.add(escalation)

    call.status = CallStatus.escalated
    call.escalated = True
    db.commit()
    db.refresh(escalation)

    log.info("Escalated call %s for business %s (reason=%s)", call.id, business.id, reason)
    return escalation


def _send_escalation_sms(to_number: str, business_name: str, call: Call) -> bool:
    body = (
        f"[FrontDesk AI] Escalation for {business_name}\n"
        f"Caller: {call.caller_number or 'unknown'}\n"
        f"Reason: needs human follow-up\n"
        f"Summary: {(call.summary or 'Call in progress, no summary yet')[:300]}"
    )
    if not settings.twilio_account_sid:
        log.info("[zero-cost demo] no Twilio configured — simulated SMS to %s:\n%s", to_number, body)
        return True
    try:
        client = get_twilio_client()
        client.messages.create(
            to=to_number,
            from_=settings.twilio_phone_number,
            body=body,
        )
        return True
    except Exception as e:
        log.error("Failed to send escalation SMS: %s", e)
        return False


def should_escalate(intent_result: dict, sentiment_result: dict, unresolved_turns: int) -> tuple[bool, str]:
    """Centralized escalation decision logic used by the webhook handler."""
    if sentiment_result.get("is_negative_enough_to_escalate"):
        return True, "negative_sentiment"
    if intent_result.get("intent") == "complaint" and intent_result.get("confidence", 0) > 0.6:
        return True, "explicit_request"
    if unresolved_turns >= 3:
        return True, "unresolved"
    return False, ""
