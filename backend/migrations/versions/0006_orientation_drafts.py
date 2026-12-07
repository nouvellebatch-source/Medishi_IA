"""Borradores privados para revisión profesional."""
from alembic import op
import sqlalchemy as sa

revision = '0006_orientation_drafts'
down_revision = '0005_protect_tables'


def upgrade():
    op.create_table(
        'orientation_drafts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('session_id', sa.String(36), sa.ForeignKey('orientation_sessions.id'), nullable=False),
        sa.Column('event_id', sa.String(36), sa.ForeignKey('orientation_events.id'), nullable=False),
        sa.Column('status', sa.String(32), nullable=False),
        sa.Column('draft_json', sa.Text(), nullable=True),
        sa.Column('processing_consent_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_orientation_drafts_session_id', 'orientation_drafts', ['session_id'], unique=True)
    if op.get_context().dialect.name == 'postgresql':
        op.execute('ALTER TABLE orientation_drafts ENABLE ROW LEVEL SECURITY')
        op.execute('REVOKE ALL PRIVILEGES ON TABLE orientation_drafts FROM PUBLIC')
        op.execute("""
            DO $$ DECLARE role_name text; BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE orientation_drafts FROM ' || quote_ident(role_name);
                END IF;
            END LOOP; END $$
        """)


def downgrade():
    raise RuntimeError('Para revertir esta migración restaure un respaldo verificado.')
