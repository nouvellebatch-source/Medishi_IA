import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:medishi_demo/voice_transport.dart';

class FakeAudio implements VoiceAudio {
  final microphone = StreamController<Uint8List>.broadcast();
  bool permission = true;
  int starts = 0;
  int stops = 0;
  int interruptions = 0;
  int? inputRate;
  int? outputRate;
  final played = <Uint8List>[];
  @override
  Future<bool> requestMicrophonePermission() async => permission;
  @override
  Future<void> startOutput(int sampleRate) async {
    outputRate = sampleRate;
  }

  @override
  Future<Stream<Uint8List>> startInput(int sampleRate) async {
    inputRate = sampleRate;
    starts++;
    return microphone.stream;
  }

  @override
  Future<void> play(Uint8List pcm) async => played.add(pcm);
  @override
  Future<void> interrupt() async {
    interruptions++;
  }

  @override
  Future<void> stop() async {
    stops++;
  }
}

class FakeSocket implements VoiceSocket {
  final controller = StreamController<dynamic>.broadcast();
  final sent = <Uint8List>[];
  bool closed = false;
  @override
  Stream<dynamic> get messages => controller.stream;
  @override
  void send(Uint8List bytes) => sent.add(bytes);
  @override
  Future<void> close() async {
    closed = true;
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const id = '123e4567-e89b-42d3-a456-426614174000';
  testWidgets('waits for ready, exchanges PCM and closes on background',
      (tester) async {
    final audio = FakeAudio();
    final socket = FakeSocket();
    Uri? connected;
    String? token;
    final voice = VoiceTransport(
        audio: audio,
        cameraIsActive: () => true,
        connect: (uri, value) async {
          connected = uri;
          token = value;
          return socket;
        });
    await voice.start(
        origin: Uri.parse('wss://voice.example.test'),
        sessionId: id,
        token: 'synthetic-token',
        audioConsent: true);
    expect(connected!.path, '/v1/orientation/sessions/$id/stream');
    expect(connected!.query, isEmpty);
    expect(token, 'synthetic-token');
    expect(audio.starts, 0);
    socket.controller.add(jsonEncode({
      'type': 'ready',
      'input_format': 'pcm_16000',
      'output_format': 'pcm_24000'
    }));
    await tester.pump();
    await tester.pump();
    expect(voice.state, VoiceState.ready, reason: voice.message);
    expect(audio.inputRate, 16000);
    expect(audio.outputRate, 24000);
    audio.microphone.add(Uint8List.fromList([1, 2]));
    socket.controller.add([3, 4]);
    await tester.pump();
    expect(socket.sent.single, [1, 2]);
    expect(audio.played.single, [3, 4]);
    socket.controller.add('{"type":"interruption"}');
    await tester.pump();
    expect(audio.interruptions, 1);
    voice.didChangeAppLifecycleState(AppLifecycleState.paused);
    await tester.pump();
    expect(voice.state, VoiceState.stopped);
    expect(socket.closed, true);
    expect(audio.stops, greaterThan(0));
    voice.dispose();
    await audio.microphone.close();
    await socket.controller.close();
  });

  testWidgets(
      'requires secure origin, consent, camera and microphone permission',
      (tester) async {
    final audio = FakeAudio();
    var connections = 0;
    var camera = false;
    final voice = VoiceTransport(
        audio: audio,
        cameraIsActive: () => camera,
        connect: (_, __) async {
          connections++;
          return FakeSocket();
        });
    await voice.start(
        origin: Uri.parse('wss://voice.example.test'),
        sessionId: id,
        token: 'synthetic-token',
        audioConsent: true);
    expect(connections, 0);
    camera = true;
    await voice.start(
        origin: Uri.parse('ws://voice.example.test'),
        sessionId: id,
        token: 'synthetic-token',
        audioConsent: true);
    expect(connections, 0);
    await voice.start(
        origin: Uri.parse('wss://voice.example.test'),
        sessionId: id,
        token: 'synthetic-token',
        audioConsent: false);
    expect(connections, 0);
    audio.permission = false;
    await voice.start(
        origin: Uri.parse('wss://voice.example.test'),
        sessionId: id,
        token: 'synthetic-token',
        audioConsent: true);
    expect(connections, 0);
    expect(voice.state, VoiceState.error);
    voice.dispose();
    await audio.microphone.close();
  });

  testWidgets('closes if camera becomes inactive while capturing',
      (tester) async {
    final audio = FakeAudio();
    final socket = FakeSocket();
    var camera = true;
    final voice = VoiceTransport(
        audio: audio,
        cameraIsActive: () => camera,
        connect: (_, __) async => socket);
    await voice.start(
        origin: Uri.parse('wss://voice.example.test'),
        sessionId: id,
        token: 'synthetic-token',
        audioConsent: true);
    socket.controller.add(
        '{"type":"ready","input_format":"pcm_16000","output_format":"pcm_24000"}');
    await tester.pump();
    await tester.pump();
    camera = false;
    audio.microphone.add(Uint8List.fromList([1, 2]));
    await tester.pump();
    expect(socket.sent, isEmpty);
    expect(voice.state, VoiceState.error);
    expect(socket.closed, true);
    voice.dispose();
    await audio.microphone.close();
    await socket.controller.close();
  });

}
