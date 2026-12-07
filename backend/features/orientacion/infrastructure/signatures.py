"""Valida el formato t=...,v0=... de ElevenLabs sobre el cuerpo original."""
import hashlib
import hmac
import re
import time

from backend.features.orientacion.domain import InvalidSignature

_DIGEST = re.compile(r'^[0-9a-f]{64}$')


def verify_elevenlabs_signature(body: bytes, header: str, secret: str, *, now: int | None = None) -> None:
    if not secret or not header:
        raise InvalidSignature
    parts = {}
    for item in header.split(','):
        key, sep, value = item.strip().partition('=')
        if not sep or key in parts:
            raise InvalidSignature
        parts[key] = value
    timestamp, signature = parts.get('t', ''), parts.get('v0', '')
    if not timestamp.isascii() or not timestamp.isdigit() or len(timestamp) > 12 or not _DIGEST.fullmatch(signature):
        raise InvalidSignature
    current = int(time.time()) if now is None else now
    sent_at = int(timestamp)
    # El SDK oficial tolera 30 minutos de antigüedad; también limitamos el futuro.
    if sent_at < current - 1800 or sent_at > current + 300:
        raise InvalidSignature
    expected = hmac.new(secret.encode('utf-8'), timestamp.encode('ascii') + b'.' + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise InvalidSignature
