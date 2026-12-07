from typing import Annotated
import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.exceptions import TransportError
from sqlalchemy.orm import Session
from backend.config import settings
from backend.database import get_db
from backend.features.auth.application import create_session
from backend.features.auth.infrastructure import find_active_by_phone, find_active_by_subject, sms_provider
from backend.google_identity import verified_subject
from backend.models import Patient
from backend.features.auth.schemas import GoogleSignIn, Phone, Token, Verification
from backend.services import read_token

router = APIRouter()
config = settings()
bearer = HTTPBearer(auto_error=False)
Db = Annotated[Session, Depends(get_db)]


def current_patient(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)], db: Db) -> Patient:
    error = HTTPException(status_code=401, detail='Sesión inválida', headers={'WWW-Authenticate': 'Bearer'})
    if credentials is None:
        raise error
    try:
        patient_id = read_token(credentials.credentials, config)
    except (jwt.PyJWTError, ValueError, TypeError):
        raise error from None
    patient = db.get(Patient, patient_id)
    if not patient or not patient.active:
        raise error
    return patient


Current = Annotated[Patient, Depends(current_patient)]


@router.post('/v1/auth/sms/start', status_code=status.HTTP_202_ACCEPTED)
async def start_sms(body: Phone, db: Db):
    if config.sms_provider == 'disabled':
        raise HTTPException(503, 'El acceso por SMS está desactivado')
    patient = find_active_by_phone(db, body.phone)
    if patient:
        try:
            await sms_provider(config).start(body.phone)
        except httpx.HTTPError:
            raise HTTPException(503, 'Servicio de verificación no disponible') from None
    return {'message': 'Si la cuenta está habilitada, recibirá un código.'}


@router.post('/v1/auth/sms/verify', response_model=Token)
async def verify_sms(body: Verification, db: Db):
    if config.sms_provider == 'disabled':
        raise HTTPException(503, 'El acceso por SMS está desactivado')
    patient = find_active_by_phone(db, body.phone)
    if not patient:
        raise HTTPException(401, 'Verificación inválida')
    try:
        valid = await sms_provider(config).check(body.phone, body.code)
    except httpx.HTTPError:
        raise HTTPException(503, 'Servicio de verificación no disponible') from None
    if not valid:
        raise HTTPException(401, 'Verificación inválida')
    return create_session(patient, config)


@router.post('/v1/auth/google', response_model=Token)
def google_sign_in(body: GoogleSignIn, db: Db):
    if not config.google_web_client_id:
        raise HTTPException(503, 'El acceso con Google aún no está configurado')
    try:
        subject = verified_subject(body.id_token, config.google_web_client_id)
    except ValueError:
        raise HTTPException(401, 'Identidad de Google inválida') from None
    except TransportError:
        raise HTTPException(503, 'No se pudo verificar la identidad de Google') from None
    patient = find_active_by_subject(db, subject)
    if patient is None:
        raise HTTPException(403, 'Cuenta no vinculada a un paciente')
    return create_session(patient, config)
