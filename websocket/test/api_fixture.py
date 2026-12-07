"""Serve the project's actual authentication and orientation routes with synthetic patients."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
test_dir = tempfile.TemporaryDirectory(prefix='medishi-ws-')
test_database = (Path(test_dir.name) / 'test.sqlite').as_posix()
os.environ.update(
    APP_ENV='test', DATABASE_URL=f'sqlite:///{test_database}',
    JWT_SECRET=secrets.token_hex(32), SMS_PROVIDER='mock', MOCK_SMS_CODE='123456',
    ORIENTATION_CONSENT_VERSION='prueba-v1', ELEVENLABS_API_KEY='', ELEVENLABS_AGENT_ID='',
)

import httpx
import uvicorn
from fastapi import FastAPI
from backend.database import SessionLocal, engine, get_db
from backend.features.auth.presentation import current_patient, router as auth
from backend.features.orientacion.api import create_router
from backend.features.orientacion.infrastructure.elevenlabs import ElevenLabsConnectionProvider
from backend.models import Base, Patient


def synthetic_grant(request):
    assert request.url.params['include_conversation_id'] == 'true'
    conversation = str(uuid4())
    return httpx.Response(200, json={
        'conversation_id': conversation,
        'signed_url': 'wss://api.elevenlabs.io/v1/convai/conversation?agent_id=synthetic'
                      '&conversation_signature=' + conversation,
    })


def main():
    provider = ElevenLabsConnectionProvider('synthetic', 'synthetic', transport=httpx.MockTransport(synthetic_grant))
    app = FastAPI()
    app.include_router(auth)
    app.include_router(create_router(current_patient, get_db, consent_version='prueba-v1',
                                     elevenlabs_agent_id='synthetic', elevenlabs_webhook_secret='fake-secret',
                                     connection_provider=provider))
    with engine.connect(), socket.socket() as listener:
        Base.metadata.create_all(engine)
        with SessionLocal.begin() as db:
            for ix in (1, 2):
                db.add(Patient(id=f'p{ix}', phone=f'+57300000000{ix}', name='Paciente de prueba', active=True))
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        print(json.dumps({'port': listener.getsockname()[1]}), flush=True)
        config = uvicorn.Config(app, access_log=False, log_level='error')
        asyncio.run(uvicorn.Server(config).serve(sockets=[listener]))


if __name__ == '__main__':
    main()
