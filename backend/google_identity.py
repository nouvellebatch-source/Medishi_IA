"""Verificación del ID token con la biblioteca oficial de Google."""
from google.auth.transport.requests import Request
from google.oauth2 import id_token


def verified_subject(token: str, client_id: str) -> str:
    claims = id_token.verify_oauth2_token(token, Request(), audience=client_id)
    if claims.get('iss') not in ('accounts.google.com', 'https://accounts.google.com'):
        raise ValueError('Emisor inválido')
    subject = claims.get('sub')
    if not isinstance(subject, str) or not subject or len(subject) > 255:
        raise ValueError('Identidad inválida')
    return subject
