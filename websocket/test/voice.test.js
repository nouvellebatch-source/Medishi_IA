import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { once, on } from 'node:events';
import { createInterface } from 'node:readline';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import WebSocket, { WebSocketServer } from 'ws';
import { createVoiceServer } from '../server.js';

let api;
let processApi;
let tokens;
const consent = { consent_version: 'prueba-v1', audio_consent: true, camera_confirmed: true };

function post(path, body, token) {
  const headers = { 'content-type': 'application/json' };
  if (token) headers.authorization = 'Bearer ' + token;
  return fetch(api + path, { method: 'POST', body: JSON.stringify(body), headers });
}

before(async () => {
  const venv = process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python';
  const python = process.env.MEDISHI_TEST_PYTHON ?? fileURLToPath(new URL('../../.venv/' + venv, import.meta.url));
  processApi = spawn(python, ['api_fixture.py'], {
    cwd: new URL('.', import.meta.url), windowsHide: true, stdio: ['ignore', 'pipe', 'inherit'],
  });
  const lines = createInterface({ input: processApi.stdout });
  const firstLine = new Promise((resolve, reject) => {
    lines.once('line', resolve);
    processApi.once('error', reject);
    processApi.once('exit', (code) => reject(new Error('FastAPI de prueba se detuvo: ' + code)));
  });
  api = 'http://127.0.0.1:' + JSON.parse(await firstLine).port;
  lines.close();
  tokens = await Promise.all([1, 2].map(async (ix) => {
    const res = await post('/v1/auth/sms/verify', { phone: '+57300000000' + ix, code: '123456' });
    assert.equal(res.status, 200);
    return (await res.json()).access_token;
  }));
}, { timeout: 20_000 });

after(async () => {
  if (processApi?.pid && processApi.exitCode === null && processApi.signalCode === null) {
    const stopped = once(processApi, 'exit');
    processApi.kill();
    await stopped;
  }
});

async function session(token) {
  const res = await post('/v1/orientation/sessions', consent, token);
  assert.equal(res.status, 201);
  return (await res.json()).id;
}

const formats = {
  type: 'conversation_initiation_metadata',
  conversation_initiation_metadata_event: { user_input_audio_format: 'pcm_16000', agent_output_audio_format: 'pcm_24000' },
};
const ready = { type: 'ready', input_format: 'pcm_16000', output_format: 'pcm_24000' };

async function harness(t, handleEvent) {
  const provider = new WebSocketServer({ host: '127.0.0.1', port: 0 });
  await once(provider, 'listening');
  const providerUrl = 'ws://127.0.0.1:' + provider.address().port;
  let calls = 0;
  provider.on('connection', (ws, req) => {
    assert.equal(req.headers.authorization, undefined);
    ws.on('message', (message) => handleEvent(ws, JSON.parse(message)));
    ws.on('error', () => {});
  });
  const voice = createVoiceServer({
    apiOrigin: api,
    connectProvider(url) {
      assert.equal(url.origin, 'wss://api.elevenlabs.io');
      assert.ok(url.searchParams.get('conversation_signature'));
      calls++;
      return new WebSocket(providerUrl);
    },
  });
  voice.server.listen(0, '127.0.0.1');
  await once(voice.server, 'listening');
  t.after(async () => {
    await voice.close();
    for (const ws of provider.clients) ws.terminate();
    await new Promise((resolve) => provider.close(resolve));
  });
  const origin = 'ws://127.0.0.1:' + voice.server.address().port;
  function open(id, token) {
    const ws = new WebSocket(origin + '/v1/orientation/sessions/' + id + '/stream', {
      headers: { authorization: 'Bearer ' + token },
    });
    const messages = on(ws, 'message', { close: ['close'] });
    const closed = once(ws, 'close').then(([code]) => code);
    async function next() {
      const result = await messages.next();
      assert.ok(!result.done, 'Se esperaba una respuesta de la conexión');
      const [data, binary] = result.value;
      return binary ? data : JSON.parse(data);
    }
    return { ws, next, closed };
  }
  return { open, origin, provider, calls: () => calls };
}

test('dos pacientes intercambian fragmentos, texto y audio por sus propias conexiones', { timeout: 10_000 }, async (t) => {
  const h = await harness(t, (ws, event) => {
    if (event.type === 'conversation_initiation_client_data') return ws.send(JSON.stringify(formats));
    const audio = event.user_audio_chunk;
    const text = Buffer.from(audio, 'base64').toString('hex');
    ws.send(JSON.stringify({ type: 'user_transcript', user_transcription_event: { user_transcript: text } }));
    ws.send(JSON.stringify({ type: 'agent_response', agent_response_event: { agent_response: 'Turno ' + text } }));
    ws.send(JSON.stringify({ type: 'audio', audio_event: { audio_base_64: audio } }));
    ws.send('{"type":"interruption"}');
  });
  const clients = await Promise.all(tokens.map(async (token) => h.open(await session(token), token)));
  await Promise.all(clients.map(async (client, ix) => {
    assert.deepEqual(await client.next(), ready);
    for (const sequence of [1, 2]) {
      const pcm = Buffer.from([ix, sequence, 0, 0]);
      client.ws.send(pcm);
      assert.deepEqual(await client.next(), { type: 'transcript', text: pcm.toString('hex') });
      assert.deepEqual(await client.next(), { type: 'reply', text: 'Turno ' + pcm.toString('hex') });
      assert.deepEqual(await client.next(), pcm);
      assert.deepEqual(await client.next(), { type: 'interruption' });
    }
  }));
  const peersClosed = [...h.provider.clients].map((ws) => once(ws, 'close'));
  clients.forEach((client) => client.ws.close(1000));
  await Promise.all(peersClosed);
  assert.equal(h.calls(), 2);
});

