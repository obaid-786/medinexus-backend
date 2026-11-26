"""Shared LangGraph state for the MediCare agent network."""
from typing import Dict, List, TypedDict


class AgentState(TypedDict, total=False):
    # Patient context
    patient_id: int
    patient_name: str
    age: int
    gender: str

    # Conversation
    message: str
    chat_history: List[Dict[str, str]]
    transcript: List[Dict[str, str]]

    # Routing / diagnostics
    route: str
    predicted_disease: str
    confidence: float
    chronic_conditions: List[str]

    # Safety
    handoff_required: bool
    handoff_reason: str
    safety_override: bool

    # Outputs
    response: str
    rag_context: List[str]
    doctor_recommendation: str