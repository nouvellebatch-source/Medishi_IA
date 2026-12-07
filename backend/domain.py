"""Importaciones de compatibilidad para los contratos de dominio."""
from backend.features.appointments.domain import (
    AppointmentAlreadyStarted, AppointmentRepository, AvailableSlot, ScheduledAppointment, as_utc,
)
from backend.features.auth.domain import SmsVerification
