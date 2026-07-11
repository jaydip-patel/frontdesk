from app.services.llm_client import llm_client
from app.core.logging import get_logger

log = get_logger(__name__)

SYSTEM_PROMPT = """You are an intent classifier for a business phone receptionist AI.
Given a snippet of a live call transcript, classify the caller's primary intent.

Respond with ONLY a JSON object, no other text:
{
  "intent": "faq" | "booking" | "complaint" | "message" | "unknown",
  "confidence": 0.0-1.0,
  "reasoning": "one short sentence"
}

Guidelines:
- "booking": caller wants to schedule, reschedule, or cancel an appointment.
- "faq": caller is asking about hours, pricing, location, services, policies.
- "complaint": caller sounds frustrated, upset, or is reporting a problem.
- "message": caller wants to leave a message for someone specific.
- "unknown": unclear from the transcript so far.
"""


async def classify_intent(transcript_snippet: str) -> dict:
    """Returns {intent, confidence, reasoning}. Falls back to 'unknown' on failure."""
    result = await llm_client.complete_json(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=f"Transcript so far:\n---\n{transcript_snippet}\n---",
        max_tokens=200,
    )
    if not result or "intent" not in result:
        log.warning("Intent classification failed, defaulting to unknown")
        return {"intent": "unknown", "confidence": 0.0, "reasoning": "classification failed"}
    return result


SENTIMENT_SYSTEM_PROMPT = """You are a sentiment analyzer for live customer phone calls.
Respond with ONLY JSON: {"sentiment_score": -1.0 to 1.0, "is_negative_enough_to_escalate": true|false}
-1.0 = very upset/angry, 0 = neutral, 1.0 = very happy.
Escalate if sentiment_score <= -0.4."""


async def analyze_sentiment(transcript_snippet: str) -> dict:
    result = await llm_client.complete_json(
        system_prompt=SENTIMENT_SYSTEM_PROMPT,
        user_prompt=f"Transcript:\n---\n{transcript_snippet}\n---",
        max_tokens=100,
    )
    if not result:
        return {"sentiment_score": 0.0, "is_negative_enough_to_escalate": False}
    return result
