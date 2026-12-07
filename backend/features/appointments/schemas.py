from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class SlotView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    starts_at: datetime
    specialty: str
    professional_id: str | None = None


class SpecialtyView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str


class ProfessionalView(SpecialtyView):
    specialty_id: str


class AppointmentRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    slot_id: str = Field(min_length=1, max_length=36)


class AppointmentBooked(BaseModel):
    status: Literal['booked'] = 'booked'
    slot_id: str
    appointment_id: str


class AppointmentView(SlotView):
    appointment_id: str
    status: Literal['booked', 'cancelled']


class CalendarLink(BaseModel):
    url: str
    duration_minutes: int
