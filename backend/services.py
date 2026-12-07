from datetime import datetime, timedelta, timezone
import jwt
from backend.config import Settings
from backend.domain import AppointmentRepository


def issue_token(patient_id: str, config: Settings) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({'sub': patient_id, 'iss': config.jwt_issuer, 'aud': config.jwt_audience, 'iat': now, 'exp': now + timedelta(minutes=config.access_token_minutes)}, config.jwt_secret, algorithm='HS256')


def read_token(token: str, config: Settings) -> str:
    data = jwt.decode(token, config.jwt_secret, algorithms=['HS256'], audience=config.jwt_audience, issuer=config.jwt_issuer, options={'require': ['sub', 'iss', 'aud', 'iat', 'exp']})
    return data['sub']


def reserve_slot(repository: AppointmentRepository, slot_id: str, patient_id: str) -> str | None:
    return repository.book(slot_id, patient_id)
