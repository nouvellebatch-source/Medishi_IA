from datetime import datetime
from pydantic import BaseModel, ConfigDict, field_validator
from backend.shared.time import as_utc


class RecordView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: str
    recorded_at: datetime

    _as_utc = field_validator('recorded_at')(as_utc)


class PrescriptionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: str
    issued_at: datetime

    _as_utc = field_validator('issued_at')(as_utc)
