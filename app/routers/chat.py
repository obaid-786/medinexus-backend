"""WebSocket chat (patient) and handoff listener (employee)."""
import json
import logging
from typing import Dict, List

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..agents.graph import medicare_graph
from ..database import SessionLocal
from ..models import Patient
from ..utils.handoff_store import handoff_store
from ..utils.ws_manager import manager

logger = logging.getLogger("medicare.chat")

router = APIRouter(tags=["chat"])

# Per-patient rolling transcript (in-memory; swap for Redis for multi-worker deploys)
_transcripts: Dict[int, List[dict]] = {}


def _build_state(patient_id: int, message: str, transcript: List[dict]) -> dict:
    db = SessionLocal()
    try:
        patient = db.get(Patient, patient_id)
        name = patient.name if patient else "Unknown"
        age = patient.age if patient else 30
        gender = patient.gender if patient else "Other"
    finally:
        db.close()

    return {
        "patient_id": patient_id,
        "patient_name": name,
        "age": age,
        "gender": gender,
        "message": message,
        "chat_history": transcript[-12:],
        "transcript": transcript[-30:],
        "handoff_required": False,
    }


def _persist_diagnosis(patient_id: int, disease: str) -> None:
    """Append the predicted diagnosis to the encrypted history column."""
    import json as _json
    from datetime import date

    db = SessionLocal()
    try:
        patient = db.get(Patient, patient_id)
        if not patient:
            return
        try:
            history = _json.loads(patient.encrypted_diagnosis_history or "[]")
        except Exception:
            history = []
        history.append({"disease": disease, "date": date.today().isoformat()})
        patient.encrypted_diagnosis_history = _json.dumps(history[-20:])
        db.commit()
    except Exception as exc:  # pragma: no cover
        logger.warning("Failed to persist diagnosis: %s", exc)
    finally:
        db.close()


@router.websocket("/ws/chat/{patient_id}")
async def chat_websocket(websocket: WebSocket, patient_id: int):
    await manager.connect_patient(websocket, patient_id)
    transcript = _transcripts.setdefault(patient_id, [])

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON payload"})
                continue

            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            message = (data.get("message") or "").strip()
            if not message:
                continue

            transcript.append({"role": "user", "content": message})
            state = _build_state(patient_id, message, transcript)

            try:
                result = await medicare_graph.ainvoke(state)
                reply = result.get("response") or "I'm sorry, I couldn't process that."
                handoff_required = bool(result.get("handoff_required"))
                route = result.get("route", "diagnostic")
                disease = result.get("predicted_disease")
                if disease and route == "diagnostic":
                    _persist_diagnosis(patient_id, disease)
            except Exception as exc:  # pragma: no cover
                logger.exception("Agent graph failed: %s", exc)
                reply = "I hit a technical issue. Please try again or ask for a human agent."
                handoff_required = False
                route = "error"

            transcript.append({"role": "assistant", "content": reply})
            _transcripts[patient_id] = transcript[-50:]

            await websocket.send_json(
                {
                    "type": "message",
                    "message": reply,
                    "route": route,
                    "handoff_required": handoff_required,
                    "transcript": _transcripts[patient_id],
                }
            )
    except WebSocketDisconnect:
        manager.disconnect_patient(websocket, patient_id)
    except Exception as exc:  # pragma: no cover
        logger.warning("Chat socket closed: %s", exc)
        manager.disconnect_patient(websocket, patient_id)


@router.websocket("/ws/employee")
async def employee_websocket(websocket: WebSocket):
    await manager.connect_employee(websocket)
    try:
        # Replay recent handoffs so the panel is not empty after a refresh
        await websocket.send_json(
            {"type": "init", "handoffs": handoff_store.recent(25)}
        )
        while True:
            await websocket.receive_text()  # keepalive / client pings
    except WebSocketDisconnect:
        manager.disconnect_employee(websocket)
    except Exception:  # pragma: no cover
        manager.disconnect_employee(websocket)