import hashlib
import hmac
import json
import time
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.models import Base, Patient
from backend.features.orientacion.api import create_router
from backend.features.orientacion.domain import InvalidSignature
from backend.features.orientacion.infrastructure.models import OrientationEvent, OrientationSession
from backend.features.orientacion.infrastructure.signatures import verify_elevenlabs_signature
from backend.features.orientacion.infrastructure.openai import (
    OpenAIOrienter, ProviderNotConfigured, ProviderUnavailable, ProviderRefusal, InvalidProviderOutput,
)
import httpx

SECRET = 'webhook-secret-only-for-test'
AGENT = 'agent-synthetic'


@pytest.fixture
def system():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as db:
        db.add_all([
            Patient(id='p1', phone='+573000000001', name='Paciente uno', active=True),
            Patient(id='p2', phone='+573000000002', name='Paciente dos', active=True),
        ])
        db.commit()

    def db_dependency():
        with session_factory() as db:
            yield db

    def patient_dependency(x_patient: str | None = Header(default=None)):
        if x_patient not in ('p1', 'p2'):
            raise HTTPException(401, 'Autenticación requerida')
        return SimpleNamespace(id=x_patient)

    app = FastAPI()
    app.include_router(create_router(patient_dependency, db_dependency, consent_version='test-v1',
                                     elevenlabs_agent_id=AGENT, elevenlabs_webhook_secret=SECRET))
    with TestClient(app) as client:
        yield client, session_factory
    engine.dispose()


def signed(body: bytes, timestamp: int | None = None, secret: str = SECRET) -> str:
    timestamp = int(time.time()) if timestamp is None else timestamp
    message = str(timestamp).encode('ascii') + b'.' + body
    digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f't={timestamp},v0={digest}'


def test_signature_validates_original_bytes_timestamp_and_constant_time_comparison():
    body = b'{"message":"synthetic"}'
    verify_elevenlabs_signature(body, signed(body, timestamp=10000), SECRET, now=10000)
    for header, raw in [
        (signed(body, timestamp=8199), body),
        (signed(body, timestamp=10301), body),
        (signed(body, timestamp=10000, secret='incorrect'), body),
        (signed(body, timestamp=10000), body + b' '),
        ('t=invalid,v0=abc', body),
        ('t=10000,t=10000,v0=' + 'a' * 64, body),
    ]:
        with pytest.raises(InvalidSignature):
            verify_elevenlabs_signature(raw, header, SECRET, now=10000)


def test_consent_and_patient_scoped_session(system):
    client, _ = system
    url = '/v1/orientation/sessions'
    consent = {'consent_version': 'test-v1', 'audio_consent': True, 'camera_confirmed': True}
    assert client.post(url, json=consent).status_code == 401
    assert client.post(url, json={**consent, 'audio_consent': False}, headers={'X-Patient': 'p1'}).status_code == 422
    assert client.post(url, json={**consent, 'camera_confirmed': 1}, headers={'X-Patient': 'p1'}).status_code == 422
    assert client.post(url, json={**consent, 'consent_version': 'outdated'}, headers={'X-Patient': 'p1'}).status_code == 409
    response = client.post(url, json=consent, headers={'X-Patient': 'p1'})
    assert response.status_code == 201
    session_id = response.json()['id']
    assert response.json()['status'] == 'pending_connection'
    assert client.get(f'{url}/{session_id}', headers={'X-Patient': 'p1'}).status_code == 200
    assert client.get(f'{url}/{session_id}', headers={'X-Patient': 'p2'}).status_code == 404


