import 'dart:async';

import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// A local-only preview. It never captures or transmits images.
class LocalCameraPreview extends StatefulWidget {
  const LocalCameraPreview({super.key});

  @override
  State<LocalCameraPreview> createState() => _LocalCameraPreviewState();
}

class _LocalCameraPreviewState extends State<LocalCameraPreview>
    with WidgetsBindingObserver {
  CameraController? _controller;
  bool _starting = false;
  String? _message;
  int _generation = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  Future<void> _openCamera() async {
    if (_starting || _controller != null) return;
    final generation = ++_generation;
    setState(() {
      _starting = true;
      _message = null;
    });

    CameraController? candidate;
    try {
      final cameras = await availableCameras();
      if (!mounted || generation != _generation) return;
      if (cameras.isEmpty) {
        setState(() => _message = 'No se encontró una cámara en este dispositivo.');
        return;
      }
      final camera = cameras.where(
        (camera) => camera.lensDirection == CameraLensDirection.front,
      ).firstOrNull ?? cameras.first;
      candidate = CameraController(camera, ResolutionPreset.medium, enableAudio: false);
      await candidate.initialize();
      if (!mounted || generation != _generation ||
          WidgetsBinding.instance.lifecycleState != AppLifecycleState.resumed) {
        await candidate.dispose();
        candidate = null;
        return;
      }
      setState(() => _controller = candidate);
      candidate = null;
    } on CameraException catch (error) {
      if (mounted && generation == _generation) {
        setState(() {
          _message = error.code.startsWith('CameraAccess')
              ? 'No se pudo acceder a la cámara. Revisa el permiso en los ajustes del dispositivo.'
              : 'No se pudo iniciar la cámara. Inténtalo nuevamente.';
        });
      }
    } on MissingPluginException {
      if (mounted && generation == _generation) {
        setState(() => _message = 'La cámara no está disponible en esta plataforma.');
      }
    } on PlatformException {
      if (mounted && generation == _generation) {
        setState(() => _message = 'No se pudo iniciar la cámara. Inténtalo nuevamente.');
      }
    } finally {
      if (candidate != null) await candidate.dispose();
      if (mounted && generation == _generation) {
        setState(() => _starting = false);
      }
    }
  }

  void _closeCamera() {
    _generation++;
    final controller = _controller;
    setState(() {
      _controller = null;
      _starting = false;
    });
    if (controller != null) unawaited(controller.dispose());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // A permission dialog may temporarily mark the app inactive during startup.
    if ((state == AppLifecycleState.inactive && _controller != null) ||
        state == AppLifecycleState.hidden ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      _closeCamera();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _generation++;
    final controller = _controller;
    if (controller != null) unawaited(controller.dispose());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final supported = kIsWeb ||
        defaultTargetPlatform == TargetPlatform.android ||
        defaultTargetPlatform == TargetPlatform.iOS;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Cámara', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            const Text('La vista previa se muestra solo en tu dispositivo.'),
            if (_controller != null) ...[
              const SizedBox(height: 12),
              SizedBox(
                height: 220,
                child: Center(
                  child: AspectRatio(
                    aspectRatio: _controller!.value.aspectRatio,
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(16),
                      child: CameraPreview(_controller!),
                    ),
                  ),
                ),
              ),
            ],
            if (_message != null) ...[
              const SizedBox(height: 8),
              Semantics(liveRegion: true, child: Text(_message!)),
            ],
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: !supported || _starting
                  ? null
                  : (_controller == null ? _openCamera : _closeCamera),
              icon: Icon(_controller == null ? Icons.videocam_outlined : Icons.videocam_off_outlined),
              label: Text(_starting ? 'Iniciando cámara…' : (_controller == null ? 'Encender cámara' : 'Apagar cámara')),
            ),
            if (!supported)
              const Text('La cámara está disponible en Android, iOS y web.'),
          ],
        ),
      ),
    );
  }
}
