"""Patient registration, listing and vitals."""
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Patient, Vitals
from ..schemas import RegisterPatientRequest

router = APIRouter(prefix="/api", tags=["patients"])


def _patient_dict(p: Patient) -> dict:
    try:
        history = json.loads(p.encrypted_diagnosis_history or "[]")
    except (json.JSONDecodeError, TypeError):
        history = []
    return {
        "id": p.id,
        "name": p.name,
        "age": p.age,
        "gender": p.gender,
        "diagnosis_history": history,
    }


@router.post("/register-patient")
def register_patient(payload: RegisterPatientRequest, db: Session = Depends(get_db)):
    patient = Patient(
        name=payload.name,
        age=payload.age,
        gender=payload.gender,
        encrypted_diagnosis_history=json.dumps([]),
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return _patient_dict(patient)


@router.get("/patients")
def list_patients(db: Session = Depends(get_db)) -> List[dict]:
    return [_patient_dict(p) for p in db.query(Patient).order_by(Patient.id).all()]


@router.get("/patients/{patient_id}")
def get_patient(patient_id: int, db: Session = Depends(get_db)):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return _patient_dict(patient)


@router.get("/vitals/{patient_id}")
def get_vitals(patient_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(Vitals)
        .filter(Vitals.patient_id == patient_id)
        .order_by(Vitals.date)
        .all()
    )
    return [
        {
            "id": v.id,
            "date": v.date,
            "blood_pressure": v.blood_pressure,
            "heart_rate": v.heart_rate,
            "sugar_level": v.sugar_level,
            "steps_walked": v.steps_walked,
            "sleep_hours": v.sleep_hours,
        }
        for v in rows
    ]