def test_webhook_validates_binding_and_is_idempotent(system):
    client, session_factory = system
    response = client.post('/v1/orientation/sessions', headers={'X-Patient': 'p1'},
                           json={'consent_version': 'test-v1', 'audio_consent': True, 'camera_confirmed': True})
    session_id = response.json()['id']
    event = {'type': 'post_call_transcription', 'event_timestamp': 100000,
             'data': {'agent_id': AGENT, 'conversation_id': 'conv-synthetic',
                      'transcript': [{'role': 'user', 'message': 'síntoma ficticio'}]}}
    body = json.dumps(event).encode()
    url = '/v1/webhooks/elevenlabs'
    assert client.post(url, content=body).status_code == 401
    assert client.post(url, content=body, headers={'ElevenLabs-Signature': signed(body)}).status_code == 404
    # Binding is performed by trusted provider integration, never from client input.
    with session_factory() as db:
        db.get(OrientationSession, session_id).provider_conversation_id = 'conv-synthetic'
        db.commit()
    wrong_agent = json.dumps({**event, 'data': {**event['data'], 'agent_id': 'other'}}).encode()
    assert client.post(url, content=wrong_agent, headers={'ElevenLabs-Signature': signed(wrong_agent)}).status_code == 400
    assert client.post(url, content=body, headers={'ElevenLabs-Signature': signed(body, secret='wrong')}).status_code == 401
    assert client.post(url, content=body, headers={'ElevenLabs-Signature': signed(body)}).status_code == 200
    assert client.post(url, content=body, headers={'ElevenLabs-Signature': signed(body)}).status_code == 200
    changed = json.dumps({**event, 'data': {**event['data'], 'transcript': []}}).encode()
    assert client.post(url, content=changed, headers={'ElevenLabs-Signature': signed(changed)}).status_code == 409
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OrientationEvent)) == 1
    assert client.get(f'/v1/orientation/sessions/{session_id}', headers={'X-Patient': 'p1'}).json()['status'] == 'transcript_received'


def test_webhook_fails_closed_when_not_configured():
    app = FastAPI()
    app.include_router(create_router(lambda: None, lambda: None))
    with TestClient(app) as client:
        assert client.post('/v1/webhooks/elevenlabs', content=b'{}').status_code == 503


def test_openai_draft_uses_no_storage_and_validates_schema():
    valid = {'summary': 'Relato ficticio', 'possible_causes': ['Posibilidad a revisar'],
             'missing_information': [], 'suggested_specialties': ['Medicina familiar'], 'urgency': 'unknown'}

    def handler(request):
        sent = json.loads(request.content)
        assert sent['store'] is False
        assert sent['text']['format']['strict'] is True
        assert sent['input'] == 'Síntoma ficticio'
        return httpx.Response(200, json={'status': 'completed', 'output': [
            {'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(valid)}]}
        ]})

    provider = OpenAIOrienter('test-key', 'test-model', transport=httpx.MockTransport(handler))
    draft = asyncio.run(provider.create_draft('Síntoma ficticio'))
    assert draft.summary == valid['summary']
    assert draft.urgency == 'unknown'


def test_openai_fails_closed_on_refusal_failure_and_invalid_output():
    with pytest.raises(ProviderNotConfigured):
        asyncio.run(OpenAIOrienter().create_draft('Síntoma ficticio'))

    def run(response):
        provider = OpenAIOrienter('test-key', 'test-model', transport=httpx.MockTransport(lambda request: response))
        return asyncio.run(provider.create_draft('Síntoma ficticio'))

    with pytest.raises(ProviderUnavailable):
        run(httpx.Response(503))
    with pytest.raises(ProviderRefusal):
        run(httpx.Response(200, json={'status': 'completed', 'output': [
            {'type': 'message', 'content': [{'type': 'refusal', 'refusal': 'No'}]}]}))
    with pytest.raises(InvalidProviderOutput):
        run(httpx.Response(200, json={'status': 'incomplete', 'output': []}))
    with pytest.raises(InvalidProviderOutput):
        run(httpx.Response(200, json={'status': 'completed', 'output': [
            {'type': 'message', 'content': [{'type': 'output_text', 'text': '{"summary": "sin contrato"}'}]}]}))


def test_openai_timeout_is_a_provider_failure():
    def timeout(request):
        raise httpx.ReadTimeout('synthetic timeout', request=request)
    provider = OpenAIOrienter('test-key', 'test-model', transport=httpx.MockTransport(timeout))
    with pytest.raises(ProviderUnavailable):
        asyncio.run(provider.create_draft('Síntoma ficticio'))


@pytest.mark.parametrize('summary', ['   ', '\n\t', '\u2003'])
def test_openai_rejects_summary_without_visible_text(summary):
    result = {'summary': summary, 'possible_causes': [], 'missing_information': [],
              'suggested_specialties': [], 'urgency': 'unknown'}
    response = {'status': 'completed', 'output': [{'type': 'message', 'content': [
        {'type': 'output_text', 'text': json.dumps(result)}]}]}
    provider = OpenAIOrienter('test-key', 'test-model', transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json=response)))
    with pytest.raises(InvalidProviderOutput):
        asyncio.run(provider.create_draft('Dolor ficticio'))
