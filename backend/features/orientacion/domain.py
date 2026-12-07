class InvalidSignature(Exception):
    """Firma inválida o fuera de tiempo."""


class InvalidEvent(Exception):
    """Evento con estructura no admitida."""


class UnknownConversation(Exception):
    """La conversación no corresponde a una sesión autorizada."""


class ConflictingEvent(Exception):
    """El mismo evento se recibió con contenido diferente."""
