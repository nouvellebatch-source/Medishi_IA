"""Consultas del catálogo y repositorio SQL de agenda."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from backend.features.appointments.domain import AppointmentAlreadyStarted, AvailableSlot, ScheduledAppointment, as_utc
from backend.models import Appointment, Professional, Slot, Specialty


def list_specialties(db: Session):
    active = select(Professional.specialty_id).where(Professional.active.is_(True))
    return db.scalars(select(Specialty).where(Specialty.id.in_(active)).order_by(Specialty.name)).all()


def list_professionals(db: Session, specialty_id: str | None):
    query = select(Professional).where(Professional.active.is_(True))
    if specialty_id is not None:
        query = query.where(Professional.specialty_id == specialty_id)
    return db.scalars(query.order_by(Professional.name, Professional.id)).all()


class SqlAppointments:
    def __init__(self, db: Session):
        self.db = db

    def available(self, professional_id: str | None = None) -> list[AvailableSlot]:
        active = select(Professional.id).where(Professional.active.is_(True))
        query = select(Slot).where(
            Slot.patient_id.is_(None),
            Slot.starts_at > datetime.now(timezone.utc),
            or_(Slot.professional_id.is_(None), Slot.professional_id.in_(active)),
        )
        if professional_id is not None:
            query = query.where(Slot.professional_id == professional_id)
        return [AvailableSlot(s.id, as_utc(s.starts_at), s.specialty, s.professional_id)
                for s in self.db.scalars(query.order_by(Slot.starts_at, Slot.id))]

    def book(self, slot_id: str, patient_id: str) -> str | None:
        now = datetime.now(timezone.utc)
        active = select(Professional.id).where(Professional.active.is_(True))
        updated = self.db.execute(update(Slot).where(
            Slot.id == slot_id,
            Slot.patient_id.is_(None),
            Slot.starts_at > now,
            or_(Slot.professional_id.is_(None), Slot.professional_id.in_(active)),
        ).values(patient_id=patient_id))
        if updated.rowcount != 1:
            self.db.rollback()
            return None
        appointment_id = str(uuid4())
        self.db.add(Appointment(id=appointment_id, slot_id=slot_id, patient_id=patient_id, created_at=now))
        self.db.commit()
        return appointment_id

    def owned(self, patient_id: str) -> list[ScheduledAppointment]:
        rows = self.db.execute(self._appointments(patient_id).order_by(Slot.starts_at, Appointment.id))
        return [self._view(appointment, slot) for appointment, slot in rows]

    def get(self, patient_id: str, appointment_id: str) -> ScheduledAppointment | None:
        row = self.db.execute(self._appointments(patient_id).where(Appointment.id == appointment_id)).one_or_none()
        return self._view(*row) if row is not None else None

    def cancel(self, patient_id: str, appointment_id: str) -> ScheduledAppointment | None:
        now = datetime.now(timezone.utc)
        row = self.db.execute(self._appointments(patient_id).where(Appointment.id == appointment_id)).one_or_none()
        if row is None:
            return None
        appointment, slot = row
        if appointment.cancelled_at is not None:
            return self._view(appointment, slot)
        if as_utc(slot.starts_at) <= now:
            raise AppointmentAlreadyStarted
        changed = self.db.execute(update(Appointment).where(
            Appointment.id == appointment_id,
            Appointment.patient_id == patient_id,
            Appointment.cancelled_at.is_(None),
        ).values(cancelled_at=now))
        if changed.rowcount != 1:
            self.db.rollback()
            return self.get(patient_id, appointment_id)
        self.db.execute(update(Slot).where(Slot.id == slot.id, Slot.patient_id == patient_id).values(patient_id=None))
        self.db.commit()
        return self._view(appointment, slot)

    @staticmethod
    def _appointments(patient_id: str):
        return select(Appointment, Slot).join(Slot, Appointment.slot_id == Slot.id).where(Appointment.patient_id == patient_id)

    @staticmethod
    def _view(appointment: Appointment, slot: Slot) -> ScheduledAppointment:
        return ScheduledAppointment(
            id=slot.id, starts_at=as_utc(slot.starts_at), specialty=slot.specialty,
            professional_id=slot.professional_id, appointment_id=appointment.id,
            status='cancelled' if appointment.cancelled_at is not None else 'booked',
        )
