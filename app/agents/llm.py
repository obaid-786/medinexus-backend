"""Groq LLM helper with a deterministic fallback so the app runs without a key."""
import logging

from ..config import settings

logger = logging.getLogger("medicare.llm")

try:
    from langchain_groq import ChatGroq
    from langchain_core.messages import HumanMessage, SystemMessage

    _LC_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    _LC_AVAILABLE = False

_llm = None


def get_llm():
    global _llm
    if _llm is not None:
        return _llm
    if not (_LC_AVAILABLE and settings.GROQ_API_KEY):
        return None
    try:
        _llm = ChatGroq(
            model=settings.GROQ_MODEL,
            api_key=settings.GROQ_API_KEY,
            temperature=0.2,
            max_tokens=512,
        )
    except Exception as exc:  # pragma: no cover
        logger.warning("Groq init failed: %s", exc)
        _llm = None
    return _llm


async def llm_complete(system: str, user: str, fallback: str) -> str:
    """Run a single-turn completion; return `fallback` on any failure."""
    llm = get_llm()
    if llm is None:
        return fallback
    try:
        result = await llm.ainvoke(
            [SystemMessage(content=system), HumanMessage(content=user)]
        )
        text = (result.content or "").strip()
        return text or fallback
    except Exception as exc:  # pragma: no cover
        logger.warning("Groq call failed: %s", exc)
        return fallback