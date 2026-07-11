"""
Phase 1 FAQ layer.

Keeps this simple on purpose: for a single business the FAQ list is small
(dozens of entries), so we just stuff the whole list into the prompt as
context instead of standing up a vector DB. Swap in pgvector + embeddings
later (see ClauseIQ pattern) once a business has hundreds of FAQ entries.
"""
from sqlalchemy.orm import Session

from app.models.models import FAQ, Business
from app.services.llm_client import llm_client

SYSTEM_PROMPT_TEMPLATE = """You are the AI phone receptionist for {business_name}.
Answer the caller's question using ONLY the FAQ knowledge below. Be warm, brief,
and conversational — this will be spoken aloud, so avoid lists or markdown.
If the answer isn't in the FAQ knowledge, say you'll take a message and have
someone call them back. Never make up information not in the FAQ list.

FAQ knowledge for {business_name}:
{faq_block}
"""


def _build_faq_block(faqs: list[FAQ]) -> str:
    if not faqs:
        return "(No FAQ entries configured yet.)"
    return "\n".join(f"Q: {f.question}\nA: {f.answer}" for f in faqs)


async def answer_faq(db: Session, business: Business, caller_question: str) -> str:
    faqs = db.query(FAQ).filter(FAQ.business_id == business.id).all()
    system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
        business_name=business.name,
        faq_block=_build_faq_block(faqs),
    )
    return await llm_client.complete(system_prompt, caller_question, max_tokens=200)
