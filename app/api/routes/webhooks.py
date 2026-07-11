from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import Business
from app.services import voice_service, call_service
from app.core.config import settings
from app.core.logging import get_logger

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
log = get_logger(__name__)


@router.post("/voice")
async def voice_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Single entrypoint for both Retell AI and VAPI webhook events.
    Configure this URL as the webhook target in your voice provider's dashboard:
      https://your-domain.com/webhooks/voice
    """
    raw_payload = await request.json()
    event = voice_service.normalize_webhook_payload(settings.voice_provider, raw_payload)

    business = db.query(Business).filter(Business.twilio_number == event.business_twilio_number).first()
    if not business:
        log.warning("Webhook for unknown business number: %s", event.business_twilio_number)
        raise HTTPException(status_code=404, detail="Business not registered for this number")

    call = call_service.get_or_create_call(db, business, event)

    if event.event_type == "transcript_update":
        await call_service.handle_transcript_update(db, business, call, event)
    elif event.event_type == "call_ended":
        await call_service.handle_call_ended(db, call, event)
    # "call_started" needs no extra handling beyond get_or_create_call above

    return {"status": "ok"}


@router.post("/twilio/voice")
async def twilio_voice_entrypoint(request: Request):
    """
    Twilio's own webhook (set on the phone number itself). Returns TwiML that
    forwards the call into the voice provider's SIP/stream endpoint. Exact TwiML
    depends on whether you're using Retell's <Dial> SIP trunk or VAPI's <Stream>.
    """
    form = await request.form()
    log.info("Incoming Twilio call from %s to %s", form.get("From"), form.get("To"))

    if settings.voice_provider == "retell":
        sip_uri = f"sip:{settings.retell_agent_id}@5t4n6j0wnrl.sip.livekit.cloud"
        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response><Dial><Sip>{sip_uri}</Sip></Dial></Response>"""
    else:
        stream_url = f"wss://api.vapi.ai/call/{settings.vapi_assistant_id}/stream"
        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response><Connect><Stream url="{stream_url}" /></Connect></Response>"""

    from fastapi.responses import Response
    return Response(content=twiml, media_type="application/xml")
