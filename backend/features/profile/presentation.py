from fastapi import APIRouter
from backend.features.auth.presentation import Current, Db
from backend.features.profile.application import default_preferences
from backend.features.profile.infrastructure import get_preferences, save_preferences
from backend.features.profile.schemas import PatientView, PreferencesView

router = APIRouter()


@router.get('/v1/me', response_model=PatientView)
def me(patient: Current):
    return patient


@router.get('/v1/me/privacy', response_model=PreferencesView)
def privacy(patient: Current, db: Db):
    return get_preferences(db, patient.id) or default_preferences()


@router.put('/v1/me/privacy', response_model=PreferencesView)
def update_privacy(body: PreferencesView, patient: Current, db: Db):
    return save_preferences(db, patient.id, body.appointment_reminders, body.document_alerts)
