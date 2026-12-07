"""Rutas REST y webhook; proveedores deshabilitados sin configuración."""
from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy.orm import Session

from backend.features.orientacion import application, drafts
from backend.features.orientacion.domain import ConflictingEvent, InvalidEvent, InvalidSignature, UnknownConversation
from backend.features.orientacion.infrastructure.signatures import verify_elevenlabs_signature
from backend.features.orientacion.infrastructure.elevenlabs import ConnectionUnavailable, ElevenLabsConnectionProvider
from backend.features.orientacion.infrastructure.openai import OpenAIOrienter

MAX_WEBHOOK_BYTES = 256 * 1024


class ConsentInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    consent_version: str = Field(min_length=1, max_length=64)
    audio_consent: StrictBool
    camera_confirmed: StrictBool

    @field_validator('audio_consent', 'camera_confirmed')
    @classmethod
    def must_be_explicit(cls, value: bool) -> bool:
        if not value:
            raise ValueError('Debe confirmar este requisito')
        return value


class SessionView(BaseModel):
    id: str
    status: str
    consent_version: str


class ConnectionInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ConnectionView(BaseModel):
    signed_url: str


class DraftInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    consent_version: str = Field(min_length=1, max_length=64)
    processing_consent: StrictBool

    @field_validator('processing_consent')
    @classmethod
    def explicitly_consented(cls, value):
        if not value:
            raise ValueError('Debe aceptar el procesamiento de la conversación')
        return value


class AvailableSlotView(BaseModel):
    slot_id: str
    starts_at: datetime
    professional_id: str
    professional_name: str
    specialty_id: str
    specialty_name: str


class PatientDraftView(BaseModel):
    status: str
    patient_report: list[str]
    report_truncated: bool
    available_slots: list[AvailableSlotView]


def create_router(
    current_patient: Callable, get_db: Callable, *,
    consent_version: str = '', elevenlabs_agent_id: str = '',
    elevenlabs_webhook_secret: str = '', elevenlabs_api_key: str = '', connection_provider=None,
    openai_api_key: str = '', openai_model: str = '', draft_provider=None,
) -> APIRouter:
    router = APIRouter(tags=['orientación'])
    provider = connection_provider or ElevenLabsConnectionProvider(elevenlabs_api_key, elevenlabs_agent_id)
    orienter = draft_provider or OpenAIOrienter(openai_api_key, openai_model)

    @router.post('/v1/orientation/sessions', response_model=SessionView, status_code=status.HTTP_201_CREATED)
    def create_session(body: ConsentInput, patient=Depends(current_patient), db: Session = Depends(get_db)):
        if not consent_version:
            raise HTTPException(503, 'La orientación no está configurada')
        if body.consent_version != consent_version:
            raise HTTPException(409, 'La versión del consentimiento no está vigente')
        session = application.start_session(db, patient.id, consent_version)
        return SessionView(id=session.id, status=session.status, consent_version=session.consent_version)

    @router.get('/v1/orientation/sessions/{session_id}', response_model=SessionView)
    def get_session(session_id: str, patient=Depends(current_patient), db: Session = Depends(get_db)):
        session = application.get_owned_session(db, patient.id, session_id)
        if not session:
            raise HTTPException(404, 'Sesión no encontrada')
        return SessionView(id=session.id, status=session.status, consent_version=session.consent_version)

    @router.post('/v1/orientation/sessions/{session_id}/connection', response_model=ConnectionView)
    async def connect_session(session_id: str, body: ConnectionInput, response: Response,
                              patient=Depends(current_patient), db: Session = Depends(get_db)):
        if not consent_version or not elevenlabs_agent_id or not elevenlabs_webhook_secret:
            raise HTTPException(503, 'La orientación no está configurada')
        try:
            signed_url = await application.connect_session(db, patient.id, session_id, consent_version, provider)
        except UnknownConversation:
            raise HTTPException(404, 'Sesión no encontrada') from None
        except application.ConnectionConflict:
            raise HTTPException(409, 'Sesión no disponible para conexión') from None
        except ConnectionUnavailable:
            raise HTTPException(503, 'Conexión no disponible') from None
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Pragma'] = 'no-cache'
        return ConnectionView(signed_url=signed_url)

    @router.post('/v1/orientation/sessions/{session_id}/draft', response_model=PatientDraftView)
    async def create_draft(session_id: str, body: DraftInput, response: Response,
                           patient=Depends(current_patient), db: Session = Depends(get_db)):
        if not consent_version or body.consent_version != consent_version:
            raise HTTPException(409, 'Consentimiento no vigente')
        try:
            result = await drafts.process(db, patient.id, session_id, consent_version, orienter)
        except UnknownConversation:
            raise HTTPException(404, 'Sesión no encontrada') from None
        except drafts.DraftStuck:
            raise HTTPException(409, 'Procesamiento demorado o interrumpido; contacte soporte') from None
        except drafts.DraftConflict:
            raise HTTPException(409, 'Borrador no disponible') from None
        except drafts.DraftUnavailable:
            raise HTTPException(503, 'Procesamiento no disponible') from None
        response.headers['Cache-Control'] = 'no-store'
        return result

    @router.get('/v1/orientation/sessions/{session_id}/draft', response_model=PatientDraftView)
    def get_draft(session_id: str, response: Response,
                  patient=Depends(current_patient), db: Session = Depends(get_db)):
        try:
            result = drafts.patient_result(db, patient.id, session_id)
        except UnknownConversation:
            raise HTTPException(404, 'Sesión no encontrada') from None
        except drafts.DraftStuck:
            raise HTTPException(409, 'Procesamiento demorado o interrumpido; contacte soporte') from None
        except drafts.DraftConflict:
            raise HTTPException(409, 'Borrador no disponible') from None
        response.headers['Cache-Control'] = 'no-store'
        return result

    @router.post('/v1/webhooks/elevenlabs')
    async def webhook(
        request: Request,
        signature: Annotated[str | None, Header(alias='ElevenLabs-Signature')] = None,
        db: Session = Depends(get_db),
    ):
        if not elevenlabs_agent_id or not elevenlabs_webhook_secret:
            raise HTTPException(503, 'Webhook no configurado')
        payload = bytearray()
        async for chunk in request.stream():
            payload.extend(chunk)
            if len(payload) > MAX_WEBHOOK_BYTES:
                raise HTTPException(413, 'Evento demasiado grande')
        raw = bytes(payload)
        try:
            verify_elevenlabs_signature(raw, signature or '', elevenlabs_webhook_secret)
            application.receive_event(db, raw, elevenlabs_agent_id)
        except InvalidSignature:
            raise HTTPException(401, 'Firma inválida') from None
        except InvalidEvent:
            raise HTTPException(400, 'Evento inválido') from None
        except UnknownConversation:
            raise HTTPException(404, 'Conversación no autorizada') from None
        except ConflictingEvent:
            raise HTTPException(409, 'Conflicto de evento') from None
        return {'status': 'received'}

    return router
