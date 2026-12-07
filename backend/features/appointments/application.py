"""Reglas de consulta y reserva de citas."""
from typing import Literal
from datetime import timedelta
from urllib.parse import urlencode
from backend.features.appointments.domain import AppointmentRepository
from backend.shared.time import as_utc


class SlotUnavailable(Exception):
    pass


def reserve(repository: AppointmentRepository, slot_id: str, patient_id: str) -> str:
    appointment_id = repository.book(slot_id, patient_id)
    if appointment_id is None:
        raise SlotUnavailable
    return appointment_id


def list_owned(repository, patient_id: str, status: Literal['booked', 'cancelled', 'all']):
    return [item for item in repository.owned(patient_id) if status == 'all' or item.status == status]


def google_calendar_url(starts_at, duration_minutes: int) -> str:
    """Crear enlace para revisión del paciente, sin transferir datos clínicos."""
    start = as_utc(starts_at)
    end = start + timedelta(minutes=duration_minutes)
    period = '/'.join(value.strftime('%Y%m%dT%H%M%SZ') for value in (start, end))
    query = urlencode({'action': 'TEMPLATE', 'text': 'Cita Medishi', 'dates': period})
    return 'https://calendar.google.com/calendar/render?' + query
