from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Patient(Base):
    __tablename__ = 'patients'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    phone: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class GoogleIdentity(Base):
    __tablename__ = 'google_identities'
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), unique=True, index=True)


class Specialty(Base):
    __tablename__ = 'specialties'
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)


class Professional(Base):
    __tablename__ = 'professionals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    specialty_id: Mapped[str] = mapped_column(ForeignKey('specialties.id'), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Slot(Base):
    __tablename__ = 'slots'
    __table_args__ = (Index('uq_slot_professional_start', 'professional_id', 'starts_at', unique=True),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    specialty: Mapped[str] = mapped_column(String(100))
    patient_id: Mapped[str | None] = mapped_column(ForeignKey('patients.id'), nullable=True, index=True)
    professional_id: Mapped[str | None] = mapped_column(ForeignKey('professionals.id'), nullable=True)


class Appointment(Base):
    __tablename__ = 'appointments'
    __table_args__ = (Index('uq_appointment_active_slot', 'slot_id', unique=True,
                            sqlite_where=text('cancelled_at IS NULL'),
                            postgresql_where=text('cancelled_at IS NULL')),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    slot_id: Mapped[str] = mapped_column(ForeignKey('slots.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClinicalRecord(Base):
    __tablename__ = 'clinical_records'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000))


class Prescription(Base):
    __tablename__ = 'prescriptions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000))


class PrivacyPreferences(Base):
    __tablename__ = 'privacy_preferences'
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), primary_key=True)
    appointment_reminders: Mapped[bool] = mapped_column(Boolean, default=False)
    document_alerts: Mapped[bool] = mapped_column(Boolean, default=False)
