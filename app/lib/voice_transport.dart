import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';

/// A platform implementation must request permission and use mono PCM16LE.
/// No implementation is wired to the user interface yet.
abstract interface class VoiceAudio {
  Future<bool> requestMicrophonePermission();
  Future<void> startOutput(int sampleRate);
  Future<Stream<Uint8List>> startInput(int sampleRate);
  Future<void> play(Uint8List pcm);
  Future<void> interrupt();
  Future<void> stop();
}

abstract interface class VoiceSocket {
  Stream<dynamic> get messages;
  void send(Uint8List bytes);
  Future<void> close();
}

typedef VoiceConnector = Future<VoiceSocket> Function(Uri uri, String token);

class NativeVoiceSocket implements VoiceSocket {
  NativeVoiceSocket(this._socket);
  final WebSocket _socket;
  static Future<VoiceSocket> connect(Uri uri, String token) async {
    final socket = await WebSocket.connect(uri.toString(),
        headers: {'Authorization': 'Bearer $token'},
        compression: CompressionOptions.compressionOff);
    return NativeVoiceSocket(socket);
  }

  @override
  Stream<dynamic> get messages => _socket;
  @override
  void send(Uint8List bytes) => _socket.add(bytes);
  @override
  Future<void> close() async {
    await _socket.close();
  }
}

enum VoiceState { idle, connecting, ready, stopped, error }

/// Native transport only. The owning screen must stop it when the camera closes.
/// A session must first be created via REST with the current consent version.
class VoiceTransport extends ChangeNotifier with WidgetsBindingObserver {
  VoiceTransport(
      {required this.audio,
      VoiceConnector? connect,
      required this.cameraIsActive})
      : connect = connect ?? NativeVoiceSocket.connect {
    WidgetsBinding.instance.addObserver(this);
  }
  final VoiceAudio audio;
  final VoiceConnector connect;
  final bool Function() cameraIsActive;
  VoiceState state = VoiceState.idle;
  String? message;
  final events = StreamController<Map<String, String>>.broadcast();
  VoiceSocket? _socket;
  StreamSubscription<dynamic>? _incoming;
  StreamSubscription<Uint8List>? _microphone;
  int _generation = 0;
  int _playbackGeneration = 0;
  int _pendingBytes = 0;
  Future<void> _playback = Future.value();
  Future<void>? _closing;
  bool _disposed = false;

