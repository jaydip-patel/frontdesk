# FrontDesk AI — Voice Receptionist & Booking Agent

Phases 1–4 implemented. Runs two ways:

- **Zero-cost demo** (default) — no API keys, no signups, no card. Uses mock LLM +
  mock calendar logic so you can see the full dashboard and call flow working.
- **Going live** — swap in real Anthropic/Twilio/Retell/Google keys later for actual
  phone calls. See the section near the bottom.

## What's included

| Phase | What it does | Key files |
|---|---|---|
| 1. FAQ + Message Taking | Twilio → voice provider → webhook → FAQ answers → transcript logging | `services/voice_service.py`, `services/faq_service.py`, `api/routes/webhooks.py` |
| 2. Booking & Calendar | Intent classification, calendar availability + booking | `services/intent_service.py`, `services/calendar_service.py`, `services/booking_service.py`, `api/routes/bookings.py` |
| 3. Escalation & Business Logic | Sentiment detection, human handoff, SMS summary, structured logging | `services/escalation_service.py`, `services/call_service.py` |
| 4. Dashboard | Live console: call log + transcript viewer, bookings, escalations, FAQ editor, agent config, business switcher | `app/static/` (served by FastAPI itself — no separate frontend build) |

## Zero-cost demo — quick start

```bash
cp .env.example .env      # already defaults to LLM_PROVIDER=mock, CALENDAR_PROVIDER=mock
docker-compose up --build
```

In a second terminal, once it's up, run the simulator — this drives fabricated calls
through the **real** `call_service` / `escalation_service` / `faq_service` /
`booking_service` code (just with mock LLM + mock calendar underneath), so what you see
in the dashboard reflects the actual app logic, not fake rows inserted directly into the DB:

```bash
docker-compose exec api python scripts/simulate_demo.py
```

Then open **http://localhost:8000**. You'll see a business ("Riverside Dental Studio")
already registered with FAQs and five simulated calls: an FAQ answer, a booking that
becomes a real appointment, a complaint that triggers an escalation (with a simulated
SMS logged to the terminal instead of actually sent), a message-taking call, and a
multi-question FAQ call. Re-run the script anytime to add another batch.

You can also register more businesses and add FAQs by hand from the **Businesses** and
**FAQ knowledge** tabs — everything works without any key as long as `LLM_PROVIDER=mock`
and `CALENDAR_PROVIDER=mock` stay set in `.env`.

### How the mock mode works
- `services/llm_client.py` — when `LLM_PROVIDER=mock`, intent classification and sentiment
  use keyword heuristics, and FAQ answers are matched by word-overlap against your FAQ list,
  instead of calling Anthropic/OpenAI.
- `services/calendar_service.py` — when `CALENDAR_PROVIDER=mock`, availability is generated
  in-memory from business hours, and `booking_service.py` checks your own `bookings` table
  for conflicts (no Google Calendar involved).
- `services/voice_service.py` / `escalation_service.py` — with no Twilio/Retell/VAPI key set,
  any call that would go out over the wire is skipped and logged instead (you'll see
  `[zero-cost demo] ...` lines in the `docker-compose` logs).

## Using the dashboard

**The dashboard is at `http://localhost:8000`** — it's a plain HTML/JS console served
directly by FastAPI (see `app/static/`), so there's no separate frontend process to run
or build.

- pick or create a business from the top-right selector
- **Overview** — call volume, AI resolution rate, escalations, bookings at a glance
- **Call log** — filter by status/intent, click any row to open the transcript drawer
- **Bookings** — see and cancel appointments the agent made
- **Escalations** — every handoff to a human, with SMS-sent status
- **FAQ knowledge** — add/delete the Q&A pairs the agent answers from
- **Agent config** — edit greeting script, timezone, escalation phone, booking slot length
- **Businesses** — register additional businesses without touching curl

Interactive API docs are at `http://localhost:8000/docs`.

## Going live (real phone calls)

Everything above works with zero keys. To actually receive and handle real calls,
set these in `.env` and switch the two mock flags off:

```
LLM_PROVIDER=anthropic          # or openai
ANTHROPIC_API_KEY=...
CALENDAR_PROVIDER=google
GOOGLE_CALENDAR_CREDENTIALS_JSON=./secrets/google_service_account.json
TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
TWILIO_PHONE_NUMBER=...
RETELL_API_KEY=...              # or VAPI_API_KEY / VAPI_ASSISTANT_ID, with VOICE_PROVIDER=vapi
RETELL_AGENT_ID=...
```

You'll need accounts with:
- **Anthropic** (or OpenAI) — for intent classification, FAQ answers, and summaries
- **Twilio** — buy a phone number, grab Account SID + Auth Token
- **Retell AI** (recommended) or **VAPI** — create a voice agent, grab API key + agent/assistant ID
- **Google Cloud** — a service account with Calendar API enabled, shared on the target calendar

Register a real business (or edit the demo one from the **Agent config** tab) with your
real Twilio number:

```bash
curl -X POST http://localhost:8000/businesses \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Sunrise Dental Clinic",
    "twilio_number": "+15550001234",
    "timezone": "America/New_York",
    "booking_slot_minutes": 30
  }'
```

### Point Twilio + your voice provider at this API

1. In the Twilio console, set the number's **Voice webhook** to:
   `https://your-domain.com/webhooks/twilio/voice`
2. In Retell AI / VAPI, set the **agent's webhook / server URL** to:
   `https://your-domain.com/webhooks/voice`

Locally, use `ngrok http 8000` to get a public URL, then set `ALLOWED_ORIGINS` in `.env`
to that ngrok URL and restart `docker-compose up --build`.

### How a call flows through the code

1. Caller dials the Twilio number → Twilio hits `POST /webhooks/twilio/voice`
2. That returns TwiML that connects the call into Retell/VAPI's voice pipeline (STT → LLM → TTS)
3. As the conversation happens, Retell/VAPI sends events to `POST /webhooks/voice`
4. `call_service.handle_transcript_update()`:
   - logs every turn to `call_messages`
   - classifies intent (`faq` / `booking` / `complaint` / `message`)
   - checks sentiment — escalates immediately if the caller sounds upset
   - if FAQ intent: answers from the business's FAQ list and pushes it back into the live call
5. When the call ends, `call_service.handle_call_ended()` generates a 1–2 sentence summary for the dashboard

Booking is handled as a **separate authenticated flow** (`POST /bookings`) triggered by
the voice provider's own function-calling — this keeps calendar writes idempotent and
out of the webhook's hot path (see `services/booking_service.py` for the double-booking guard).

## Editing agent behavior without redeploying

Everything a business owner would want to tweak day-to-day is in the dashboard's
**Agent config** and **FAQ knowledge** tabs — both write straight to the database via
`PATCH /businesses/{id}` and `POST/DELETE /businesses/{id}/faqs/...`, so changes take
effect on the very next call with no restart needed.

## Health check

`GET /health` returns a simple status payload — useful for confirming the API is up
before you start clicking through the dashboard.
