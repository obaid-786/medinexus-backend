"""SQLAlchemy models for MediCare AI v3."""
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
)
from sqlalchemy_utils import EncryptedType

from .config import settings
from .database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    age = Column(Integer, nullable=False)
    gender = Column(String(20), nullable=False)
    # Encrypted at rest with Fernet (sqlalchemy-utils). Stores a JSON list.
    encrypted_diagnosis_history = Column(
        EncryptedType(String, settings.ENCRYPTION_KEY), nullable=True
    )
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    specialty = Column(String(120), nullable=False)
    current_queue_count = Column(Integer, default=0, nullable=False)


class LabReport(Base):
    __tablename__ = "lab_reports"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, nullable=False, index=True)
    lab_worker_id = Column(Integer, nullable=True)
    doctor_id = Column(Integer, nullable=True, index=True)
    pdf_url = Column(String(500), nullable=False)
    status = Column(String(40), default="Pending", nullable=False)  # Pending | Sent to Doctor | Reviewed
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    doctor_id = Column(Integer, nullable=True, index=True)
    patient_id = Column(Integer, nullable=True)
    action = Column(Text, nullable=False)
    ip_address = Column(String(64), default="127.0.0.1")
    timestamp = Column(DateTime(timezone=True), default=_utcnow)


class Vitals(Base):
    __tablename__ = "vitals"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, nullable=False, index=True)
    date = Column(String(20), nullable=False)  # ISO date string (YYYY-MM-DD)
    blood_pressure = Column(String(20))        # e.g. "120/80"
    heart_rate = Column(Integer)
    sugar_level = Column(Float)
    steps_walked = Column(Integer)
    sleep_hours = Column(Float)