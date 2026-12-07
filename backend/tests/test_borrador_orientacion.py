import hashlib
import hmac
import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.models import Base, Patient, Professional, Slot, Specialty
from backend.features.orientacion.api import create_router
from backend.features.orientacion import drafts
from backend.features.orientacion.infrastructure.models import OrientationDraftRecord, OrientationEvent, OrientationSession
from backend.features.orientacion.infrastructure.openai import OpenAIOrienter, OrientationDraft

SECRET, AGENT = 'synthetic-secret', 'synthetic-agent'


@pytest.fixture
def system():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        now = datetime.now(timezone.utc)
        db.add_all([Patient(id='p1', phone='+573000000021', name='Prueba', active=True),
                    Patient(id='p2', phone='+573000000022', name='Prueba dos', active=True),
                    Specialty(id='general', name='Medicina general'),
                    Professional(id='dr1', name='Doctor ficticio', specialty_id='general', active=True),
                    Professional(id='dr2', name='Inactivo ficticio', specialty_id='general', active=False)])
        db.flush()
        db.add_all([Slot(id='free', starts_at=now + timedelta(days=1), specialty='Medicina general', professional_id='dr1'),
                    Slot(id='booked', starts_at=now + timedelta(days=2), specialty='Medicina general', professional_id='dr1', patient_id='p2'),
                    Slot(id='past', starts_at=now - timedelta(days=1), specialty='Medicina general', professional_id='dr1'),
                    Slot(id='inactive', starts_at=now + timedelta(days=1), specialty='Medicina general', professional_id='dr2')])
        db.commit()

    calls = []
    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        output = {'summary': 'Borrador privado', 'possible_causes': ['Posibilidad no validada'],
                  'missing_information': [], 'suggested_specialties': ['Especialidad inexistente'], 'urgency': 'unknown'}
        return httpx.Response(200, json={'status': 'completed', 'output': [
            {'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(output)}]}]})
    orienter = OpenAIOrienter('test-key', 'test-model', transport=httpx.MockTransport(handler))

    def db_dependency():
        with factory() as db:
            yield db
    def patient(x_patient: str = Header(default='')):
        if x_patient not in ('p1', 'p2'):
            raise HTTPException(401)
        return SimpleNamespace(id=x_patient)
    app = FastAPI()
    app.include_router(create_router(patient, db_dependency, consent_version='v1', elevenlabs_agent_id=AGENT,
                                     elevenlabs_webhook_secret=SECRET, draft_provider=orienter))
    with TestClient(app) as client:
        yield client, factory, calls, orienter
    engine.dispose()


def session_with_webhook(client, factory):
    response = client.post('/v1/orientation/sessions', headers={'X-Patient': 'p1'},
                           json={'consent_version': 'v1', 'audio_consent': True, 'camera_confirmed': True})
    session_id = response.json()['id']
    with factory() as db:
        db.get(OrientationSession, session_id).provider_conversation_id = 'conv-fake'
        db.commit()
    event = {'type': 'post_call_transcription', 'event_timestamp': 100,
             'data': {'agent_id': AGENT, 'conversation_id': 'conv-fake', 'transcript': [
                 {'role': 'user', 'message': 'Dolor ficticio'}, {'role': 'agent', 'message': 'Pregunta ficticia'}]}}
    body = json.dumps(event).encode()
    timestamp = str(int(time.time()))
    digest = hmac.new(SECRET.encode(), timestamp.encode() + b'.' + body, hashlib.sha256).hexdigest()
    assert client.post('/v1/webhooks/elevenlabs', content=body,
                       headers={'ElevenLabs-Signature': f't={timestamp},v0={digest}'}).status_code == 200
    return session_id


def test_authorization_consent_private_draft_and_live_slots(system):
    client, factory, calls, _ = system
    session_id = session_with_webhook(client, factory)
    url = f'/v1/orientation/sessions/{session_id}/draft'
    consent = {'consent_version': 'v1', 'processing_consent': True}
    assert client.post(url, json=consent).status_code == 401
    assert client.post(url, json=consent, headers={'X-Patient': 'p2'}).status_code == 404
    assert client.post(url, json={**consent, 'processing_consent': False}, headers={'X-Patient': 'p1'}).status_code == 422
    assert client.post(url, json={**consent, 'consent_version': 'old'}, headers={'X-Patient': 'p1'}).status_code == 409
    assert not calls
    response = client.post(url, json=consent, headers={'X-Patient': 'p1'})
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    result = response.json()
    assert result['status'] == 'review_pending'
    assert result['patient_report'] == ['Dolor ficticio']
    assert result['report_truncated'] is False
    assert [slot['slot_id'] for slot in result['available_slots']] == ['free']
    assert result['available_slots'][0]['professional_name'] == 'Doctor ficticio'
    assert 'Borrador privado' not in response.text and 'Posibilidad no validada' not in response.text
    assert calls[0]['store'] is False
    assert 'Pregunta ficticia' in calls[0]['input']
    with factory() as db:
        draft = db.scalar(select(OrientationDraftRecord))
        assert 'Borrador privado' in draft.draft_json
    assert client.get(url, headers={'X-Patient': 'p2'}).status_code == 404
    assert client.get(url, headers={'X-Patient': 'p1'}).json() == result
    assert client.post(url, json=consent, headers={'X-Patient': 'p1'}).json() == result
    assert len(calls) == 1
    with factory() as db:
        db.get(Slot, 'free').patient_id = 'p2'
        db.commit()
    assert client.get(url, headers={'X-Patient': 'p1'}).json()['available_slots'] == []


def test_provider_failure_releases_claim_and_does_not_expose_data(system):
    client, factory, _, provider = system
    session_id = session_with_webhook(client, factory)
    provider.transport = httpx.MockTransport(lambda _: httpx.Response(503))
    response = client.post(f'/v1/orientation/sessions/{session_id}/draft',
                           json={'consent_version': 'v1', 'processing_consent': True}, headers={'X-Patient': 'p1'})
    assert response.status_code == 503
    assert 'Dolor ficticio' not in response.text
    with factory() as db:
        assert db.scalar(select(OrientationDraftRecord)) is None


def test_blank_summary_returns_503_and_allows_retry(system):
    client, factory, _, provider = system
    session_id = session_with_webhook(client, factory)
    def response(summary):
        output = {'summary': summary, 'possible_causes': [], 'missing_information': [],
                  'suggested_specialties': [], 'urgency': 'unknown'}
        return httpx.Response(200, json={'status': 'completed', 'output': [
            {'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(output)}]}]})
    provider.transport = httpx.MockTransport(lambda _: response('   '))
    url = f'/v1/orientation/sessions/{session_id}/draft'
    kwargs = {'json': {'consent_version': 'v1', 'processing_consent': True}, 'headers': {'X-Patient': 'p1'}}
    assert client.post(url, **kwargs).status_code == 503
    with factory() as db:
        assert db.scalar(select(OrientationDraftRecord)) is None
    provider.transport = httpx.MockTransport(lambda _: response('Resumen ficticio'))
    assert client.post(url, **kwargs).json()['status'] == 'review_pending'


def test_stale_processing_is_detected_without_repeating_provider_call(system):
    client, factory, calls, _ = system
    session_id = session_with_webhook(client, factory)
    with factory() as db:
        event = db.scalar(select(OrientationEvent).where(OrientationEvent.session_id == session_id))
        old = datetime.now(timezone.utc) - timedelta(minutes=3)
        db.add(OrientationDraftRecord(id='stuck', session_id=session_id, event_id=event.id,
                                      status='processing', draft_json=None, created_at=old,
                                      processing_consent_at=old))
        db.commit()
    url = f'/v1/orientation/sessions/{session_id}/draft'
    for response in (client.get(url, headers={'X-Patient': 'p1'}),
                     client.post(url, headers={'X-Patient': 'p1'},
                                 json={'consent_version': 'v1', 'processing_consent': True})):
        assert response.status_code == 409
        assert 'demorado o interrumpido' in response.text
    assert not calls


def test_concurrent_draft_claim_calls_provider_once(tmp_path):
    engine = create_engine(f'sqlite:///{(tmp_path / "concurrent.sqlite").as_posix()}')
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add(Patient(id='p1', phone='+573000000024', name='Paciente', active=True))
        db.flush()
        db.add(OrientationSession(id='session', patient_id='p1', consent_version='v1', audio_consent=True,
                                  camera_confirmed=True, created_at=datetime.now(timezone.utc), status='transcript_received'))
        db.flush()
        db.add(OrientationEvent(id='event', session_id='session', event_type='post_call_transcription',
                                event_timestamp=123, payload_hash='a' * 64,
                                transcript_json='[{"role":"user","message":"Relato ficticio"}]',
                                received_at=datetime.now(timezone.utc)))
        db.commit()

    async def run():
        started, release = asyncio.Event(), asyncio.Event()
        class BlockingProvider:
            calls = 0
            async def create_draft(self, transcript):
                self.calls += 1
                started.set()
                await release.wait()
                return OrientationDraft(summary='Resumen ficticio', possible_causes=[], missing_information=[],
                                        suggested_specialties=[], urgency='unknown')
        provider = BlockingProvider()
        with factory() as first, factory() as second:
            task = asyncio.create_task(drafts.process(first, 'p1', 'session', 'v1', provider))
            await started.wait()
            with pytest.raises(drafts.DraftConflict):
                await drafts.process(second, 'p1', 'session', 'v1', provider)
            release.set()
            assert (await task)['patient_report'] == ['Relato ficticio']
            assert provider.calls == 1
    asyncio.run(run())
    engine.dispose()


def test_migration_on_disposable_sqlite_preserves_patient(tmp_path):
    database = tmp_path / 'migration.sqlite'
    env = {**os.environ, 'APP_ENV': 'test', 'DATABASE_URL': f'sqlite:///{database.as_posix()}',
           'JWT_SECRET': 's' * 32, 'SMS_PROVIDER': 'disabled'}
    subprocess.run([sys.executable, '-c', 'from alembic import command; from backend.bootstrap import migration_config; command.upgrade(migration_config(), "0005_protect_tables")'], env=env, check=True, capture_output=True)
    engine = create_engine(f'sqlite:///{database.as_posix()}')
    with engine.begin() as conn:
        conn.exec_driver_sql("insert into patients(id, phone, name, active) values('p-synthetic', '+573000000023', 'Paciente ficticio', 1)")
    engine.dispose()
    subprocess.run([sys.executable, '-m', 'backend.bootstrap'], env=env, check=True, capture_output=True)
    engine = create_engine(f'sqlite:///{database.as_posix()}')
    with engine.begin() as conn:
        assert conn.exec_driver_sql('select version_num from alembic_version').scalar_one() == '0006_orientation_drafts'
        assert conn.exec_driver_sql("select count(*) from sqlite_master where type='table' and name='orientation_drafts'").scalar_one() == 1
        assert conn.exec_driver_sql("select name from patients where id='p-synthetic'").scalar_one() == 'Paciente ficticio'
    engine.dispose()


def test_postgres_migration_sql_protects_draft_table(tmp_path):
    env = {**os.environ, 'APP_ENV': 'test', 'JWT_SECRET': 's' * 32, 'SMS_PROVIDER': 'disabled',
           'DATABASE_URL': 'postgresql+psycopg://test:test@localhost/test?sslmode=verify-full&sslrootcert=/tmp/test-ca.pem'}
    result = subprocess.run([sys.executable, '-m', 'backend.bootstrap', '--sql'], env=env,
                            check=True, capture_output=True, text=True)
    assert 'ALTER TABLE orientation_drafts ENABLE ROW LEVEL SECURITY' in result.stdout
    assert 'REVOKE ALL PRIVILEGES ON TABLE orientation_drafts FROM PUBLIC' in result.stdout
    assert "ARRAY['anon', 'authenticated', 'service_role']" in result.stdout