  static final _uuid = RegExp(
      r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$');
  static final _format = RegExp(r'^pcm_(8000|16000|22050|24000|44100|48000)$');

  void _set(VoiceState value, [String? detail]) {
    if (_disposed) return;
    state = value;
    message = detail;
    notifyListeners();
  }

  Future<void> start(
      {required Uri origin,
      required String sessionId,
      required String token,
      required bool audioConsent}) async {
    final closing = _closing;
    if (closing != null) await closing;
    if (_disposed ||
        state == VoiceState.connecting ||
        state == VoiceState.ready) return;
    if (origin.scheme != 'wss' ||
        origin.host.isEmpty ||
        origin.userInfo.isNotEmpty ||
        (origin.path.isNotEmpty && origin.path != '/') ||
        origin.hasQuery ||
        origin.hasFragment ||
        !_uuid.hasMatch(sessionId) ||
        !RegExp(r'^\S+$').hasMatch(token) ||
        !audioConsent ||
        !cameraIsActive()) {
      _set(VoiceState.error,
          'Faltan una sesión segura, consentimiento o cámara activa.');
      return;
    }
    final current = ++_generation;
    _set(VoiceState.connecting);
    try {
      if (!await audio.requestMicrophonePermission()) {
        if (current == _generation)
          await _finish(error: 'Permiso de micrófono denegado.');
        return;
      }
      if (current != _generation) return;
      if (!cameraIsActive()) {
        await _finish(error: 'La cámara dejó de estar activa.');
        return;
      }
      final uri =
          origin.replace(path: '/v1/orientation/sessions/$sessionId/stream');
      final pending = connect(uri, token);
      pending.then((socket) {
        if (current != _generation) unawaited(socket.close());
      }, onError: (_) {});
      final socket = await pending.timeout(const Duration(seconds: 20));
      if (current != _generation) return;
      _socket = socket;
      _incoming = socket.messages.listen((event) => _onMessage(event, current),
          onError: (_) =>
              unawaited(_finish(error: 'Se interrumpió la conexión de voz.')),
          onDone: () => unawaited(_finish()));
    } catch (_) {
      if (current == _generation)
        await _finish(error: 'No se pudo iniciar la conversación de voz.');
    }
  }

  void _onMessage(dynamic value, int current) {
    if (current != _generation) return;
    if (!cameraIsActive()) {
      unawaited(_finish(error: 'La cámara dejó de estar activa.'));
      return;
    }
    if (value is List<int>) {
      if (state != VoiceState.ready ||
          value.isEmpty ||
          value.length.isOdd ||
          _pendingBytes + value.length > 512 * 1024) {
        unawaited(_finish(error: 'El audio recibido no está disponible.'));
        return;
      }
      final copy = Uint8List.fromList(value);
      final playbackGeneration = _playbackGeneration;
      _pendingBytes += copy.length;
      _playback = _playback.then((_) async {
        if (current == _generation && playbackGeneration == _playbackGeneration)
          await audio.play(copy);
        _pendingBytes -= copy.length;
      }).catchError((_) {
        if (current == _generation)
          unawaited(_finish(error: 'No se pudo reproducir el audio.'));
      });
      return;
    }
    if (value is! String || value.length > 16384) {
      unawaited(_finish(error: 'Evento de voz inválido.'));
      return;
    }
    try {
      final event = jsonDecode(value);
      if (event is! Map) throw const FormatException();
      if (event['type'] == 'ready' && state == VoiceState.connecting) {
        final input =
            _format.firstMatch(event['input_format']?.toString() ?? '');
        final output =
            _format.firstMatch(event['output_format']?.toString() ?? '');
        if (input == null || output == null) throw const FormatException();
        _incoming?.pause();
        unawaited(
            _startAudio(int.parse(input[1]!), int.parse(output[1]!), current));
      } else if ((event['type'] == 'transcript' || event['type'] == 'reply') &&
          event['text'] is String) {
        events.add(
            {'type': event['type'] as String, 'text': event['text'] as String});
      } else if (event['type'] == 'interruption') {
        _playbackGeneration++;
        _playback = _playback.then((_) => audio.interrupt());
      }
    } catch (_) {
      unawaited(_finish(error: 'Formato de voz no compatible.'));
    }
  }

  Future<void> _startAudio(int inputRate, int outputRate, int current) async {
    try {
      await audio.startOutput(outputRate);
      if (current != _generation) {
        await audio.stop();
        return;
      }
      if (!cameraIsActive()) {
        await _finish(error: 'La cámara dejó de estar activa.');
        return;
      }
      final input = await audio.startInput(inputRate);
      if (current != _generation) {
        await audio.stop();
        return;
      }
      if (!cameraIsActive()) {
        await _finish(error: 'La cámara dejó de estar activa.');
        return;
      }
      _microphone = input.listen((chunk) {
        if (!cameraIsActive()) {
          unawaited(_finish(error: 'La cámara dejó de estar activa.'));
          return;
        }
        if (chunk.isEmpty || chunk.length.isOdd || chunk.length > 32 * 1024) {
          unawaited(_finish(error: 'Fragmento de audio inválido.'));
          return;
        }
        _socket?.send(chunk);
      },
          onError: (_) =>
              unawaited(_finish(error: 'Se interrumpió el micrófono.')),
          onDone: () => unawaited(_finish()));
      _set(VoiceState.ready);
      _incoming?.resume();
    } catch (_) {
      if (current == _generation)
        await _finish(error: 'No se pudo iniciar el audio.');
    }
  }

  Future<void> _finish({String? error}) {
    final closing = _closing;
    if (closing != null) return closing;
    ++_generation;
    ++_playbackGeneration;
    final microphone = _microphone;
    _microphone = null;
    final incoming = _incoming;
    _incoming = null;
    final socket = _socket;
    _socket = null;
    _set(error == null ? VoiceState.stopped : VoiceState.error, error);
    // Initiate all releases immediately: a slow cancellation must not keep the
    // microphone or network open. Each cleanup still gets a chance if one fails.
    Future<void> safely(Future<void> Function() action) async {
      try {
        await action();
      } catch (_) {
        // Do not expose platform errors or skip remaining cleanup operations.
      }
    }
    final pending = <Future<void>>[
      if (microphone != null) safely(microphone.cancel),
      if (incoming != null) safely(incoming.cancel),
      if (socket != null) safely(socket.close),
      safely(audio.stop),
    ];
    final result = Future.wait(pending).then<void>((_) {});
    _closing = result;
    result.whenComplete(() {
      if (identical(_closing, result)) _closing = null;
    });
    return result;
  }

  Future<void> stop() => _finish();
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if ((state == AppLifecycleState.inactive &&
            this.state == VoiceState.ready) ||
        state == AppLifecycleState.hidden ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) unawaited(stop());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    unawaited(stop());
    _disposed = true;
    unawaited(events.close());
    super.dispose();
  }
}
