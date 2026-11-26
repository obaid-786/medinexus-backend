"""Demo data seeding so the platform is usable on first boot."""
import json
import logging

from .config import settings
from .database import SessionLocal
from .models import Doctor, LabReport, Patient, Vitals
from .utils.pdf import build_demo_lab_pdf

logger = logging.getLogger("medicare.seed")

DEMO_VITALS = {
    1: [
        ("2024-06-01", "128/82", 76, 118, 7200, 7.0),
        ("2024-06-02", "132/85", 80, 126, 6800, 6.5),
        ("2024-06-03", "136/88", 84, 142, 8100, 7.5),
        ("2024-06-04", "130/84", 78, 133, 9300, 8.0),
        ("2024-06-05", "124/80", 72, 119, 10200, 7.2),
        ("2024-06-06", "122/79", 70, 112, 8800, 7.8),
        ("2024-06-07", "120/78", 68, 108, 11000, 8.2),
    ],
    2: [
        ("2024-06-01", "118/76", 88, 96, 5400, 6.0),
        ("2024-06-02", "120/78", 92, 104, 4900, 5.5),
        ("2024-06-03", "116/74", 84, 99, 6100, 6.8),
        ("2024-06-04", "122/80", 96, 110, 7200, 7.0),
        ("2024-06-05", "119/77", 82, 102, 8300, 7.4),
        ("2024-06-06", "117/75", 79, 94, 7600, 7.9),
        ("2024-06-07", "115/73", 76, 91, 9100, 8.1),
    ],
}


def seed_database() -> None:
    db = SessionLocal()
    try:
        if db.query(Doctor).count() == 0:
            db.add_all(
                [
                    Doctor(name="Aisha Khan", specialty="Cardiology", current_queue_count=0),
                    Doctor(name="Marco Rossi", specialty="General Medicine", current_queue_count=0),
                    Doctor(name="Lena Park", specialty="Pulmonology", current_queue_count=0),
                ]
            )
            db.commit()
            logger.info("Seeded doctors.")

        if db.query(Patient).count() == 0:
            db.add_all(
                [
                    Patient(
                        name="Aarav Sharma",
                        age=34,
                        gender="Male",
                        encrypted_diagnosis_history=json.dumps(
                            [{"disease": "Viral Syndrome", "date": "2024-05-20"}]
                        ),
                    ),
                    Patient(
                        name="Maria Gomez",
                        age=28,
                        gender="Female",
                        encrypted_diagnosis_history=json.dumps(
                            [{"disease": "Asthma Exacerbation", "date": "2024-04-11"}]
                        ),
                    ),
                ]
            )
            db.commit()
            logger.info("Seeded patients.")

        if db.query(Vitals).count() == 0:
            for patient_id, rows in DEMO_VITALS.items():
                for day, bp, hr, sugar, steps, sleep in rows:
                    db.add(
                        Vitals(
                            patient_id=patient_id,
                            date=day,
                            blood_pressure=bp,
                            heart_rate=hr,
                            sugar_level=sugar,
                            steps_walked=steps,
                            sleep_hours=sleep,
                        )
                    )
            db.commit()
            logger.info("Seeded vitals.")

        if db.query(LabReport).count() == 0:
            demo_files = [
                (1, "Complete Blood Count", "Haemoglobin 14.2 g/dL — within reference range."),
                (2, "Pulmonary Function Test", "FEV1 78% predicted — mild obstruction."),
            ]
            for patient_id, test_name, result in demo_files:
                patient = db.get(Patient, patient_id)
                filename = f"demo_lab_patient_{patient_id}.pdf"
                pdf_bytes = build_demo_lab_pdf(patient.name, test_name, result)
                with open(settings.UPLOAD_DIR / filename, "wb") as fh:
                    fh.write(pdf_bytes)
                db.add(
                    LabReport(
                        patient_id=patient_id,
                        lab_worker_id=1,
                        pdf_url=f"/uploads/{filename}",
                        status="Pending",
                    )
                )
            db.commit()
            logger.info("Seeded demo lab reports.")
    except Exception as exc:  # pragma: no cover
        logger.warning("Seeding skipped/failed: %s", exc)
        db.rollback()
    finally:
        db.close()