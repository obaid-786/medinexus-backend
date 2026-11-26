"""LangGraph agent nodes: router, diagnostic, safety critic, recommendation,
lab, doctor assistant and handoff."""
import logging
from datetime import datetime, timezone

from .llm import llm_complete
from .memory import patient_memory
from .state import AgentState
from ..config import settings
from ..utils import rag
from ..utils.handoff_store import handoff_store
from ..utils.ws_manager import manager

logger = logging.getLogger("medicare.agents")

# ---------------------------------------------------------------------------
# Mock ML diagnostic model
# ---------------------------------------------------------------------------
DISEASE_RULES = [
    (["chest pain", "chest", "heart", "palpitation", "angina"], "Angina Pectoris", 0.72),
    (["breath", "wheez", "asthma"], "Asthma Exacerbation", 0.77),
    (["fever", "cough", "throat", "cold", "flu", "sneeze"], "Upper Respiratory Tract Infection", 0.81),
    (["headache", "migraine", "head ache"], "Migraine", 0.65),
    (["sugar", "thirst", "urination", "diabetes", "glucose"], "Type 2 Diabetes Mellitus", 0.58),
    (["stomach", "abdomen", "nausea", "vomit", "diarrh"], "Gastroenteritis", 0.55),
    (["rash", "skin", "itch"], "Allergic Dermatitis", 0.68),
]
DEFAULT_PREDICTION = ("Viral Syndrome", 0.52)

HIGH_RISK_DISEASES = {"Angina Pectoris", "Asthma Exacerbation"}

DANGEROUS_PATTERNS = [
    "increase your insulin",
    "double the dose",
    "double your dose",
    "stop taking your",
    "no need to see a doctor",
    "you definitely have",
    "ignore the pain",
    "self-medicate with",
    "antibiotics will cure",
    "it is safe to take",
    "don't need a doctor",
    "skip the hospital",
]


def _mock_predict(message: str, age: int, gender: str, conditions: list) -> tuple:
    """Deterministic mock classifier returning (disease, confidence)."""
    text = (message or "").lower()
    best = DEFAULT_PREDICTION
    best_hits = 0

    for keywords, disease, confidence in DISEASE_RULES:
        hits = sum(1 for kw in keywords if kw in text)
        if hits > best_hits:
            best_hits = hits
            best = (disease, confidence)

    disease, confidence = best

    # Chronic condition interaction (memory-aware risk boost)
    if disease == "Asthma Exacerbation" and "asthma" in conditions:
        confidence = 0.88
    if disease == "Type 2 Diabetes Mellitus" and "diabetes" in conditions:
        confidence = 0.74
    if disease == "Angina Pectoris" and "hypertension" in conditions:
        confidence = 0.79

    # Age-based adjustment
    if age >= 65 and disease in ("Angina Pectoris", "Type 2 Diabetes Mellitus"):
        confidence = min(0.95, confidence + 0.06)
    if age <= 12 and disease == "Upper Respiratory Tract Infection":
        confidence = min(0.95, confidence + 0.05)

    return disease, round(confidence, 2)


def _keyword_route(message: str) -> str:
    text = (message or "").lower()
    if any(k in text for k in ["human", "agent", "talk to someone", "real person", "emergency"]):
        return "handoff"
    if any(k in text for k in ["lab test", "lab report", "blood test", "blood work", "urine test", "cbc", "hba1c"]):
        return "lab"
    if any(k in text for k in ["my history", "patient history", "queue", "prescription", "summary", "summarise", "summarize"]):
        return "doctor_assistant"
    return "diagnostic"


# ---------------------------------------------------------------------------
# 1. Router
# ---------------------------------------------------------------------------
async def router_node(state: AgentState) -> dict:
    route = _keyword_route(state.get("message", ""))
    logger.info("Router -> %s", route)
    return {"route": route}


def route_selector(state: AgentState) -> str:
    return state.get("route", "diagnostic")


# ---------------------------------------------------------------------------
# 2. Diagnostic agent
# ---------------------------------------------------------------------------
async def diagnostic_node(state: AgentState) -> dict:
    patient_id = int(state.get("patient_id", 0))
    message = state.get("message", "")

    # Long-term memory: learn any new chronic condition mentioned by the patient
    patient_memory.detect_and_store(patient_id, message)
    conditions = patient_memory.get_conditions(patient_id)

    disease, confidence = _mock_predict(
        message, int(state.get("age", 30)), state.get("gender", "Other"), conditions
    )

    handoff_required = confidence < 0.60

    response = (
        f"Thanks for sharing that. Based on your symptoms, this could be related to "
        f"**{disease}**. I'd recommend a clinician review to confirm the diagnosis and "
        f"discuss next steps."
    )
    if handoff_required:
        response += (
            " Because your symptoms need a closer look, I'm connecting you with a care "
            "specialist now."
        )

    # NOTE: confidence is intentionally never surfaced to the patient.
    return {
        "predicted_disease": disease,
        "confidence": confidence,
        "chronic_conditions": conditions,
        "handoff_required": handoff_required,
        "handoff_reason": (
            "Low diagnostic confidence — clinician review required."
            if handoff_required
            else state.get("handoff_reason", "")
        ),
        "response": response,
    }


# ---------------------------------------------------------------------------
# 3. Safety Critic agent
# ---------------------------------------------------------------------------
async def safety_critic_node(state: AgentState) -> dict:
    response_text = (state.get("response") or "").lower()
    disease = state.get("predicted_disease", "")

    reason = ""
    for pattern in DANGEROUS_PATTERNS:
        if pattern in response_text:
            reason = f"Safety Critic flagged dangerous phrasing: '{pattern}'."
            break

    if not reason and disease in HIGH_RISK_DISEASES:
        reason = f"Safety Critic escalated high-risk presentation: {disease}."

    # Optional LLM review when Groq is configured
    if not reason and settings.GROQ_API_KEY:
        verdict = await llm_complete(
            system=(
                "You are a medical safety critic. Reply with exactly 'SAFE' or "
                "'UNSAFE: <short reason>'. Flag any dangerous medical advice."
            ),
            user=f"Disease: {disease}\nAssistant reply: {state.get('response', '')}",
            fallback="SAFE",
        )
        if verdict.upper().startswith("UNSAFE"):
            reason = verdict.strip()

    if reason:
        logger.warning("Safety override: %s", reason)
        return {
            "safety_override": True,
            "handoff_required": True,
            "handoff_reason": reason,
            "response": (
                "I want to make sure you receive safe, personalised care, so I'm escalating "
                "this conversation to a human clinician right away."
            ),
        }

    return {"safety_override": False}


def safety_selector(state: AgentState) -> str:
    return "handoff" if state.get("handoff_required") else "recommendation"


# ---------------------------------------------------------------------------
# 4. Recommendation agent (RAG)
# ---------------------------------------------------------------------------
async def recommendation_node(state: AgentState) -> dict:
    disease = state.get("predicted_disease", "Viral Syndrome")
    age = state.get("age", 30)
    gender = state.get("gender", "Other")

    query = f"{disease} {age} year old {gender} clinical guideline management"
    docs = rag.retrieve(query, k=3)
    specialty = rag.specialty_for(disease)

    recommendation = (
        f"Suggested specialist: **{specialty}**. "
        f"Please book a consultation with a {specialty} specialist for a full assessment."
    )

    fallback_response = (
        f"{state.get('response', '')}\n\n"
        f"{recommendation}\n\n"
        f"Relevant guideline excerpt: {docs[0] if docs else 'No guideline found.'}"
    )

    llm_text = await llm_complete(
        system=(
            "You are a careful medical recommendation assistant. Use ONLY the provided "
            "guideline excerpts. Never reveal confidence scores, never prescribe specific "
            "dosages, and keep the answer under 120 words."
        ),
        user=(
            f"Patient: {age}y {gender}. Predicted condition: {disease}.\n"
            f"Guidelines:\n" + "\n".join(f"- {d}" for d in docs)
        ),
        fallback=fallback_response,
    )

    return {
        "rag_context": docs,
        "doctor_recommendation": recommendation,
        "response": llm_text,
    }


