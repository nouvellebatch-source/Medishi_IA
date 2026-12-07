"""Importaciones de compatibilidad para adaptadores existentes."""
from backend.features.appointments.infrastructure import SqlAppointments
from backend.features.auth.infrastructure import MockSms, TwilioVerify
from backend.features.profile.infrastructure import save_preferences
