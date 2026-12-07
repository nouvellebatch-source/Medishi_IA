from typing import Annotated, Literal
from fastapi import APIRouter, HTTPException, Query
from backend.features.appointments.domain import AppointmentAlreadyStarted
from backend.features.auth.presentation import Current, Db
from backend.features.appointments.application import SlotUnavailable, google_calendar_url, list_owned, reserve
from backend.features.appointments.infrastructure import SqlAppointments, list_professionals, list_specialties
from backend.features.appointments.schemas import AppointmentBooked, AppointmentRequest, AppointmentView, CalendarLink, ProfessionalView, SlotView, SpecialtyView

router = APIRouter()


@router.get('/v1/specialties', response_model=list[SpecialtyView])
def specialties(patient: Current, db: Db):
    return list_specialties(db)


@router.get('/v1/professionals', response_model=list[ProfessionalView])
def professionals(patient: Current, db: Db, specialty_id: Annotated[str | None, Query(max_length=40)] = None):
    return list_professionals(db, specialty_id)


@router.get('/v1/slots', response_model=list[SlotView])
def slots(patient: Current, db: Db, professional_id: Annotated[str | None, Query(max_length=36)] = None):
    return SqlAppointments(db).available(professional_id)


def create_appointment(slot_id: str, patient_id: str, db) -> AppointmentBooked:
    try:
        appointment_id = reserve(SqlAppointments(db), slot_id, patient_id)
    except SlotUnavailable:
        raise HTTPException(409, 'Horario no disponible') from None
    return AppointmentBooked(slot_id=slot_id, appointment_id=appointment_id)


@router.post('/v1/appointments/{slot_id}', status_code=201, response_model=AppointmentBooked)
def book(slot_id: str, patient: Current, db: Db):
    return create_appointment(slot_id, patient.id, db)


@router.post('/v1/appointments', status_code=201, response_model=AppointmentBooked)
def book_appointment(body: AppointmentRequest, patient: Current, db: Db):
    return create_appointment(body.slot_id, patient.id, db)


@router.get('/v1/appointments', response_model=list[AppointmentView])
def appointments(patient: Current, db: Db, status: Literal['booked', 'cancelled', 'all'] = 'booked'):
    return list_owned(SqlAppointments(db), patient.id, status)


@router.get('/v1/appointments/{appointment_id}', response_model=AppointmentView)
def appointment_detail(appointment_id: str, patient: Current, db: Db):
    item = SqlAppointments(db).get(patient.id, appointment_id)
    if item is None:
        raise HTTPException(404, 'Cita no encontrada')
    return item


@router.get('/v1/appointments/{appointment_id}/calendar/google', response_model=CalendarLink)
def google_calendar_link(
    appointment_id: str,
    patient: Current,
    db: Db,
    duration_minutes: Annotated[int, Query(ge=5, le=480, description='Duración en minutos seleccionada por el usuario')],
):
    item = SqlAppointments(db).get(patient.id, appointment_id)
    if item is None:
        raise HTTPException(404, 'Cita no encontrada')
    if item.status != 'booked':
        raise HTTPException(409, 'La cita está cancelada')
    return CalendarLink(url=google_calendar_url(item.starts_at, duration_minutes), duration_minutes=duration_minutes)


@router.post('/v1/appointments/{appointment_id}/cancel', response_model=AppointmentView)
def cancel_appointment(appointment_id: str, patient: Current, db: Db):
    try:
        item = SqlAppointments(db).cancel(patient.id, appointment_id)
    except AppointmentAlreadyStarted:
        raise HTTPException(409, 'La cita ya comenzó') from None
    if item is None:
        raise HTTPException(404, 'Cita no encontrada')
    return item
