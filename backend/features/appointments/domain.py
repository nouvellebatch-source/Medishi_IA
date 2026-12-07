from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from backend.shared.time import as_utc

@dataclass(frozen=True)
class AvailableSlot:
    id: str
    starts_at: datetime
    specialty: str
    professional_id: str | None = None


@dataclass(frozen=True)
class ScheduledAppointment(AvailableSlot):
    appointment_id: str = ''
    status: Literal['booked', 'cancelled'] = 'booked'


class AppointmentAlreadyStarted(Exception):
    pass


class AppointmentRepository(Protocol):
    def available(self, professional_id: str | None = None) -> list[AvailableSlot]: ...
    def book(self, slot_id: str, patient_id: str) -> str | None: ...
