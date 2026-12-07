"""Esquema inicial del prototipo y reconocimiento de bases anteriores."""
from alembic import context, op
import sqlalchemy as sa

revision = '0001_initial'
down_revision = None


def upgrade():
    if not context.is_offline_mode():
        inspector = sa.inspect(op.get_bind())
        tables = set(inspector.get_table_names())
        baseline = {
            'patients': {'id', 'phone', 'name', 'active'},
            'slots': {'id', 'starts_at', 'specialty', 'patient_id'},
        }
        existing = baseline.keys() & tables
        if existing:
            if existing != baseline.keys() or any(
                {column['name'] for column in inspector.get_columns(table)} != columns
                for table, columns in baseline.items()
            ):
                raise RuntimeError('El esquema previo no coincide con la versión inicial de Medishi.')
            return

    op.create_table('patients',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('phone', sa.String(16), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
    )
    op.create_index('ix_patients_phone', 'patients', ['phone'], unique=True)
    op.create_table('slots',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('specialty', sa.String(100), nullable=False),
        sa.Column('patient_id', sa.String(36), sa.ForeignKey('patients.id')),
    )
    op.create_index('ix_slots_patient_id', 'slots', ['patient_id'])


def downgrade():
    raise RuntimeError('Para revertir esta migración restaure un respaldo verificado.')
