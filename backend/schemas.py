"""Importaciones de compatibilidad para los esquemas públicos."""
from backend.features.auth.schemas import GoogleSignIn, Phone, Token, Verification
from backend.features.appointments.schemas import (AppointmentBooked, AppointmentRequest, AppointmentView, ProfessionalView, SlotView, SpecialtyView)
from backend.features.history.schemas import PrescriptionView, RecordView
from backend.features.profile.schemas import PatientView, PreferencesView
