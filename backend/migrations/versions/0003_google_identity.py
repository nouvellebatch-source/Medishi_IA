"""Vinculación de Google a pacientes previamente identificados."""
from alembic import op
import sqlalchemy as sa

revision = '0003_google_identity'
down_revision = '0002_mvp_crud'


def upgrade():
    op.create_table(
        'google_identities',
        sa.Column('subject', sa.String(255), primary_key=True),
        sa.Column('patient_id', sa.String(36), sa.ForeignKey('patients.id'), nullable=False),
    )
    op.create_index('ix_google_identities_patient_id', 'google_identities', ['patient_id'], unique=True)


def downgrade():
    raise RuntimeError('Para revertir esta migración restaure un respaldo verificado.')
