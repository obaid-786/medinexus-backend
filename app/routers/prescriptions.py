"""PDF prescription generation."""
import json
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Doctor, Patient
from ..utils.pdf import build_prescription_pdf

router = APIRouter(prefix="/api", tags=["prescriptions"])

MEDICINES = {
    "Angina Pectoris": [
        "Aspirin 75 mg once daily after food",
        "Atorvastatin 20 mg at night",
        "Glyceryl trinitrate spray — 1 puff sublingual as needed for chest pain",
    ],
    "Upper Respiratory Tract Infection": [
        "Paracetamol 500 mg three times daily for 3 days",
        "Cetirizine 10 mg at night for 5 days",
        "Steam inhalation twice daily",
    ],
    "Migraine": [
        "Sumatriptan 50 mg at onset of headache",
        "Naproxen 250 mg twice daily for 2 days",
    ],
    "Type 2 Diabetes Mellitus": [
        "Metformin 500 mg twice daily after meals",
        "Structured diet and exercise counselling",
        "Home glucose monitoring twice weekly",
    ],
    "Gastroenteritis": [
        "Oral rehydration salts — 1 sachet after each loose stool",
        "Ondansetron 4 mg orally as needed for vomiting",
    ],
    "Asthma Exacerbation": [
        "Salbutamol inhaler — 2 puffs as needed (max 8 puffs/day)",
        "Budesonide 200 mcg inhaler twice daily",
    ],
    "Allergic Dermatitis": [
        "Levocetirizine 5 mg at night for 5 days",
        "Mometasone furoate cream twice daily for 7 days",
    ],
    "Viral Syndrome": [
        "Paracetamol 500 mg three times daily as needed",
        "Rest, oral fluids and adequate sleep",
    ],
}

ADVICE = (
    "Complete the full course of medication. Return immediately if symptoms worsen, "
    "if you develop a high fever, or if you experience difficulty breathing."
)


@router.get("/generate-prescription/{patient_id}")
def generate_prescription(patient_id: int, db: Session = Depends(get_db)):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    try:
        history = json.loads(patient.encrypted_diagnosis_history or "[]")
    except (json.JSONDecodeError, TypeError):
        history = []

    diagnosis = history[-1].get("disease") if history else "Viral Syndrome"
    diagnosis = diagnosis or "Viral Syndrome"

    doctor = db.query(Doctor).order_by(Doctor.id).first()
    doctor_name = doctor.name if doctor else "MediCare AI Clinician"

    pdf_bytes = build_prescription_pdf(
        patient_name=patient.name,
        age=patient.age,
        gender=patient.gender,
        diagnosis=diagnosis,
        medicines=MEDICINES.get(diagnosis, MEDICINES["Viral Syndrome"]),
        advice=ADVICE,
        doctor_name=doctor_name,
        date_str=date.today().strftime("%d %b %Y"),
    )

    filename = f"prescription_{patient_id}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )