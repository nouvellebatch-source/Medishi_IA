from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from backend.tests.test_api import client, token


def test_calendar_link_requires_ownership_and_explicit_duration(client):
    patient = token(client, '+573000000001')
    other = token(client, '+573000000002')
    booked = client.post('/v1/appointments', headers=patient, json={'slot_id': 's1'}).json()
    appointment_id = booked['appointment_id']
    path = f'/v1/appointments/{appointment_id}/calendar/google'

    assert client.get(path, params={'duration_minutes': 30}).status_code == 401
    assert client.get(path, headers=other, params={'duration_minutes': 30}).status_code == 404
    assert client.get(path, headers=patient).status_code == 422
    assert client.get(path, headers=patient, params={'duration_minutes': 0}).status_code == 422

    response = client.get(path, headers=patient, params={'duration_minutes': 45})
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    assert response.json()['duration_minutes'] == 45
    url = urlparse(response.json()['url'])
    assert url.scheme == 'https'
    assert url.netloc == 'calendar.google.com'
    assert url.path == '/calendar/render'
    query = parse_qs(url.query)
    assert query['action'] == ['TEMPLATE']
    assert query['text'] == ['Cita Medishi']
    assert set(query) == {'action', 'text', 'dates'}
    starts, ends = query['dates'][0].split('/')
    start = datetime.strptime(starts, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
    end = datetime.strptime(ends, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
    assert end - start == timedelta(minutes=45)

    assert client.post(f'/v1/appointments/{appointment_id}/cancel', headers=patient).status_code == 200
    assert client.get(path, headers=patient, params={'duration_minutes': 45}).status_code == 409
