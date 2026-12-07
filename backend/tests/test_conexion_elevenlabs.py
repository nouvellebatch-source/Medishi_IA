import asyncio
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.models import Base, Patient
from backend.features.orientacion.api import create_router
from backend.features.orientacion import application
from backend.features.orientacion.infrastructure.elevenlabs import (
    ConnectionUnavailable, ElevenLabsConnectionProvider,
)
from backend.features.orientacion.infrastructure.models import OrientationSession

AGENT = 'agent-synthetic'
URL = 'wss://api.elevenlabs.io/v1/convai/conversation?agent_id=agent-synthetic&conversation_signature=fake'


def provider_with(payload):
    def handler(request):
        assert request.url.path == '/v1/convai/conversation/get-signed-url'
        assert request.url.params['include_conversation_id'] == 'true'
        assert request.headers['xi-api-key'] == 'fake-key'
        return httpx.Response(200, json=payload)
    return ElevenLabsConnectionProvider('fake-key', AGENT, transport=httpx.MockTransport(handler))


def test_adapter_accepts_only_expected_provider_response():
    result = asyncio.run(provider_with({'conversation_id': 'conv-fake', 'signed_url': URL}).create_connection())
    assert result.conversation_id == 'conv-fake'
    for payload in [
        {'signed_url': URL},
        {'conversation_id': 'conv-fake', 'signed_url': URL.replace('api.elevenlabs.io', 'attacker.invalid')},
        {'conversation_id': 'conv-fake', 'signed_url': URL.replace(AGENT, 'agent-other')},
        {'conversation_id': 'conv-fake', 'signed_url': URL.replace('conversation_signature=fake', 'conversation_signature=')},
    ]:
        with pytest.raises(ConnectionUnavailable):
            asyncio.run(provider_with(payload).create_connection())


@pytest.fixture
def system():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add_all([Patient(id='p1', phone='+573000000011', name='Prueba uno', active=True),
                    Patient(id='p2', phone='+573000000012', name='Prueba dos', active=True)])
        db.commit()

    def db_dependency():
        with factory() as db:
            yield db

    def patient(x_patient: str = Header(default='')):
        if x_patient not in ('p1', 'p2'):
            raise HTTPException(401)
        return SimpleNamespace(id=x_patient)

    provider = provider_with({'conversation_id': 'conv-fake', 'signed_url': URL})
    app = FastAPI()
    app.include_router(create_router(patient, db_dependency, consent_version='v1',
                                    elevenlabs_agent_id=AGENT, elevenlabs_webhook_secret='fake-secret',
                                    connection_provider=provider))
    with TestClient(app) as client:
        yield client, factory, provider
    engine.dispose()


def create_session(client):
    response = client.post('/v1/orientation/sessions', headers={'X-Patient': 'p1'},
                           json={'consent_version': 'v1', 'audio_consent': True, 'camera_confirmed': True})
    assert response.status_code == 201
    return response.json()['id']


def test_connection_is_owned_single_use_and_never_client_bound(system):
    client, factory, _ = system
    session_id = create_session(client)
    url = f'/v1/orientation/sessions/{session_id}/connection'
    assert client.post(url, json={}).status_code == 401
    assert client.post(url, headers={'X-Patient': 'p2'}, json={}).status_code == 404
    assert client.post(url, headers={'X-Patient': 'p1'}, json={'conversation_id': 'forged'}).status_code == 422
    response = client.post(url, headers={'X-Patient': 'p1'}, json={})
    assert response.status_code == 200
    assert response.json() == {'signed_url': URL}
    assert response.headers['cache-control'] == 'no-store'
    assert client.post(url, headers={'X-Patient': 'p1'}, json={}).status_code == 409
    with factory() as db:
        row = db.get(OrientationSession, session_id)
        assert row.provider_conversation_id == 'conv-fake'
        assert row.status == 'connected'


def test_failed_provider_does_not_bind_and_releases_reservation(system):
    client, factory, provider = system
    session_id = create_session(client)
    provider.transport = httpx.MockTransport(lambda _: httpx.Response(200, json={'signed_url': URL}))
    response = client.post(f'/v1/orientation/sessions/{session_id}/connection',
                           headers={'X-Patient': 'p1'}, json={})
    assert response.status_code == 503
    with factory() as db:
        row = db.get(OrientationSession, session_id)
        assert row.provider_conversation_id is None
        assert row.status == 'pending_connection'


def test_duplicate_provider_conversation_is_not_reassigned(system):
    client, factory, _ = system
    first, second = create_session(client), create_session(client)
    def connect(identifier):
        return client.post(f'/v1/orientation/sessions/{identifier}/connection',
                           headers={'X-Patient': 'p1'}, json={})
    assert connect(first).status_code == 200
    assert connect(second).status_code == 503
    with factory() as db:
        assert db.get(OrientationSession, first).provider_conversation_id == 'conv-fake'
        second_row = db.get(OrientationSession, second)
        assert second_row.provider_conversation_id is None
        assert second_row.status == 'pending_connection'


def test_signed_webhook_matches_connection_created_by_server(system):
    client, _, _ = system
    session_id = create_session(client)
    assert client.post(f'/v1/orientation/sessions/{session_id}/connection',
                       headers={'X-Patient': 'p1'}, json={}).status_code == 200
    event = {'type': 'post_call_transcription', 'event_timestamp': 123456,
             'data': {'agent_id': AGENT, 'conversation_id': 'conv-fake',
                      'transcript': [{'role': 'user', 'message': 'Síntoma ficticio'}]}}
    payload = json.dumps(event).encode()
    timestamp = str(int(time.time()))
    digest = hmac.new(b'fake-secret', timestamp.encode() + b'.' + payload, hashlib.sha256).hexdigest()
    response = client.post('/v1/webhooks/elevenlabs', content=payload,
                           headers={'ElevenLabs-Signature': f't={timestamp},v0={digest}'})
    assert response.status_code == 200
    assert client.get(f'/v1/orientation/sessions/{session_id}', headers={'X-Patient': 'p1'}).json()['status'] == 'transcript_received'


def test_atomic_claim_prevents_concurrent_provider_calls(tmp_path):
    engine = create_engine(f'sqlite:///{tmp_path / "db.sqlite"}')
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add(Patient(id='p1', phone='+573000000013', name='Prueba', active=True))
        db.commit()
        session_id = application.start_session(db, 'p1', 'v1').id

    class BlockingProvider:
        configured = True
        calls = 0

        async def create_connection(self):
            self.calls += 1
            started.set()
            await release.wait()
            return SimpleNamespace(conversation_id='conv-atomic', signed_url=URL)

    async def run():
        nonlocal started, release
        started, release = asyncio.Event(), asyncio.Event()
        provider = BlockingProvider()
        with factory() as first, factory() as second:
            initial = asyncio.create_task(application.connect_session(first, 'p1', session_id, 'v1', provider))
            await started.wait()
            with pytest.raises(application.ConnectionConflict):
                await application.connect_session(second, 'p1', session_id, 'v1', provider)
            release.set()
            assert await initial == URL
            assert provider.calls == 1
    started = release = None
    asyncio.run(run())
    engine.dispose()
