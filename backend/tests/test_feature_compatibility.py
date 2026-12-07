"""Los módulos legados siguen exponiendo los contratos públicos previos."""
from backend import adapters, domain, schemas
from backend.features.appointments import domain as appointments_domain
from backend.features.appointments import infrastructure as appointments_infrastructure
from backend.features.appointments import schemas as appointments_schemas
from backend.features.auth import infrastructure as auth_infrastructure
from backend.features.auth import schemas as auth_schemas
from backend.features.history import schemas as history_schemas
from backend.features.profile import infrastructure as profile_infrastructure


def test_legacy_imports_refer_to_feature_implementations():
    assert adapters.SqlAppointments is appointments_infrastructure.SqlAppointments
    assert adapters.MockSms is auth_infrastructure.MockSms
    assert adapters.TwilioVerify is auth_infrastructure.TwilioVerify
    assert adapters.save_preferences is profile_infrastructure.save_preferences
    assert domain.AppointmentRepository is appointments_domain.AppointmentRepository
    assert domain.AppointmentAlreadyStarted is appointments_domain.AppointmentAlreadyStarted
    assert schemas.Token is auth_schemas.Token
    assert schemas.AppointmentView is appointments_schemas.AppointmentView
    assert schemas.RecordView is history_schemas.RecordView
