"""Procesamiento explícito con consentimiento; el borrador no sale al paciente."""
from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.features.appointments.domain import as_utc
from backend.features.orientacion.application import get_owned_session
from backend.features.orientacion.domain import UnknownConversation
from backend.features.orientacion.infrastructure.models import OrientationDraftRecord, OrientationEvent
from backend.features.orientacion.infrastructure.openai import (
    InvalidProviderOutput, ProviderNotConfigured, ProviderRefusal, ProviderUnavailable,
)
from backend.models import Professional, Slot, Specialty


class DraftConflict(Exception):
    pass


class DraftUnavailable(Exception):
    pass


class DraftStuck(DraftConflict):
    pass


def _owned(db, patient_id, session_id):
    session = get_owned_session(db, patient_id, session_id)
    if not session:
        raise UnknownConversation
    return session


def _latest_event(db, session_id):
    return db.scalar(select(OrientationEvent).where(OrientationEvent.session_id == session_id)
                     .order_by(OrientationEvent.event_timestamp.desc(), OrientationEvent.id.desc()).limit(1))


def patient_result(db, patient_id, session_id):
    _owned(db, patient_id, session_id)
    record = db.scalar(select(OrientationDraftRecord).where(OrientationDraftRecord.session_id == session_id))
    event = _latest_event(db, session_id)
    if (record and record.status == 'processing' and
            as_utc(record.created_at) < datetime.now(timezone.utc) - timedelta(minutes=2)):
        raise DraftStuck
    if not record or record.status != 'review_pending' or not event or record.event_id != event.id:
        raise DraftConflict
    # Fragmentos literales, no son la salida del modelo ni recomendaciones clínicas.
    turns = [m['message'] for m in json.loads(event.transcript_json) if m['role'] == 'user']
    report, remaining = [], 8000
    truncated = False
    for turn in turns:
        if len(report) >= 20 or remaining <= 0:
            truncated = True
            break
        report.append(turn[:remaining])
        if len(turn) > remaining:
            truncated = True
        remaining -= len(report[-1])
    rows = db.execute(select(Slot, Professional, Specialty).join(
        Professional, Slot.professional_id == Professional.id).join(
        Specialty, Professional.specialty_id == Specialty.id).where(
        Slot.patient_id.is_(None), Slot.starts_at > datetime.now(timezone.utc),
        Professional.active.is_(True),
    ).order_by(Slot.starts_at, Slot.id).limit(20)).all()
    slots = [{'slot_id': slot.id, 'starts_at': as_utc(slot.starts_at), 'professional_id': professional.id,
              'professional_name': professional.name, 'specialty_id': specialty.id,
              'specialty_name': specialty.name} for slot, professional, specialty in rows]
    return {'status': 'review_pending', 'patient_report': report,
            'report_truncated': truncated, 'available_slots': slots}


async def process(db, patient_id, session_id, consent_version, provider):
    session = _owned(db, patient_id, session_id)
    if (not consent_version or session.consent_version != consent_version or
            not session.audio_consent or not session.camera_confirmed):
        raise DraftConflict
    event = _latest_event(db, session_id)
    if not event:
        raise DraftConflict
    existing = db.scalar(select(OrientationDraftRecord).where(OrientationDraftRecord.session_id == session_id))
    if existing:
        return patient_result(db, patient_id, session_id)
    # Contexto mínimo: solo texto de turnos, sin identificadores ni metadatos de paciente.
    turns = json.loads(event.transcript_json)
    transcript = '\n'.join(f"{turn['role']}: {turn['message']}" for turn in turns)
    if not transcript.strip() or len(transcript) > 20000 or not any(turn['role'] == 'user' for turn in turns):
        raise DraftConflict
    record = OrientationDraftRecord(id=str(uuid4()), session_id=session_id, event_id=event.id,
                                    status='processing', draft_json=None,
                                    processing_consent_at=datetime.now(timezone.utc),
                                    created_at=datetime.now(timezone.utc))
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DraftConflict from None
    try:
        output = await provider.create_draft(transcript)
        record.draft_json = output.model_dump_json()
        record.status = 'review_pending'
        db.commit()
    except (ProviderNotConfigured, ProviderUnavailable, ProviderRefusal, InvalidProviderOutput, ValueError):
        db.rollback()
        db.delete(record)
        db.commit()
        raise DraftUnavailable from None
    return patient_result(db, patient_id, session_id)
