"""Agenda por profesional, historial de citas y vistas de paciente."""
from alembic import op
import sqlalchemy as sa

revision = '0002_mvp_crud'
down_revision = '0001_initial'


def upgrade():
    op.create_table('specialties',
        sa.Column('id', sa.String(40), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False, unique=True),
    )
    op.create_table('professionals',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('specialty_id', sa.String(40), sa.ForeignKey('specialties.id'), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
    )
    op.create_index('ix_professionals_specialty_id', 'professionals', ['specialty_id'])
    # Una FK nullable se puede agregar sin reconstruir la tabla en ambos motores.
    op.execute('ALTER TABLE slots ADD COLUMN professional_id VARCHAR(36) REFERENCES professionals (id)')
    op.create_index('uq_slot_professional_start', 'slots', ['professional_id', 'starts_at'], unique=True)

    op.create_table('appointments',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('patient_id', sa.String(36), sa.ForeignKey('patients.id'), nullable=False),
        sa.Column('slot_id', sa.String(36), sa.ForeignKey('slots.id'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('cancelled_at', sa.DateTime(timezone=True)),
    )
    active = sa.text('cancelled_at IS NULL')
    op.create_index('uq_appointment_active_slot', 'appointments', ['slot_id'], unique=True,
                    sqlite_where=active, postgresql_where=active)
    op.create_index('ix_appointments_patient_id', 'appointments', ['patient_id'])
    op.execute('''INSERT INTO appointments (id, slot_id, patient_id, created_at)
                  SELECT id, id, patient_id, CURRENT_TIMESTAMP FROM slots WHERE patient_id IS NOT NULL''')

    for table, date_field in [('clinical_records', 'recorded_at'), ('prescriptions', 'issued_at')]:
        op.create_table(table,
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('patient_id', sa.String(36), sa.ForeignKey('patients.id'), nullable=False),
            sa.Column(date_field, sa.DateTime(timezone=True), nullable=False),
            sa.Column('title', sa.String(120), nullable=False),
            sa.Column('description', sa.String(1000), nullable=False),
        )
        op.create_index(f'ix_{table}_patient_id', table, ['patient_id'])
    op.create_table('privacy_preferences',
        sa.Column('patient_id', sa.String(36), sa.ForeignKey('patients.id'), primary_key=True),
        sa.Column('appointment_reminders', sa.Boolean(), nullable=False),
        sa.Column('document_alerts', sa.Boolean(), nullable=False),
    )


def downgrade():
    raise RuntimeError('Para revertir esta migración restaure un respaldo verificado.')
