from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qs, urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore', hide_input_in_errors=True)
    app_env: Literal['development', 'test', 'production'] = 'development'
    database_url: str = 'sqlite:///./medishi.db'
    postgres_pool_mode: Literal['session', 'transaction'] = 'session'
    jwt_secret: str
    jwt_issuer: str = 'medishi-api'
    jwt_audience: str = 'medishi-mobile'
    access_token_minutes: int = 15
    sms_provider: Literal['mock', 'twilio', 'disabled'] = 'disabled'
    google_web_client_id: str = ''
    orientation_consent_version: str = ''
    elevenlabs_api_key: str = ''
    elevenlabs_agent_id: str = ''
    elevenlabs_webhook_secret: str = ''
    openai_api_key: str = ''
    openai_model: str = ''
    mock_sms_code: str = '123456'
    twilio_account_sid: str = ''
    twilio_auth_token: str = ''
    twilio_verify_service_sid: str = ''

    @model_validator(mode='after')
    def validate_security(self):
        if len(self.jwt_secret) < 32:
            raise ValueError('JWT_SECRET debe tener al menos 32 caracteres')
        if not 1 <= self.access_token_minutes <= 60:
            raise ValueError('ACCESS_TOKEN_MINUTES debe estar entre 1 y 60')
        url = urlparse(self.database_url)
        if url.scheme != 'sqlite':
            query = parse_qs(url.query)
            if url.scheme != 'postgresql+psycopg' or query.get('sslmode') != ['verify-full'] or not query.get('sslrootcert'):
                raise ValueError('PostgreSQL requiere TLS verify-full y certificado CA')
        if self.app_env == 'production':
            if self.sms_provider == 'mock':
                raise ValueError('Producción no permite SMS simulado')
            if self.sms_provider == 'disabled' and not self.google_web_client_id:
                raise ValueError('Configure Google si SMS está desactivado')
            if url.scheme != 'postgresql+psycopg':
                raise ValueError('Producción requiere PostgreSQL')
            if 'replace-with' in self.jwt_secret:
                raise ValueError('Cambie el secreto de ejemplo')
        if self.sms_provider == 'twilio' and not all((self.twilio_account_sid, self.twilio_auth_token, self.twilio_verify_service_sid)):
            raise ValueError('Faltan credenciales de Twilio Verify')
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
