from fastapi import APIRouter, HTTPException
from backend.features.auth.presentation import Current, Db
from backend.features.history import infrastructure
from backend.features.history.schemas import PrescriptionView, RecordView

router = APIRouter()


@router.get('/v1/clinical-records', response_model=list[RecordView])
def records(patient: Current, db: Db):
    return infrastructure.records(db, patient.id)


@router.get('/v1/clinical-records/{record_id}', response_model=RecordView)
def record_detail(record_id: str, patient: Current, db: Db):
    record = infrastructure.record(db, patient.id, record_id)
    if record is None:
        raise HTTPException(404, 'Registro no encontrado')
    return record


@router.get('/v1/prescriptions', response_model=list[PrescriptionView])
def prescriptions(patient: Current, db: Db):
    return infrastructure.prescriptions(db, patient.id)


@router.get('/v1/prescriptions/{prescription_id}', response_model=PrescriptionView)
def prescription_detail(prescription_id: str, patient: Current, db: Db):
    item = infrastructure.prescription(db, patient.id, prescription_id)
    if item is None:
        raise HTTPException(404, 'Receta no encontrada')
    return item
