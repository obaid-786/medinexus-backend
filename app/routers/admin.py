"""Admin panel endpoints."""
from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog
from ..utils.handoff_store import handoff_store

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/audit-logs")
def all_audit_logs(db: Session = Depends(get_db)) -> List[dict]:
    rows = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(500).all()
    return [
        {
            "id": r.id,
            "doctor_id": r.doctor_id,
            "patient_id": r.patient_id,
            "action": r.action,
            "ip_address": r.ip_address,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        }
        for r in rows
    ]


@router.get("/handoffs")
def recent_handoffs() -> List[dict]:
    return handoff_store.recent(25)