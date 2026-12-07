from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5
from sqlalchemy import select
from backend.catalog import CATALOG
from backend.config import settings
from backend.database import SessionLocal
from backend.models import ClinicalRecord, Patient, Prescription, Professional, Slot, Specialty

if __name__ == '__main__':
    if settings().app_env != 'development':
        raise SystemExit('Los datos ficticios requieren APP_ENV=development.')
    with SessionLocal() as db:
        for phone, name in [('+573000000001', 'Ana Prueba'), ('+573000000002', 'Luis Ejemplo')]:
            if not db.scalar(select(Patient).where(Patient.phone == phone)):
                db.add(Patient(id=str(uuid4()), phone=phone, name=name, active=True))
        for specialty_id, name, _ in CATALOG:
            if db.get(Specialty, specialty_id) is None:
                db.add(Specialty(id=specialty_id, name=name))
        db.flush()
        for index, (specialty_id, _, name) in enumerate(CATALOG, 1):
            professional_id = f'demo-{index:02}'
            if db.get(Professional, professional_id) is None:
                db.add(Professional(id=professional_id, name=name, specialty_id=specialty_id, active=True))
        db.flush()

        tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
        for index, (_, specialty, _) in enumerate(CATALOG, 1):
            professional_id = f'demo-{index:02}'
            for hour in (14, 16):
                start = tomorrow.replace(hour=hour)
                slot_id = str(uuid5(NAMESPACE_URL, f'medishi.demo/{professional_id}/{start.isoformat()}'))
                if db.get(Slot, slot_id) is None:
                    db.add(Slot(id=slot_id, starts_at=start, specialty=specialty, professional_id=professional_id))

        ana = db.scalar(select(Patient).where(Patient.phone == '+573000000001'))
        if db.get(ClinicalRecord, 'hist-demo-01') is None:
            db.add(ClinicalRecord(id='hist-demo-01', patient_id=ana.id, recorded_at=tomorrow - timedelta(days=7),
                                  title='Consulta de control', description='Registro sintético generado para probar la consulta del historial.'))
        if db.get(Prescription, 'rx-demo-01') is None:
            db.add(Prescription(id='rx-demo-01', patient_id=ana.id, issued_at=tomorrow - timedelta(days=7),
                                title='Receta de demostración', description='Documento simulado para validar la pantalla de recetas.'))
        db.commit()
    print('Pacientes, 30 especialidades, 30 profesionales y horarios de prueba cargados.')
