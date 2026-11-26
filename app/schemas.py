"""Pydantic request bodies."""
from typing import Optional

from pydantic import BaseModel, Field


class RegisterPatientRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    age: int = Field(..., ge=0, le=130)
    gender: str = Field(..., min_length=1, max_length=20)


class SendToDoctorRequest(BaseModel):
    report_id: int
    doctor_id: int


class ViewPatientRequest(BaseModel):
    doctor_id: int
    patient_id: int
    ip_address: Optional[str] = "127.0.0.1"


class ChatPayload(BaseModel):
    type: str = "message"
    message: str