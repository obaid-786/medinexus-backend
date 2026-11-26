"""Lab report upload and routing."""
import os
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Doctor, LabReport, Patient
from ..schemas import SendToDoctorRequest

router = APIRouter(prefix="/api", tags=["labs"])


def _report_dict(r: LabReport) -> dict:
    return {
        "id": r.id,
        "patient_id": r.patient_id,
        "lab_worker_id": r.lab_worker_id,
        "doctor_id": r.doctor_id,
        "pdf_url": r.pdf_url,
        "status": r.status,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.post("/upload-lab-report")
async def upload_lab_report(
    patient_id: int = Form(...),
    lab_worker_id: Optional[int] = Form(1),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    safe_name = f"lab_{patient_id}_{uuid.uuid4().hex}.pdf"
    dest = settings.UPLOAD_DIR / safe_name
    contents = await file.read()
    with open(dest, "wb") as fh:
        fh.write(contents)

    report = LabReport(
        patient_id=patient_id,
        lab_worker_id=lab_worker_id,
        pdf_url=f"/uploads/{safe_name}",
        status="Pending",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return _report_dict(report)


@router.get("/lab-reports")
def all_lab_reports(db: Session = Depends(get_db)) -> List[dict]:
    rows = db.query(LabReport).order_by(LabReport.created_at.desc()).all()
    return [_report_dict(r) for r in rows]


@router.get("/lab-reports/{patient_id}")
def lab_reports_for_patient(patient_id: int, db: Session = Depends(get_db)) -> List[dict]:
    rows = (
        db.query(LabReport)
        .filter(LabReport.patient_id == patient_id)
        .order_by(LabReport.created_at.desc())
        .all()
    )
    return [_report_dict(r) for r in rows]


@router.post("/send-to-doctor")
def send_to_doctor(payload: SendToDoctorRequest, db: Session = Depends(get_db)):
    report = db.get(LabReport, payload.report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Lab report not found")
    doctor = db.get(Doctor, payload.doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")
    if report.status == "Sent to Doctor" and report.doctor_id == doctor.id:
        return _report_dict(report)

    report.doctor_id = doctor.id
    report.status = "Sent to Doctor"
    doctor.current_queue_count = (doctor.current_queue_count or 0) + 1
    db.commit()
    db.refresh(report)
    return _report_dict(report)