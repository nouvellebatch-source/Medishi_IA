"""Consultas de identidad y adaptadores del módulo de acceso."""
import hmac

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.models import GoogleIdentity, Patient


def find_active_by_phone(db: Session, phone: str) -> Patient | None:
    return db.scalar(select(Patient).where(Patient.phone == phone, Patient.active.is_(True)))


def find_active_by_subject(db: Session, subject: str) -> Patient | None:
    identity = db.get(GoogleIdentity, subject)
    patient = db.get(Patient, identity.patient_id) if identity else None
    return patient if patient and patient.active else None


def sms_provider(config: Settings):
    return MockSms(config.mock_sms_code) if config.sms_provider == 'mock' else TwilioVerify(config)


class MockSms:
    def __init__(self, code: str):
        self.code = code

    async def start(self, phone: str) -> None:
        pass

    async def check(self, phone: str, code: str) -> bool:
        return hmac.compare_digest(self.code, code)


class TwilioVerify:
    def __init__(self, config: Settings):
        self.config = config

    async def _post(self, path: str, data: dict) -> dict:
        url = f'https://verify.twilio.com/v2/Services/{self.config.twilio_verify_service_sid}/{path}'
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, data=data, auth=(self.config.twilio_account_sid, self.config.twilio_auth_token))
            response.raise_for_status()
            return response.json()

    async def start(self, phone: str) -> None:
        await self._post('Verifications', {'To': phone, 'Channel': 'sms', 'Locale': 'es'})

    async def check(self, phone: str, code: str) -> bool:
        result = await self._post('VerificationCheck', {'To': phone, 'Code': code})
        return result.get('status') == 'approved'
