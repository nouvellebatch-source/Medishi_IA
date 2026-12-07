import 'dart:async';

import 'package:camera_platform_interface/camera_platform_interface.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:medishi_demo/local_camera_preview.dart';

class FakeCamera extends CameraPlatform {
  int requests = 0;
  int released = 0;
  bool deny = false;
  final _initialized = StreamController<CameraInitializedEvent>.broadcast();
  final _errors = StreamController<CameraErrorEvent>.broadcast();

  @override
  Future<List<CameraDescription>> availableCameras() async {
    requests++;
    if (deny) throw CameraException('CameraAccessDenied', 'Denied');
    return [
      const CameraDescription(
        name: 'front',
        lensDirection: CameraLensDirection.front,
        sensorOrientation: 0,
      ),
    ];
  }

  @override
  Future<int> createCameraWithSettings(CameraDescription description, MediaSettings settings) async {
    expect(settings.enableAudio, isFalse);
    return 1;
  }

  @override
  Stream<DeviceOrientationChangedEvent> onDeviceOrientationChanged() => const Stream.empty();

  @override
  Stream<CameraInitializedEvent> onCameraInitialized(int cameraId) => _initialized.stream;

  @override
  Stream<CameraErrorEvent> onCameraError(int cameraId) => _errors.stream;

  @override
  Future<void> initializeCamera(int cameraId, {ImageFormatGroup imageFormatGroup = ImageFormatGroup.unknown}) async {
    _initialized.add(const CameraInitializedEvent(1, 640, 480, ExposureMode.auto, false, FocusMode.auto, false));
  }

  @override
  Future<void> dispose(int cameraId) async {
    released++;
  }

  @override
  Widget buildPreview(int cameraId) => const SizedBox(key: Key('fake-preview'));
}

void main() {
  late CameraPlatform original;
  late FakeCamera camera;

  setUp(() {
    original = CameraPlatform.instance;
    camera = FakeCamera();
    CameraPlatform.instance = camera;
  });

  tearDown(() {
    CameraPlatform.instance = original;
    debugDefaultTargetPlatformOverride = null;
  });

  testWidgets('solicita la cámara solo al pulsar y la libera al suspender', (tester) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    try {
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpWidget(const MaterialApp(home: Scaffold(body: LocalCameraPreview())));
      expect(camera.requests, 0);
      await tester.tap(find.text('Encender cámara'));
      await tester.pumpAndSettle();
      expect(camera.requests, 1);
      expect(find.byKey(const Key('fake-preview')), findsOneWidget);

      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      await tester.idle();
      expect(camera.released, 1);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('fake-preview')), findsNothing);
      expect(find.text('Encender cámara'), findsOneWidget);
      await tester.tap(find.text('Encender cámara'));
      await tester.pumpAndSettle();
      await tester.pumpWidget(const MaterialApp(home: Scaffold(body: Text('Otra pantalla'))));
      await tester.idle();
      expect(camera.released, 2);
    } finally {
      debugDefaultTargetPlatformOverride = null;
    }
  });

  testWidgets('explica cuando el permiso de cámara es denegado', (tester) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    try {
      camera.deny = true;
      await tester.pumpWidget(const MaterialApp(home: Scaffold(body: LocalCameraPreview())));
      await tester.tap(find.text('Encender cámara'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Revisa el permiso'), findsOneWidget);
      expect(find.byKey(const Key('fake-preview')), findsNothing);
    } finally {
      debugDefaultTargetPlatformOverride = null;
    }
  });
}
