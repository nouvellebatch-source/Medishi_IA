import WebSocket from 'ws';

const maxBuffered = 512 * 1024;
const maxDurationMs = 15 * 60 * 1000;
const audioFormat = /^(?:pcm_(?:8000|16000|22050|24000|44100|48000)|ulaw_8000)$/;

export class VoiceError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

export async function relayVoice(client, authorize, connectProvider) {
  const disconnect = new AbortController();
  let provider;
  let inputFormat;
  let outputFormat;
  let finished = false;
  let deadline;
  const setupTimeout = setTimeout(() => finish(1013, 'Tiempo de conexión agotado'), 20_000);

  function finish(code, reason) {
    if (finished) return;
    finished = true;
    clearTimeout(setupTimeout);
    clearTimeout(deadline);
    disconnect.abort();
    if (provider?.readyState === WebSocket.CONNECTING) provider.terminate();
    if (provider?.readyState === WebSocket.OPEN) provider.close(1000);
    if (client.readyState === WebSocket.OPEN) client.close(code, reason);
  }

  function send(to, message) {
    if (finished || to.readyState !== WebSocket.OPEN) return;
    if (to.bufferedAmount + Buffer.byteLength(message) > maxBuffered) {
      return finish(1013, 'Conexión de voz saturada');
    }
    to.send(message, (error) => {
      if (error) finish(1011, 'Conexión de voz interrumpida');
    });
  }

  client.on('error', () => finish(1008, 'Trama no válida'));
  client.once('close', () => finish(1000, 'Sesión finalizada'));
  client.on('message', (data, binary) => {
    if (!inputFormat) return finish(1008, 'Espere la confirmación de la sesión');
    if (!binary) return finish(1003, 'Se requiere audio binario');
    if (!data.length || (inputFormat.startsWith('pcm_') && data.length % 2)) {
      return finish(1007, 'Fragmento de audio inválido');
    }
    send(provider, JSON.stringify({ user_audio_chunk: data.toString('base64') }));
  });

  function onProviderMessage(data, binary) {
    if (finished) return;
    if (binary) return finish(1011, 'Evento de voz inválido');
    try {
      const event = JSON.parse(data);
      if (event.type === 'ping') {
        const id = event.ping_event?.event_id;
        if (Number.isSafeInteger(id)) send(provider, JSON.stringify({ type: 'pong', event_id: id }));
        return;
      }
      if (event.type === 'conversation_initiation_metadata') {
        const meta = event.conversation_initiation_metadata_event;
        if (inputFormat || !audioFormat.test(meta?.user_input_audio_format) ||
            !audioFormat.test(meta?.agent_output_audio_format)) {
          return finish(1011, 'Formato de audio no disponible');
        }
        clearTimeout(setupTimeout);
        inputFormat = meta.user_input_audio_format;
        outputFormat = meta.agent_output_audio_format;
        send(client, JSON.stringify({ type: 'ready', input_format: inputFormat, output_format: outputFormat }));
        return;
      }
      if (!inputFormat) return;
      switch (event.type) {
        case 'audio': {
          const encoded = event.audio_event.audio_base_64;
          if (typeof encoded !== 'string' || !encoded.length ||
              !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) {
            return finish(1011, 'Audio de respuesta inválido');
          }
          const audio = Buffer.from(encoded, 'base64');
          if (!audio.length || audio.toString('base64') !== encoded ||
              (outputFormat.startsWith('pcm_') && audio.length % 2)) {
            return finish(1011, 'Audio de respuesta inválido');
          }
          send(client, audio);
          break;
        }
        case 'user_transcript':
        case 'agent_response': {
          const user = event.type === 'user_transcript';
          const text = user ? event.user_transcription_event?.user_transcript : event.agent_response_event?.agent_response;
          if (typeof text === 'string') send(client, JSON.stringify({ type: user ? 'transcript' : 'reply', text }));
          break;
        }
        case 'interruption':
          send(client, '{"type":"interruption"}');
          break;
      }
    } catch {
      finish(1011, 'Evento de voz inválido');
    }
  }

  try {
    const { url, expiresAt } = await authorize(disconnect.signal);
    if (finished) return;
    const remainingMs = Math.min(expiresAt - Date.now(), maxDurationMs);
    if (remainingMs <= 0) return finish(4401, 'Sesión vencida');
    deadline = setTimeout(() => finish(4401, 'Tiempo de sesión finalizado'), remainingMs);
    provider = connectProvider(url);
    provider.on('error', () => finish(1011, 'Proveedor de voz no disponible'));
    provider.once('close', (code) => finish(code === 1000 ? 1000 : 1011, 'Conversación finalizada'));
    provider.once('open', () => send(provider, '{"type":"conversation_initiation_client_data"}'));
    provider.on('message', onProviderMessage);
  } catch (error) {
    if (error instanceof VoiceError) finish(error.code, error.message);
    else finish(1013, 'Servicio de orientación no disponible');
  }
}
