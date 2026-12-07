import 'package:flutter/material.dart';
import 'appointments_api.dart';

/// Displays only the patient's report and actual agenda data returned by the API.
class OrientationResultScreen extends StatefulWidget {
  const OrientationResultScreen(
      {super.key,
      required this.api,
      required this.sessionId,
      required this.onAppointments,
      this.consentVersion});
  final AppointmentsApi api;
  final String sessionId;
  final VoidCallback onAppointments;
  final String? consentVersion;
  @override
  State<OrientationResultScreen> createState() =>
      _OrientationResultScreenState();
}

class _OrientationResultScreenState extends State<OrientationResultScreen> {
  late Future<Map<String, dynamic>> _result;

  @override
  void initState() {
    super.initState();
    _result = widget.api.orientationDraft(widget.sessionId);
  }

  String _date(dynamic value) {
    final date = DateTime.tryParse(value?.toString() ?? '')?.toLocal();
    if (date == null) return 'Fecha no disponible';
    String two(int n) => n.toString().padLeft(2, '0');
    return '${two(date.day)}/${two(date.month)}/${date.year} ${two(date.hour)}:${two(date.minute)}';
  }

  Future<void> _requestProcessing() async {
    final version = widget.consentVersion;
    if (version == null || version.isEmpty) return;
    final accepted = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
              title: const Text('Procesar tu conversación'),
              content: const Text(
                  'Para preparar el resumen, la transcripción de tu conversación se enviará al proveedor de inteligencia artificial. El resultado estará pendiente de revisión por un profesional y no sustituye atención médica. ¿Aceptas este procesamiento?'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context, false),
                    child: const Text('Ahora no')),
                FilledButton(
                    onPressed: () => Navigator.pop(context, true),
                    child: const Text('Acepto y procesar'))
              ],
            ));
    if (accepted != true || !mounted) return;
    setState(() {
      _result = widget.api.generateOrientationDraft(widget.sessionId,
          consentVersion: version, processingConsent: true);
    });
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Resumen de orientación')),
        bottomNavigationBar: const SafeArea(
            child: Padding(
          padding: EdgeInsets.fromLTRB(20, 8, 20, 12),
          child: Text(
              'La orientación no atiende emergencias. Si tienes síntomas graves, acude a urgencias o contacta los servicios de emergencia de tu localidad.',
              style: TextStyle(color: Color(0xFFAA3030), fontSize: 12)),
        )),
        body: SafeArea(
            child: FutureBuilder<Map<String, dynamic>>(
          future: _result,
          builder: (context, snapshot) {
            if (snapshot.connectionState != ConnectionState.done)
              return const Center(child: CircularProgressIndicator());
            if (snapshot.hasError) {
              final error = snapshot.error;
              return ListView(padding: const EdgeInsets.all(24), children: [
                Text(error is ApiFailure
                    ? error.message
                    : 'No se pudo consultar el resumen.'),
                const SizedBox(height: 12),
                OutlinedButton(
                    onPressed: () => setState(() {
                          _result =
                              widget.api.orientationDraft(widget.sessionId);
                        }),
                    child: const Text('Reintentar')),
                if (error is ApiFailure &&
                    error.status == 409 &&
                    widget.consentVersion?.isNotEmpty == true)
                  FilledButton(
                      onPressed: _requestProcessing,
                      child: const Text('Procesar conversación')),
              ]);
            }
            final data = snapshot.requireData;
            final report = (data['patient_report'] as List).whereType<String>();
            final slots = (data['available_slots'] as List).whereType<Map>();
            return ListView(padding: const EdgeInsets.all(24), children: [
              const Text('Pendiente de revisión por un profesional',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18)),
              const SizedBox(height: 8),
              const Text(
                  'Este resumen recoge lo que compartiste. No es un diagnóstico ni una orden médica y no confirma que se te haya asignado atención.'),
              const SizedBox(height: 20),
              const Text('Lo que compartiste',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
              if (report.isEmpty)
                const Text('No hay información para mostrar.'),
              ...report.map((line) => Padding(
                  padding: const EdgeInsets.only(top: 8), child: Text(line))),
              if (data['report_truncated'] == true)
                const Padding(
                    padding: EdgeInsets.only(top: 8),
                    child: Text('El resumen no incluye todo el relato.')),
              const SizedBox(height: 20),
              const Text('Horarios disponibles',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
              const Text(
                  'La disponibilidad puede cambiar. Aún no tienes una reserva.'),
              if (slots.isEmpty)
                const Padding(
                    padding: EdgeInsets.only(top: 8),
                    child: Text('No hay horarios disponibles.')),
              ...slots.map((slot) => Card(
                      child: ListTile(
                    title: Text(
                        slot['professional_name']?.toString() ?? 'Profesional'),
                    subtitle: Text(
                        '${slot['specialty_name'] ?? 'Especialidad'} · ${_date(slot['starts_at'])}'),
                  ))),
              const SizedBox(height: 16),
              FilledButton(
                  onPressed: () {
                    Navigator.pop(context);
                    widget.onAppointments();
                  },
                  child: const Text('Consultar y solicitar una cita')),
            ]);
          },
        )),
      );
}
