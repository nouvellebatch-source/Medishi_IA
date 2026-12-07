from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.models import Base


class OrientationSession(Base):
    __tablename__ = 'orientation_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.id'), index=True)
    consent_version: Mapped[str] = mapped_column(String(64))
    audio_consent: Mapped[bool] = mapped_column(Boolean)
    camera_confirmed: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provider_conversation_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default='pending_connection')


class OrientationEvent(Base):
    __tablename__ = 'orientation_events'
    __table_args__ = (UniqueConstraint('session_id', 'event_type', 'event_timestamp', name='uq_orientation_event'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey('orientation_sessions.id'), index=True)
    event_type: Mapped[str] = mapped_column(String(64))
    event_timestamp: Mapped[int] = mapped_column(BigInteger)
    payload_hash: Mapped[str] = mapped_column(String(64))
    transcript_json: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OrientationDraftRecord(Base):
    __tablename__ = 'orientation_drafts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey('orientation_sessions.id'), unique=True, index=True)
    event_id: Mapped[str] = mapped_column(ForeignKey('orientation_events.id'))
    status: Mapped[str] = mapped_column(String(32))
    draft_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