test('la API exige consentimiento y rechaza sesión ajena, credencial inválida y apertura repetida', { timeout: 10_000 }, async (t) => {
  const denied = await post('/v1/orientation/sessions', { ...consent, audio_consent: false }, tokens[0]);
  assert.equal(denied.status, 422);
  const h = await harness(t, (ws) => ws.send(JSON.stringify(formats)));
  const id = await session(tokens[0]);
  assert.equal(await h.open(id, tokens[1]).closed, 4404);
  assert.equal(await h.open(id, 'credencial-invalida').closed, 4401);
  assert.equal(h.calls(), 0);
  const first = h.open(id, tokens[0]);
  assert.deepEqual(await first.next(), ready);
  assert.equal(await h.open(id, tokens[0]).closed, 4409);
  assert.equal(h.calls(), 1);
  first.ws.close();
});

test('el handshake requiere cabecera y ruta exacta', { timeout: 5_000 }, async (t) => {
  const h = await harness(t, () => assert.fail('No se debe conectar al proveedor'));
  const path = h.origin + '/v1/orientation/sessions/' + await session(tokens[0]) + '/stream';
  for (const [url, status] of [[path, 401], [path + '?token=sintetico', 404]]) {
    const client = new WebSocket(url);
    const [, response] = await once(client, 'unexpected-response');
    assert.equal(response.statusCode, status);
    response.resume();
    client.on('error', () => {});
    client.terminate();
  }
  assert.equal(h.calls(), 0);
});

test('rechaza audio anticipado, texto y tramas demasiado grandes', { timeout: 10_000 }, async (t) => {
  const h = await harness(t, (ws) => ws.send(JSON.stringify(formats)));
  const early = h.open(await session(tokens[0]), tokens[0]);
  early.ws.once('open', () => early.ws.send(Buffer.alloc(2)));
  assert.equal(await early.closed, 1008);
  for (const [frame, code] of [['texto', 1003], [Buffer.alloc(1), 1007], [Buffer.alloc(32 * 1024 + 2), 1009]]) {
    const client = h.open(await session(tokens[0]), tokens[0]);
    assert.deepEqual(await client.next(), ready);
    client.ws.send(frame);
    assert.equal(await client.closed, code);
  }
});

test('contesta ping del proveedor y comunica su desconexión', { timeout: 5_000 }, async (t) => {
  const h = await harness(t, (ws, event) => {
    if (event.type === 'conversation_initiation_client_data') {
      ws.send(JSON.stringify(formats));
      return ws.send('{"type":"ping","ping_event":{"event_id":19}}');
    }
    assert.deepEqual(event, { type: 'pong', event_id: 19 });
    ws.terminate();
  });
  const c = h.open(await session(tokens[0]), tokens[0]);
  assert.deepEqual(await c.next(), ready);
  assert.equal(await c.closed, 1011);
});

test('rechaza audio de proveedor malformado o PCM incompleto', { timeout: 10_000 }, async (t) => {
  let index = 0;
  const samples = ['****', 'AQ==', 'AB=='];
  const h = await harness(t, (ws, event) => {
    if (event.type === 'conversation_initiation_client_data') {
      ws.send(JSON.stringify(formats));
      ws.send(JSON.stringify({ type: 'audio', audio_event: { audio_base_64: samples[index++] } }));
    }
  });
  for (const _ of samples) {
    const client = h.open(await session(tokens[0]), tokens[0]);
    assert.deepEqual(await client.next(), ready);
    assert.equal(await client.closed, 1011);
  }
});

test('cierre del cliente cancela autorización pendiente y no abre proveedor', { timeout: 5_000 }, async (t) => {
  let received;
  let aborted;
  const requested = new Promise((resolve) => { received = resolve; });
  const cancelled = new Promise((resolve) => { aborted = resolve; });
  const pendingApi = createServer((req, res) => {
    req.resume();
    res.once('close', () => aborted(!res.writableEnded));
    received();
  });
  pendingApi.listen(0, '127.0.0.1');
  await once(pendingApi, 'listening');
  let calls = 0;
  const voice = createVoiceServer({
    apiOrigin: `http://127.0.0.1:${pendingApi.address().port}`,
    connectProvider() { calls++; throw new Error('No debe conectar'); },
  });
  voice.server.listen(0, '127.0.0.1');
  await once(voice.server, 'listening');
  t.after(async () => {
    await voice.close();
    await new Promise((resolve) => pendingApi.close(resolve));
  });
  const id = await session(tokens[0]);
  const client = new WebSocket(`ws://127.0.0.1:${voice.server.address().port}/v1/orientation/sessions/${id}/stream`,
    { headers: { authorization: 'Bearer ' + tokens[0] } });
  client.on('error', () => {});
  await requested;
  const closed = once(client, 'close');
  client.close();
  await closed;
  assert.equal(await cancelled, true);
  assert.equal(calls, 0);
});
