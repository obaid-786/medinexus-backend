"""Doctor queue, audit logging and doctor directory."""
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, Doctor, LabReport, Patient
from ..schemas import ViewPatientRequest

router = APIRouter(prefix="/api", tags=["doctors"])


@router.get("/doctors")
def list_doctors(db: Session = Depends(get_db)) -> List[dict]:
    rows = db.query(Doctor).order_by(Doctor.id).all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "specialty": d.specialty,
            "current_queue_count": d.current_queue_count,
        }
        for d in rows
    ]


@router.get("/doctor/queue/{doctor_id}")
def doctor_queue(doctor_id: int, db: Session = Depends(get_db)) -> List[dict]:
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")

    reports = (
        db.query(LabReport)
        .filter(LabReport.doctor_id == doctor_id, LabReport.status == "Sent to Doctor")
        .order_by(LabReport.created_at)
        .all()
    )

    grouped: dict = {}
    for report in reports:
        entry = grouped.setdefault(
            report.patient_id,
            {
                "patient_id": report.patient_id,
                "patient_name": "Unknown",
                "age": None,
                "gender": None,
                "reports": [],
                "queued_at": report.created_at.isoformat() if report.created_at else None,
            },
        )
        patient = db.get(Patient, report.patient_id)
        if patient:
            entry["patient_name"] = patient.name
            entry["age"] = patient.age
            entry["gender"] = patient.gender
        entry["reports"].append(
            {
                "id": report.id,
                "pdf_url": report.pdf_url,
                "status": report.status,
            }
        )

    return list(grouped.values())


@router.post("/doctor/view-patient")
def view_patient(payload: ViewPatientRequest, db: Session = Depends(get_db)):
    log = AuditLog(
        doctor_id=payload.doctor_id,
        patient_id=payload.patient_id,
        action=f"Doctor {payload.doctor_id} opened the record for patient {payload.patient_id}",
        ip_address=payload.ip_address or "127.0.0.1",
        timestamp=datetime.now(timezone.utc),
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return {
        "id": log.id,
        "doctor_id": log.doctor_id,
        "patient_id": log.patient_id,
        "action": log.action,
        "ip_address": log.ip_address,
        "timestamp": log.timestamp.isoformat(),
    }


@router.post("/doctor/close-queue/{doctor_id}")
def close_queue(doctor_id: int, db: Session = Depends(get_db)):
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")

    reports = (
        db.query(LabReport)
        .filter(LabReport.doctor_id == doctor_id, LabReport.status == "Sent to Doctor")
        .all()
    )
    for report in reports:
        report.status = "Reviewed"

    cleared = len(reports)
    doctor.current_queue_count = 0
    db.commit()
    return {"doctor_id": doctor_id, "cleared_reports": cleared, "queue_count": 0}


@router.get("/audit-logs/{doctor_id}")
def audit_logs(doctor_id: int, db: Session = Depends(get_db)) -> List[dict]:
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.doctor_id == doctor_id)
        .order_by(AuditLog.timestamp.desc())
        .limit(200)
        .all()
    )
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