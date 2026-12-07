"""Operaciones de acceso independientes del transporte HTTP."""
from backend.config import Settings
from backend.models import Patient
from backend.features.auth.schemas import Token
from backend.services import issue_token


def create_session(patient: Patient, config: Settings) -> Token:
    return Token(access_token=issue_token(patient.id, config), expires_in=config.access_token_minutes * 60)
