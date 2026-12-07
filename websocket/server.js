import { createServer, STATUS_CODES } from 'node:http';
import { pathToFileURL } from 'node:url';
import WebSocket, { WebSocketServer } from 'ws';
import { relayVoice, VoiceError } from './relay.js';

const sessionRoute = /^\/v1\/orientation\/sessions\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\/stream$/i;

async function requestConnection(apiOrigin, id, authorization, signal) {
  const response = await fetch(new URL(`/v1/orientation/sessions/${id}/connection`, apiOrigin), {
    method: 'POST',
    headers: { authorization, 'content-type': 'application/json' },
    body: '{}',
    redirect: 'error',
    signal,
  });
  if (!response.ok) {
    await response.body?.cancel();
    if ([401, 403, 404, 409].includes(response.status)) {
      throw new VoiceError(4000 + response.status, 'Sesión no disponible');
    }
    throw new VoiceError(1013, 'Servicio de orientación no disponible');
  }
  const { signed_url: signedUrl } = await response.json();
  const url = new URL(signedUrl);
  if (url.origin !== 'wss://api.elevenlabs.io' || url.username || url.password ||
      url.pathname !== '/v1/convai/conversation' || url.hash || !url.search) {
    throw new VoiceError(1011, 'Destino de voz inválido');
  }
  // FastAPI has already verified this JWT. Use its expiration only to shorten the stream.
  const payload = authorization.split('.')[1];
  const { exp } = JSON.parse(Buffer.from(payload, 'base64url').toString());
  if (!Number.isSafeInteger(exp) || exp * 1000 <= Date.now()) {
    throw new VoiceError(4401, 'Sesión vencida');
  }
  return { url, expiresAt: exp * 1000 };
}

function dialProvider(url) {
  return new WebSocket(url, {
    handshakeTimeout: 10_000, maxPayload: 512 * 1024,
    perMessageDeflate: false, followRedirects: false,
  });
}

function rejectUpgrade(socket, status) {
  socket.end(`HTTP/1.1 ${status} ${STATUS_CODES[status]}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n`);
}

export function createVoiceServer({ apiOrigin = 'http://127.0.0.1:8000', connectProvider = dialProvider } = {}) {
  const origin = new URL(apiOrigin);
  if (!['http:', 'https:'].includes(origin.protocol) || origin.username || origin.password ||
      origin.pathname !== '/' || origin.search || origin.hash) {
    throw new Error('MEDISHI_API_ORIGIN debe ser el origen de la API');
  }
  const server = createServer((req, res) => {
    const healthy = req.method === 'GET' && req.url === '/health/live';
    res.writeHead(healthy ? 200 : 404, { 'content-type': 'application/json', 'cache-control': 'no-store' });
    res.end(healthy ? '{"status":"ok"}' : '{}');
  });
  const sockets = new WebSocketServer({ noServer: true, maxPayload: 32 * 1024, perMessageDeflate: false });
  server.on('upgrade', (req, socket, head) => {
    socket.on('error', () => socket.destroy());
    const match = sessionRoute.exec(req.url);
    if (!match) return rejectUpgrade(socket, 404);
    const authorization = req.headers.authorization;
    if (!/^Bearer [^\s,]+$/i.test(authorization ?? '')) return rejectUpgrade(socket, 401);
    if (sockets.clients.size >= 64) return rejectUpgrade(socket, 503);
    sockets.handleUpgrade(req, socket, head, (client) => {
      relayVoice(client, (signal) => requestConnection(origin, match[1], authorization, signal), connectProvider);
    });
  });
  return {
    server,
    close() {
      for (const client of sockets.clients) client.terminate();
      sockets.close();
      return new Promise((resolve) => server.close(resolve));
    },
  };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const voice = createVoiceServer({ apiOrigin: process.env.MEDISHI_API_ORIGIN });
  const port = Number(process.env.PORT ?? 8010);
  voice.server.listen(port, process.env.HOST ?? '127.0.0.1', () => {
    console.log(`WebSocket de orientación escuchando en el puerto ${port}`);
  });
  process.once('SIGTERM', () => voice.close());
  process.once('SIGINT', () => voice.close());
}
