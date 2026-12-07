BEGIN;
SET LOCAL search_path TO public;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001_initial

CREATE TABLE patients (
    id VARCHAR(36) NOT NULL, 
    phone VARCHAR(16) NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    active BOOLEAN NOT NULL, 
    PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_patients_phone ON patients (phone);

CREATE TABLE slots (
    id VARCHAR(36) NOT NULL, 
    starts_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    specialty VARCHAR(100) NOT NULL, 
    patient_id VARCHAR(36), 
    PRIMARY KEY (id), 
    FOREIGN KEY(patient_id) REFERENCES patients (id)
);

CREATE INDEX ix_slots_patient_id ON slots (patient_id);

INSERT INTO alembic_version (version_num) VALUES ('0001_initial') RETURNING alembic_version.version_num;

-- Running upgrade 0001_initial -> 0002_mvp_crud

CREATE TABLE specialties (
    id VARCHAR(40) NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (name)
);

CREATE TABLE professionals (
    id VARCHAR(36) NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    specialty_id VARCHAR(40) NOT NULL, 
    active BOOLEAN NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(specialty_id) REFERENCES specialties (id)
);

CREATE INDEX ix_professionals_specialty_id ON professionals (specialty_id);

ALTER TABLE slots ADD COLUMN professional_id VARCHAR(36) REFERENCES professionals (id);

CREATE UNIQUE INDEX uq_slot_professional_start ON slots (professional_id, starts_at);

CREATE TABLE appointments (
    id VARCHAR(36) NOT NULL, 
    patient_id VARCHAR(36) NOT NULL, 
    slot_id VARCHAR(36) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    cancelled_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    FOREIGN KEY(patient_id) REFERENCES patients (id), 
    FOREIGN KEY(slot_id) REFERENCES slots (id)
);

CREATE UNIQUE INDEX uq_appointment_active_slot ON appointments (slot_id) WHERE cancelled_at IS NULL;

CREATE INDEX ix_appointments_patient_id ON appointments (patient_id);

INSERT INTO appointments (id, slot_id, patient_id, created_at)
                  SELECT id, id, patient_id, CURRENT_TIMESTAMP FROM slots WHERE patient_id IS NOT NULL;

CREATE TABLE clinical_records (
    id VARCHAR(36) NOT NULL, 
    patient_id VARCHAR(36) NOT NULL, 
    recorded_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    title VARCHAR(120) NOT NULL, 
    description VARCHAR(1000) NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(patient_id) REFERENCES patients (id)
);

CREATE INDEX ix_clinical_records_patient_id ON clinical_records (patient_id);

CREATE TABLE prescriptions (
    id VARCHAR(36) NOT NULL, 
    patient_id VARCHAR(36) NOT NULL, 
    issued_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    title VARCHAR(120) NOT NULL, 
    description VARCHAR(1000) NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(patient_id) REFERENCES patients (id)
);

CREATE INDEX ix_prescriptions_patient_id ON prescriptions (patient_id);

CREATE TABLE privacy_preferences (
    patient_id VARCHAR(36) NOT NULL, 
    appointment_reminders BOOLEAN NOT NULL, 
    document_alerts BOOLEAN NOT NULL, 
    PRIMARY KEY (patient_id), 
    FOREIGN KEY(patient_id) REFERENCES patients (id)
);

UPDATE alembic_version SET version_num='0002_mvp_crud' WHERE alembic_version.version_num = '0001_initial';

-- Running upgrade 0002_mvp_crud -> 0003_google_identity

CREATE TABLE google_identities (
    subject VARCHAR(255) NOT NULL, 
    patient_id VARCHAR(36) NOT NULL, 
    PRIMARY KEY (subject), 
    FOREIGN KEY(patient_id) REFERENCES patients (id)
);

CREATE UNIQUE INDEX ix_google_identities_patient_id ON google_identities (patient_id);

UPDATE alembic_version SET version_num='0003_google_identity' WHERE alembic_version.version_num = '0002_mvp_crud';

-- Running upgrade 0003_google_identity -> 0004_orientation

CREATE TABLE orientation_sessions (
    id VARCHAR(36) NOT NULL, 
    patient_id VARCHAR(36) NOT NULL, 
    consent_version VARCHAR(64) NOT NULL, 
    audio_consent BOOLEAN NOT NULL, 
    camera_confirmed BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    provider_conversation_id VARCHAR(255), 
    status VARCHAR(32) NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(patient_id) REFERENCES patients (id), 
    UNIQUE (provider_conversation_id)
);

CREATE INDEX ix_orientation_sessions_patient_id ON orientation_sessions (patient_id);

CREATE TABLE orientation_events (
    id VARCHAR(36) NOT NULL, 
    session_id VARCHAR(36) NOT NULL, 
    event_type VARCHAR(64) NOT NULL, 
    event_timestamp BIGINT NOT NULL, 
    payload_hash VARCHAR(64) NOT NULL, 
    transcript_json TEXT NOT NULL, 
    received_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT uq_orientation_event UNIQUE (session_id, event_type, event_timestamp), 
    FOREIGN KEY(session_id) REFERENCES orientation_sessions (id)
);

CREATE INDEX ix_orientation_events_session_id ON orientation_events (session_id);

UPDATE alembic_version SET version_num='0004_orientation' WHERE alembic_version.version_num = '0003_google_identity';

-- Running upgrade 0004_orientation -> 0005_protect_tables

ALTER TABLE alembic_version ENABLE ROW LEVEL SECURITY;

ALTER TABLE patients ENABLE ROW LEVEL SECURITY;

ALTER TABLE slots ENABLE ROW LEVEL SECURITY;

ALTER TABLE specialties ENABLE ROW LEVEL SECURITY;

ALTER TABLE professionals ENABLE ROW LEVEL SECURITY;

ALTER TABLE appointments ENABLE ROW LEVEL SECURITY;

ALTER TABLE clinical_records ENABLE ROW LEVEL SECURITY;

ALTER TABLE prescriptions ENABLE ROW LEVEL SECURITY;

ALTER TABLE privacy_preferences ENABLE ROW LEVEL SECURITY;

ALTER TABLE google_identities ENABLE ROW LEVEL SECURITY;

ALTER TABLE orientation_sessions ENABLE ROW LEVEL SECURITY;

ALTER TABLE orientation_events ENABLE ROW LEVEL SECURITY;

REVOKE ALL PRIVILEGES ON TABLE alembic_version, patients, slots, specialties, professionals, appointments, clinical_records, prescriptions, privacy_preferences, google_identities, orientation_sessions, orientation_events FROM PUBLIC;

DO $$
        DECLARE role_name text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE alembic_version, patients, slots, specialties, professionals, appointments, clinical_records, prescriptions, privacy_preferences, google_identities, orientation_sessions, orientation_events FROM ' || quote_ident(role_name);
                END IF;
            END LOOP;
        END $$;

UPDATE alembic_version SET version_num='0005_protect_tables' WHERE alembic_version.version_num = '0004_orientation';

-- Running upgrade 0005_protect_tables -> 0006_orientation_drafts

CREATE TABLE orientation_drafts (
    id VARCHAR(36) NOT NULL, 
    session_id VARCHAR(36) NOT NULL, 
    event_id VARCHAR(36) NOT NULL, 
    status VARCHAR(32) NOT NULL, 
    draft_json TEXT, 
    processing_consent_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(session_id) REFERENCES orientation_sessions (id), 
    FOREIGN KEY(event_id) REFERENCES orientation_events (id)
);

CREATE UNIQUE INDEX ix_orientation_drafts_session_id ON orientation_drafts (session_id);

ALTER TABLE orientation_drafts ENABLE ROW LEVEL SECURITY;

REVOKE ALL PRIVILEGES ON TABLE orientation_drafts FROM PUBLIC;

DO $$ DECLARE role_name text; BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE orientation_drafts FROM ' || quote_ident(role_name);
                END IF;
            END LOOP; END $$;

UPDATE alembic_version SET version_num='0006_orientation_drafts' WHERE alembic_version.version_num = '0005_protect_tables';

COMMIT;

