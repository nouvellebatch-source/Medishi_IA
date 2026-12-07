import os
from datetime import datetime, timedelta, timezone

os.environ['APP_ENV'] = 'test'
os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['JWT_SECRET'] = 'test-only-secret-abcdefghijklmnopqrstuvwxyz'
os.environ['SMS_PROVIDER'] = 'mock'
os.environ['MOCK_SMS_CODE'] = '123456'

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import get_db
from backend.main import app, config
from backend.models import Base, ClinicalRecord, GoogleIdentity, Patient, Prescription, Slot


@pytest.fixture
def client():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as db:
        db.add_all([Patient(id='p1', phone='+573000000001', name='Ana Prueba', active=True),
                    Patient(id='p2', phone='+573000000002', name='Luis Ejemplo', active=True),
                    GoogleIdentity(subject='google-demo-subject', patient_id='p1'),
                    ClinicalRecord(id='record1', patient_id='p1', recorded_at=datetime.now(timezone.utc),
                                   title='Registro ficticio', description='Dato de prueba'),
                    Prescription(id='rx1', patient_id='p1', issued_at=datetime.now(timezone.utc),
                                 title='Receta ficticia', description='Dato de prueba'),
                    Slot(id='s1', specialty='Medicina general', starts_at=datetime.now(timezone.utc) + timedelta(days=1)),
                    Slot(id='old', specialty='Pasado', starts_at=datetime.now(timezone.utc) - timedelta(days=1))])
        db.commit()
    def override():
        with Session() as db:
            yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def token(client, phone):
    result = client.post('/v1/auth/sms/verify', json={'phone': phone, 'code': '123456'})
    assert result.status_code == 200
    return {'Authorization': 'Bearer ' + result.json()['access_token']}


def test_authentication_and_signature_guard(client):
    assert client.get('/v1/me').status_code == 401
    assert client.post('/v1/auth/sms/verify', json={'phone': '+573000000001', 'code': '999999'}).status_code == 401
    assert client.post('/v1/auth/sms/verify', json={'phone': '+573000000099', 'code': '123456'}).status_code == 401
    headers = token(client, '+573000000001')
    assert client.get('/v1/me', headers=headers).json()['name'] == 'Ana Prueba'
    forged = jwt.encode({'sub': 'p1', 'iss': config.jwt_issuer, 'aud': config.jwt_audience, 'iat': datetime.now(timezone.utc), 'exp': datetime.now(timezone.utc) + timedelta(minutes=5)}, 'wrong-key-abcdefghijklmnopqrstuvwxyz', algorithm='HS256')
    assert client.get('/v1/me', headers={'Authorization': f'Bearer {forged}'}).status_code == 401
    expired = jwt.encode({'sub': 'p1', 'iss': config.jwt_issuer, 'aud': config.jwt_audience, 'iat': datetime.now(timezone.utc) - timedelta(minutes=3), 'exp': datetime.now(timezone.utc) - timedelta(minutes=2)}, config.jwt_secret, algorithm='HS256')
    assert client.get('/v1/me', headers={'Authorization': f'Bearer {expired}'}).status_code == 401


def test_booking_is_exclusive_and_private(client):
    first = token(client, '+573000000001')
    second = token(client, '+573000000002')
    assert [s['id'] for s in client.get('/v1/slots', headers=first).json()] == ['s1']
    assert client.post('/v1/appointments/s1', headers=first).status_code == 201
    assert client.post('/v1/appointments/s1', headers=second).status_code == 409
    assert client.post('/v1/appointments/old', headers=second).status_code == 409
    assert len(client.get('/v1/appointments', headers=first).json()) == 1
    assert client.get('/v1/appointments', headers=second).json() == []


def test_cancel_releases_slot_and_preserves_ownership(client):
    first = token(client, '+573000000001')
    second = token(client, '+573000000002')
    booked = client.post('/v1/appointments', headers=first, json={'slot_id': 's1'})
    appointment = booked.json()['appointment_id']
    assert client.post(f'/v1/appointments/{appointment}/cancel', headers=second).status_code == 404
    assert client.post(f'/v1/appointments/{appointment}/cancel', headers=first).json()['status'] == 'cancelled'
    assert client.post('/v1/appointments', headers=second, json={'slot_id': 's1'}).status_code == 201
    assert client.get(f'/v1/appointments/{appointment}', headers=second).status_code == 404


