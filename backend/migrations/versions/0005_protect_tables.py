"""Aísla las tablas de Medishi de los roles de la Data API en PostgreSQL."""
from alembic import op

revision = '0005_protect_tables'
down_revision = '0004_orientation'

TABLES = (
    'alembic_version', 'patients', 'slots', 'specialties', 'professionals',
    'appointments', 'clinical_records', 'prescriptions', 'privacy_preferences',
    'google_identities', 'orientation_sessions', 'orientation_events',
)


def upgrade():
    if op.get_context().dialect.name != 'postgresql':
        return

    tables = ', '.join(TABLES)
    for table in TABLES:
        op.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
    op.execute(f'REVOKE ALL PRIVILEGES ON TABLE {tables} FROM PUBLIC')
    op.execute(f'''
        DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE {tables} FROM ' || quote_ident(role_name);
                END IF;
            END LOOP;
        END $$
    ''')


def downgrade():
    raise RuntimeError('Para revertir esta migración restaure un respaldo verificado.')