# ---------------------------------------------------------------------------
# 5. Lab agent
# ---------------------------------------------------------------------------
async def lab_node(state: AgentState) -> dict:
    docs = rag.retrieve(state.get("message", "") + " laboratory test", k=2)
    fallback = (
        "Here's what I can share about lab testing:\n\n"
        + "\n".join(f"• {d}" for d in docs)
        + "\n\nYour uploaded reports appear in the Lab Reports section, where you can "
          "send them to a doctor for review."
    )
    answer = await llm_complete(
        system=(
            "You are a lab information assistant. Explain lab tests in plain language, "
            "never interpret a specific patient's result, never give dosages, max 100 words."
        ),
        user=f"Question: {state.get('message', '')}\nContext:\n" + "\n".join(docs),
        fallback=fallback,
    )
    return {"response": answer}


# ---------------------------------------------------------------------------
# 6. Doctor Assistant agent
# ---------------------------------------------------------------------------
async def doctor_assistant_node(state: AgentState) -> dict:
    from ..database import SessionLocal
    from ..models import LabReport, Patient, Vitals

    db = SessionLocal()
    try:
        patient = db.get(Patient, int(state.get("patient_id", 0)))
        if patient is None:
            return {"response": "I could not locate that patient record."}

        vitals = (
            db.query(Vitals)
            .filter(Vitals.patient_id == patient.id)
            .order_by(Vitals.date.desc())
            .limit(5)
            .all()
        )
        reports = (
            db.query(LabReport)
            .filter(LabReport.patient_id == patient.id)
            .order_by(LabReport.created_at.desc())
            .all()
        )

        abnormal = []
        for v in vitals:
            try:
                systolic = int((v.blood_pressure or "0/0").split("/")[0])
            except (ValueError, IndexError):
                systolic = 0
            if systolic >= 140:
                abnormal.append(f"Elevated systolic BP ({v.blood_pressure}) on {v.date}")
            if v.heart_rate and v.heart_rate > 100:
                abnormal.append(f"Tachycardia ({v.heart_rate} bpm) on {v.date}")
            if v.sugar_level and v.sugar_level > 140:
                abnormal.append(f"High blood sugar ({v.sugar_level} mg/dL) on {v.date}")

        pending_reports = [r for r in reports if r.status != "Reviewed"]

        summary = (
            f"Patient: {patient.name}, {patient.age}y {patient.gender}.\n"
            f"Active lab reports awaiting review: {len(pending_reports)}.\n"
            f"Recent vitals captured: {len(vitals)} entries.\n"
            f"Abnormal findings: {len(abnormal)}.\n"
            + ("\n".join(f"• {a}" for a in abnormal) if abnormal else "• None detected.")
        )
    finally:
        db.close()

    answer = await llm_complete(
        system=(
            "You are a doctor's assistant. Summarise the patient for a busy clinician "
            "in under 120 words. Highlight abnormal findings first."
        ),
        user=summary,
        fallback=summary,
    )
    return {"response": answer}


# ---------------------------------------------------------------------------
# 7. Handoff agent
# ---------------------------------------------------------------------------
async def handoff_node(state: AgentState) -> dict:
    payload = {
        "type": "handoff",
        "patient_id": state.get("patient_id"),
        "patient_name": state.get("patient_name", "Unknown"),
        "reason": state.get("handoff_reason") or "Patient requested a human agent.",
        "route": state.get("route", "handoff"),
        "predicted_disease": state.get("predicted_disease", ""),
        "transcript": state.get("transcript", []),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    handoff_store.add(payload)
    await manager.broadcast_employee(payload)
    logger.info("Handoff broadcast for patient %s", payload["patient_id"])

    return {
        "handoff_required": True,
        "response": (
            "I've escalated your case to a human care specialist — they have your chat "
            "transcript and will join shortly. If you are experiencing severe symptoms "
            "(chest pain, difficulty breathing, fainting), please call emergency services "
            "immediately."
        ),
    }