def test_preferences_and_records_are_patient_scoped(client):
    first = token(client, '+573000000001')
    second = token(client, '+573000000002')
    preferences = {'appointment_reminders': True, 'document_alerts': False}
    assert client.put('/v1/me/privacy', headers=first, json=preferences).json() == preferences
    assert client.get('/v1/me/privacy', headers=second).json()['appointment_reminders'] is False
    assert client.get('/v1/clinical-records/missing', headers=first).status_code == 404
    assert client.get('/v1/prescriptions/missing', headers=second).status_code == 404
    assert client.get('/v1/clinical-records/record1', headers=first).status_code == 200
    assert client.get('/v1/clinical-records/record1', headers=second).status_code == 404
    assert client.get('/v1/prescriptions/rx1', headers=first).status_code == 200
    assert client.get('/v1/prescriptions/rx1', headers=second).status_code == 404


def test_production_rejects_mock_and_insecure_database():
    from pydantic import ValidationError
    from backend.config import Settings
    with pytest.raises(ValidationError):
        Settings(app_env='production', jwt_secret='a' * 40, sms_provider='mock', database_url='sqlite:///unsafe.db')


def test_google_requires_verified_and_prelinked_identity(client, monkeypatch):
    from backend.features.auth import presentation as auth
    monkeypatch.setattr(auth.config, 'google_web_client_id', 'example.apps.googleusercontent.com')
    monkeypatch.setattr(auth, 'verified_subject', lambda token, audience: 'google-demo-subject')
    response = client.post('/v1/auth/google', json={'id_token': 'signed-token'})
    assert response.status_code == 200
    headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
    assert client.get('/v1/me', headers=headers).json()['name'] == 'Ana Prueba'
    monkeypatch.setattr(auth, 'verified_subject', lambda token, audience: 'unknown-subject')
    assert client.post('/v1/auth/google', json={'id_token': 'signed-token'}).status_code == 403
    def invalid(token, audience):
        raise ValueError('invalid signature or audience')
    monkeypatch.setattr(auth, 'verified_subject', invalid)
    assert client.post('/v1/auth/google', json={'id_token': 'wrong-token'}).status_code == 401


def test_google_verifier_checks_audience_and_issuer(monkeypatch):
    from backend import google_identity
    def verify(token, request, audience):
        assert audience == 'web-client'
        return {'iss': 'https://accounts.google.com', 'sub': 'google-user'}
    monkeypatch.setattr(google_identity.id_token, 'verify_oauth2_token', verify)
    assert google_identity.verified_subject('token', 'web-client') == 'google-user'
    monkeypatch.setattr(google_identity.id_token, 'verify_oauth2_token',
                        lambda token, request, audience: {'iss': 'https://other.example', 'sub': 'google-user'})
    with pytest.raises(ValueError):
        google_identity.verified_subject('token', 'web-client')


def test_sms_can_be_disabled(client, monkeypatch):
    import backend.main as main
    monkeypatch.setattr(main.config, 'sms_provider', 'disabled')
    assert client.post('/v1/auth/sms/start', json={'phone': '+573000000001'}).status_code == 503
    assert client.post('/v1/auth/sms/verify', json={'phone': '+573000000001', 'code': '123456'}).status_code == 503


def test_orientation_routes_are_mounted_and_fail_closed_without_configuration(client):
    body = {'consent_version': 'v1', 'audio_consent': True, 'camera_confirmed': True}
    assert client.post('/v1/orientation/sessions', json=body).status_code == 401
    headers = token(client, '+573000000001')
    assert client.post('/v1/orientation/sessions', json=body, headers=headers).status_code == 503
    assert client.post('/v1/webhooks/elevenlabs', content=b'{}').status_code == 503
