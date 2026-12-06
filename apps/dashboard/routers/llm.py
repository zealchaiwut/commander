"""LLM session slot visibility (issue #2486).

Routes:
  GET /api/llm/slots
"""
from fastapi import APIRouter

router = APIRouter(tags=["llm"])


@router.get("/api/llm/slots")
def get_llm_slots():
    """Provider, ICA concurrency cap, live slot holders and waiter count."""
    from services.sprint_manager import llm_slots
    return llm_slots.snapshot()
