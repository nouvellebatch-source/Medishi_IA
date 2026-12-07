"""Sesiones de orientación y recepción idempotente de eventos."""
from alembic import op
import sqlalchemy as sa

revision = '0004_orientation'
down_revision = '0003_google_identity'


def upgrade():
    op.create_table(
        'orientation_sessions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('patient_id', sa.String(36), sa.ForeignKey('patients.id'), nullable=False),
        sa.Column('consent_version', sa.String(64), nullable=False),
        sa.Column('audio_consent', sa.Boolean(), nullable=False),
        sa.Column('camera_confirmed', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('provider_conversation_id', sa.String(255), unique=True, nullable=True),
        sa.Column('status', sa.String(32), nullable=False),
    )
    op.create_index('ix_orientation_sessions_patient_id', 'orientation_sessions', ['patient_id'])
    op.create_table(
        'orientation_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('session_id', sa.String(36), sa.ForeignKey('orientation_sessions.id'), nullable=False),
        sa.Column('event_type', sa.String(64), nullable=False),
        sa.Column('event_timestamp', sa.BigInteger(), nullable=False),
        sa.Column('payload_hash', sa.String(64), nullable=False),
        sa.Column('transcript_json', sa.Text(), nullable=False),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('session_id', 'event_type', 'event_timestamp', name='uq_orientation_event'),
    )
    op.create_index('ix_orientation_events_session_id', 'orientation_events', ['session_id'])


def downgrade():
    raise RuntimeError('Para revertir esta migración restaure un respaldo verificado.')
