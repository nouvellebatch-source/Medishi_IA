from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as insert_postgresql
from sqlalchemy.dialects.sqlite import insert as insert_sqlite
from backend.models import PrivacyPreferences


def get_preferences(db: Session, patient_id: str):
    return db.get(PrivacyPreferences, patient_id)


def save_preferences(db: Session, patient_id: str, appointment_reminders: bool, document_alerts: bool) -> PrivacyPreferences:
    insert = insert_sqlite if db.get_bind().dialect.name == 'sqlite' else insert_postgresql
    values = {'appointment_reminders': appointment_reminders, 'document_alerts': document_alerts}
    statement = insert(PrivacyPreferences).values(patient_id=patient_id, **values)
    db.execute(statement.on_conflict_do_update(index_elements=[PrivacyPreferences.patient_id], set_=values))
    db.commit()
    return db.get(PrivacyPreferences, patient_id)
