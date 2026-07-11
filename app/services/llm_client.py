"""
Provider-agnostic LLM client. Swap ANTHROPIC / OPENAI / MOCK via .env without
touching any calling code (intent classification, FAQ answering, summaries).

MOCK mode (LLM_PROVIDER=mock) needs no API key and makes no network calls —
it uses keyword heuristics so the *real* call_service / escalation_service /
faq_service logic still runs end-to-end for a zero-cost demo.
"""
import json
import re
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

_NEGATIVE_WORDS = ["angry", "upset", "terrible", "worst", "furious", "unacceptable",
                    "frustrated", "ridiculous", "awful", "refund", "cancel my", "never again", "disgusted"]
_POSITIVE_WORDS = ["thanks", "thank you", "great", "awesome", "perfect", "appreciate", "wonderful"]
_BOOKING_WORDS = ["book", "appointment", "schedule", "reschedule", "availability", "slot", "come in"]
_COMPLAINT_WORDS = ["complain", "refund", "unacceptable", "terrible service", "manager", "furious", "angry"]
_MESSAGE_WORDS = ["leave a message", "take a message", "call me back", "have someone call"]


class LLMClient:
    def __init__(self):
        self.provider = settings.llm_provider

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
    async def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        """Return raw text completion. Retries on transient failures."""
        if self.provider == "mock":
            return self._mock_complete(system_prompt, user_prompt)
        if self.provider == "anthropic":
            return await self._anthropic_complete(system_prompt, user_prompt, max_tokens)
        return await self._openai_complete(system_prompt, user_prompt, max_tokens)

    async def _anthropic_complete(self, system_prompt: str, user_prompt: str, max_tokens: int) -> str:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": settings.llm_model,
                    "max_tokens": max_tokens,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return "".join(block.get("text", "") for block in data.get("content", []))

    async def _openai_complete(self, system_prompt: str, user_prompt: str, max_tokens: int) -> str:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "max_tokens": max_tokens,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    def _mock_complete(self, system_prompt: str, user_prompt: str) -> str:
        """Heuristic, zero-cost stand-in for the three prompt shapes this app sends."""
        if "intent classifier" in system_prompt.lower():
            return json.dumps(self._mock_classify_intent(user_prompt))
        if "sentiment analyzer" in system_prompt.lower():
            return json.dumps(self._mock_sentiment(user_prompt))
        if "AI phone receptionist" in system_prompt:
            return self._mock_faq_answer(system_prompt, user_prompt)
        if "Summarize this phone call" in system_prompt:
            return self._mock_summary(user_prompt)
        return "(mock LLM: no heuristic matched this prompt shape)"

    def _mock_classify_intent(self, transcript: str) -> dict:
        text = transcript.lower()
        if any(w in text for w in _COMPLAINT_WORDS):
            return {"intent": "complaint", "confidence": 0.85, "reasoning": "mock: complaint keywords detected"}
        if any(w in text for w in _BOOKING_WORDS):
            return {"intent": "booking", "confidence": 0.8, "reasoning": "mock: booking keywords detected"}
        if any(w in text for w in _MESSAGE_WORDS):
            return {"intent": "message", "confidence": 0.75, "reasoning": "mock: message-taking keywords detected"}
        if "?" in text or any(w in text for w in ["hour", "price", "cost", "location", "address", "open", "insurance", "parking"]):
            return {"intent": "faq", "confidence": 0.7, "reasoning": "mock: question-style phrasing detected"}
        return {"intent": "unknown", "confidence": 0.3, "reasoning": "mock: no strong signal"}

    def _mock_sentiment(self, transcript: str) -> dict:
        text = transcript.lower()
        neg_hits = sum(text.count(w) for w in _NEGATIVE_WORDS)
        pos_hits = sum(text.count(w) for w in _POSITIVE_WORDS)
        score = max(-1.0, min(1.0, (pos_hits - neg_hits * 1.5) / 4))
        return {"sentiment_score": round(score, 2), "is_negative_enough_to_escalate": score <= -0.4}

    def _mock_faq_answer(self, system_prompt: str, caller_question: str) -> str:
        # The FAQ block is embedded in system_prompt as "Q: ...\nA: ..." pairs.
        pairs = re.findall(r"Q: (.+?)\nA: (.+?)(?:\n|$)", system_prompt)
        question_words = set(re.findall(r"\w+", caller_question.lower()))
        best_answer, best_score = None, 0
        for q, a in pairs:
            overlap = len(question_words & set(re.findall(r"\w+", q.lower())))
            if overlap > best_score:
                best_score, best_answer = overlap, a
        if best_answer:
            return best_answer
        return "I don't have that on file, but I'll take a message and have someone call you back shortly."

    def _mock_summary(self, transcript: str) -> str:
        caller_lines = [l.split(":", 1)[1].strip() for l in transcript.splitlines() if l.strip().lower().startswith("caller:")]
        if not caller_lines:
            return "Caller reached the AI receptionist; no further detail captured."
        return f"Caller asked about: {caller_lines[0][:100]}. Handled by the AI receptionist."

    async def complete_json(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> dict:
        """Ask the model to respond with ONLY JSON, then parse it safely."""
        raw = await self.complete(system_prompt, user_prompt, max_tokens)
        cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            log.warning("LLM did not return valid JSON: %s", raw[:200])
            return {}


llm_client = LLMClient()
