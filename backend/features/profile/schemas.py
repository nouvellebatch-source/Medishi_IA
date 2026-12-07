from pydantic import BaseModel, ConfigDict


class PatientView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str


class PreferencesView(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra='forbid')
    appointment_reminders: bool
    document_alerts: bool
