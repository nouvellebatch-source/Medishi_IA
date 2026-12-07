"""Consultas de historia clínica aisladas por paciente."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.models import ClinicalRecord, Prescription


def records(db: Session, patient_id: str):
    return db.scalars(select(ClinicalRecord).where(ClinicalRecord.patient_id == patient_id)
                      .order_by(ClinicalRecord.recorded_at.desc(), ClinicalRecord.id)).all()


def record(db: Session, patient_id: str, record_id: str):
    return db.scalar(select(ClinicalRecord).where(ClinicalRecord.id == record_id, ClinicalRecord.patient_id == patient_id))


def prescriptions(db: Session, patient_id: str):
    return db.scalars(select(Prescription).where(Prescription.patient_id == patient_id)
                      .order_by(Prescription.issued_at.desc(), Prescription.id)).all()


def prescription(db: Session, patient_id: str, prescription_id: str):
    return db.scalar(select(Prescription).where(Prescription.id == prescription_id, Prescription.patient_id == patient_id))
