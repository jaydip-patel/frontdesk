"""
Abstracts the voice pipeline (STT -> LLM -> TTS) so the rest of the app
doesn't care whether Retell AI or VAPI is configured. Both providers work the
same way for our purposes: Twilio forwards the call to them, they run the
voice loop, and they POST webhook events back to our /webhooks/voice endpoint.
"""
import httpx
from twilio.rest import Client as TwilioClient

from app.core.config import settings
from app.core.logging import get_logger
from app.schemas.schemas import VoiceWebhookEvent

log = get_logger(__name__)


def get_twilio_client() -> TwilioClient:
    return TwilioClient(settings.twilio_account_sid, settings.twilio_auth_token)


async def configure_business_number(twilio_number: str, webhook_url: str) -> None:
    """Point a Twilio number's voice webhook at our voice provider (one-time setup per business)."""
    if not settings.twilio_account_sid:
        log.info("[zero-cost demo] Twilio not configured — skipping number webhook setup for %s", twilio_number)
        return
    client = get_twilio_client()
    numbers = client.incoming_phone_numbers.list(phone_number=twilio_number)
    if not numbers:
        raise ValueError(f"Twilio number {twilio_number} not found on this account")
    numbers[0].update(voice_url=webhook_url, voice_method="POST")
    log.info("Configured Twilio number %s -> %s", twilio_number, webhook_url)


def normalize_webhook_payload(provider: str, raw_payload: dict) -> VoiceWebhookEvent:
    """Translate whatever shape Retell/VAPI sends into our internal VoiceWebhookEvent."""
    if provider == "retell":
        return _normalize_retell(raw_payload)
    return _normalize_vapi(raw_payload)


def _normalize_retell(payload: dict) -> VoiceWebhookEvent:
    event = payload.get("event", "unknown")
    call = payload.get("call", {})
    event_map = {
        "call_started": "call_started",
        "update": "transcript_update",
        "call_ended": "call_ended",
    }
    return VoiceWebhookEvent(
        call_sid=call.get("call_id", ""),
        business_twilio_number=call.get("to_number", ""),
        caller_number=call.get("from_number"),
        event_type=event_map.get(event, "transcript_update"),
        transcript_chunk=(payload.get("transcript") or [{}])[-1].get("content") if payload.get("transcript") else None,
        speaker=(payload.get("transcript") or [{}])[-1].get("role") if payload.get("transcript") else None,
        full_transcript=_flatten_retell_transcript(payload.get("transcript", [])),
        duration_seconds=call.get("duration_seconds"),
    )


def _flatten_retell_transcript(turns: list) -> str:
    return "\n".join(f"{t.get('role', '?')}: {t.get('content', '')}" for t in turns)


def _normalize_vapi(payload: dict) -> VoiceWebhookEvent:
    message = payload.get("message", {})
    call = message.get("call", {})
    type_map = {
        "status-update": "call_started",
        "transcript": "transcript_update",
        "end-of-call-report": "call_ended",
    }
    return VoiceWebhookEvent(
        call_sid=call.get("id", ""),
        business_twilio_number=call.get("phoneNumber", {}).get("number", ""),
        caller_number=call.get("customer", {}).get("number"),
        event_type=type_map.get(message.get("type"), "transcript_update"),
        transcript_chunk=message.get("transcript"),
        speaker="caller" if message.get("role") == "user" else "agent",
        full_transcript=message.get("artifact", {}).get("transcript"),
        duration_seconds=message.get("durationSeconds"),
    )


async def push_agent_response(provider: str, call_sid: str, text: str) -> None:
    """Send our FAQ/booking answer back into the live call via the voice provider's API
    (used when we intercept the conversation for booking/FAQ logic instead of letting
    the provider's own LLM handle it end-to-end)."""
    key = settings.retell_api_key if provider == "retell" else settings.vapi_api_key
    if not key:
        log.info("[zero-cost demo] no %s key configured — agent would have said: %s", provider, text)
        return

    if provider == "retell":
        url = f"https://api.retellai.com/v2/calls/{call_sid}/inject"
        headers = {"Authorization": f"Bearer {settings.retell_api_key}"}
    else:
        url = f"https://api.vapi.ai/call/{call_sid}/say"
        headers = {"Authorization": f"Bearer {settings.vapi_api_key}"}

    async with httpx.AsyncClient(timeout=10) as client:
        try:
            await client.post(url, headers=headers, json={"text": text})
        except httpx.HTTPError as e:
            log.error("Failed to push agent response to %s call %s: %s", provider, call_sid, e)
