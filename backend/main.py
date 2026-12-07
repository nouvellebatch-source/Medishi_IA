from fastapi import FastAPI, Request

from backend.features.appointments.presentation import router as appointments_router
from backend.features.auth.presentation import Current, Db, config, current_patient, router as auth_router
from backend.features.history.presentation import router as history_router
from backend.features.profile.presentation import router as profile_router
from backend.features.orientacion.api import create_router as create_orientation_router
from backend.database import get_db

app = FastAPI(title='Medishi API · prototipo', version='0.1.0')


@app.middleware('http')
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith('/v1/'):
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.get('/health/live')
def live():
    return {'status': 'ok'}


app.include_router(auth_router)
app.include_router(appointments_router)
app.include_router(history_router)
app.include_router(profile_router)
app.include_router(create_orientation_router(
    current_patient, get_db,
    consent_version=config.orientation_consent_version,
    elevenlabs_api_key=config.elevenlabs_api_key,
    elevenlabs_agent_id=config.elevenlabs_agent_id,
    elevenlabs_webhook_secret=config.elevenlabs_webhook_secret,
    openai_api_key=config.openai_api_key,
    openai_model=config.openai_model,
))
