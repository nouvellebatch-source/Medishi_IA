"""Casos de uso para consentimientos y recepción idempotente de eventos."""
from datetime import datetime, timezone
import hashlib
import json
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.features.orientacion.domain import ConflictingEvent, InvalidEvent, UnknownConversation
from backend.features.orientacion.infrastructure.models import OrientationEvent, OrientationSession
from backend.features.orientacion.infrastructure.elevenlabs import ConnectionUnavailable


class ConnectionConflict(Exception):
    pass


async def connect_session(db: Session, patient_id: str, session_id: str, consent_version: str, provider):
    """Reserva atómica antes de emitir URL; nunca acepta ID del cliente."""
    session = get_owned_session(db, patient_id, session_id)
    if session is None:
        raise UnknownConversation
    if not provider.configured:
        raise ConnectionUnavailable
    claimed = db.execute(update(OrientationSession).where(
        OrientationSession.id == session_id, OrientationSession.patient_id == patient_id,
        OrientationSession.status == 'pending_connection',
        OrientationSession.provider_conversation_id.is_(None),
        OrientationSession.audio_consent.is_(True), OrientationSession.camera_confirmed.is_(True),
        OrientationSession.consent_version == consent_version,
    ).values(status='provisioning')).rowcount
    db.commit()
    if claimed != 1:
        raise ConnectionConflict
    try:
        connection = await provider.create_connection()
        bound = db.execute(update(OrientationSession).where(
            OrientationSession.id == session_id, OrientationSession.patient_id == patient_id,
            OrientationSession.status == 'provisioning',
            OrientationSession.provider_conversation_id.is_(None),
        ).values(status='connected', provider_conversation_id=connection.conversation_id)).rowcount
        if bound != 1:
            raise ConnectionConflict
        db.commit()
        return connection.signed_url
    except (ConnectionUnavailable, ConnectionConflict, IntegrityError):
        db.rollback()
        db.execute(update(OrientationSession).where(
            OrientationSession.id == session_id, OrientationSession.patient_id == patient_id,
            OrientationSession.status == 'provisioning',
            OrientationSession.provider_conversation_id.is_(None),
        ).values(status='pending_connection'))
        db.commit()
        raise ConnectionUnavailable from None


def start_session(db: Session, patient_id: str, version: str) -> OrientationSession:
    session = OrientationSession(
        id=str(uuid4()), patient_id=patient_id, consent_version=version,
        audio_consent=True, camera_confirmed=True,
        created_at=datetime.now(timezone.utc), status='pending_connection',
    )
    db.add(session)
    db.commit()
    return session


def get_owned_session(db: Session, patient_id: str, session_id: str) -> OrientationSession | None:
    return db.scalar(select(OrientationSession).where(
        OrientationSession.id == session_id, OrientationSession.patient_id == patient_id,
    ))


def _parse_event(body: bytes, expected_agent_id: str):
    try:
        payload = json.loads(body)
        data = payload['data']
        event_type = payload['type']
        event_timestamp = payload['event_timestamp']
        conversation_id = data['conversation_id']
        transcript = data['transcript']
    except (ValueError, KeyError, TypeError):
        raise InvalidEvent from None
    if (event_type != 'post_call_transcription' or
            not isinstance(event_timestamp, int) or isinstance(event_timestamp, bool) or not 0 <= event_timestamp <= 9223372036854775807 or
            not isinstance(data, dict) or data.get('agent_id') != expected_agent_id or
            not isinstance(conversation_id, str) or not 1 <= len(conversation_id) <= 255 or
            not isinstance(transcript, list) or len(transcript) > 200):
        raise InvalidEvent
    messages = []
    for item in transcript:
        if not isinstance(item, dict):
            raise InvalidEvent
        text, role = item.get('message'), item.get('role')
        if text is None:
            continue
        if not isinstance(text, str) or len(text) > 4000 or role not in ('user', 'agent'):
            raise InvalidEvent
        messages.append({'role': role, 'message': text})
    return event_type, event_timestamp, conversation_id, messages


def receive_event(db: Session, body: bytes, expected_agent_id: str) -> bool:
    event_type, event_timestamp, conversation_id, messages = _parse_event(body, expected_agent_id)
    session = db.scalar(select(OrientationSession).where(
        OrientationSession.provider_conversation_id == conversation_id,
        OrientationSession.audio_consent.is_(True),
        OrientationSession.camera_confirmed.is_(True),
        OrientationSession.status.in_(('pending_connection', 'connected', 'transcript_received')),
    ).with_for_update())
    if session is None:
        raise UnknownConversation
    digest = hashlib.sha256(body).hexdigest()
    lookup = select(OrientationEvent).where(
        OrientationEvent.session_id == session.id,
        OrientationEvent.event_type == event_type,
        OrientationEvent.event_timestamp == event_timestamp,
    )
    existing = db.scalar(lookup)
    if existing is not None:
        if existing.payload_hash != digest:
            raise ConflictingEvent
        return False
    db.add(OrientationEvent(
        id=str(uuid4()), session_id=session.id, event_type=event_type,
        event_timestamp=event_timestamp, payload_hash=digest,
        transcript_json=json.dumps(messages, ensure_ascii=False),
        received_at=datetime.now(timezone.utc),
    ))
    session.status = 'transcript_received'
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(lookup)
        if existing is None or existing.payload_hash != digest:
            raise ConflictingEvent from None
        return False
    return True
