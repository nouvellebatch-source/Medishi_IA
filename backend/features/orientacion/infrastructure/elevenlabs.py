"""Petición de URL de un solo uso, exclusivamente desde el servidor."""
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import httpx


class ConnectionUnavailable(Exception):
    pass


@dataclass(frozen=True)
class ProviderConnection:
    conversation_id: str
    signed_url: str


class ElevenLabsConnectionProvider:
    def __init__(self, api_key: str = '', agent_id: str = '', *, transport=None):
        self.api_key = api_key
        self.agent_id = agent_id
        self.transport = transport

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.agent_id)

    async def create_connection(self) -> ProviderConnection:
        if not self.configured:
            raise ConnectionUnavailable
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=10, follow_redirects=False) as client:
                response = await client.get(
                    'https://api.elevenlabs.io/v1/convai/conversation/get-signed-url',
                    params={'agent_id': self.agent_id, 'include_conversation_id': 'true'},
                    headers={'xi-api-key': self.api_key},
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError):
            raise ConnectionUnavailable from None
        if not isinstance(payload, dict):
            raise ConnectionUnavailable
        conversation_id, signed_url = payload.get('conversation_id'), payload.get('signed_url')
        if not isinstance(conversation_id, str) or not 1 <= len(conversation_id) <= 255:
            raise ConnectionUnavailable
        if not isinstance(signed_url, str) or len(signed_url) > 8192:
            raise ConnectionUnavailable
        try:
            parsed = urlsplit(signed_url)
            query = parse_qs(parsed.query, keep_blank_values=True)
            valid = (parsed.scheme == 'wss' and parsed.hostname == 'api.elevenlabs.io'
                     and parsed.port in (None, 443) and not parsed.username and not parsed.password
                     and not parsed.fragment and parsed.path == '/v1/convai/conversation'
                     and query.get('agent_id') == [self.agent_id]
                     and len(query.get('conversation_signature', [])) == 1
                     and bool(query['conversation_signature'][0]))
        except ValueError:
            valid = False
        if not valid:
            raise ConnectionUnavailable
        return ProviderConnection(conversation_id=conversation_id, signed_url=signed_url)
