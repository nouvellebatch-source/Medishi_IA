import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';
import 'appointments_api.dart';

class LiveAppointmentsScreen extends StatefulWidget {
  const LiveAppointmentsScreen(
      {super.key, required this.api, this.openCalendar});
  final AppointmentsApi api;
  final Future<bool> Function(Uri)? openCalendar;
  @override
  State<LiveAppointmentsScreen> createState() => _LiveAppointmentsScreenState();
}

class _LiveAppointmentsScreenState extends State<LiveAppointmentsScreen> {
  List<Map<String, dynamic>> _rows = [];
  String _step = 'appointments';
  String? _professional;
  String? _error;
  bool _loading = false;
  bool _calendarBusy = false;

  @override
  void initState() {
    super.initState();
    _load('appointments');
  }

  Future<void> _load(String step, {String? id}) async {
    setState(() {
      _step = step;
      _loading = true;
      _error = null;
      _rows = [];
    });
    try {
      final rows = switch (step) {
        'appointments' => await widget.api.appointments(),
        'specialties' => await widget.api.specialties(),
        'professionals' => await widget.api.professionals(id!),
        'slots' => await widget.api.slots(id!),
        _ => <Map<String, dynamic>>[],
      };
      if (mounted)
        setState(() {
          _rows = rows;
          _loading = false;
        });
    } on ApiFailure catch (e) {
      if (mounted)
        setState(() {
          _error = e.message;
          _loading = false;
        });
    } catch (_) {
      if (mounted)
        setState(() {
          _error = 'La agenda devolvió una respuesta inesperada.';
          _loading = false;
        });
    }
  }

  Future<void> _book(Map<String, dynamic> slot) async {
    final id = slot['id'];
    if (id is! String || id.isEmpty) return;
    final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
              title: const Text('Confirmar cita'),
              content: Text(
                  '¿Deseas reservar el horario ${_date(slot['starts_at'])}?'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context, false),
                    child: const Text('Volver')),
                FilledButton(
                    onPressed: () => Navigator.pop(context, true),
                    child: const Text('Confirmar'))
              ],
            ));
    if (confirmed != true || !mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      await widget.api.book(id);
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('Cita reservada.')));
      await _load('appointments');
    } on ApiFailure catch (e) {
      if (!mounted) return;
      if (e.status == 409 && _professional != null) {
        await _load('slots', id: _professional);
        if (mounted) setState(() => _error = e.message);
      } else {
        setState(() {
          _error = e.message;
          _loading = false;
        });
      }
    }
  }

  String _date(dynamic value) {
    final date = DateTime.tryParse(value?.toString() ?? '')?.toLocal();
    if (date == null) return 'Fecha no disponible';
    String two(int number) => number.toString().padLeft(2, '0');
    return '${two(date.day)}/${two(date.month)}/${date.year} ${two(date.hour)}:${two(date.minute)}';
  }

  Future<void> _openCalendar(Map<String, dynamic> appointment) async {
    final id = appointment['appointment_id'];
    if (id is! String) return;
    final duration = await showDialog<int>(
        context: context, builder: (_) => const _CalendarDurationDialog());
    if (duration == null || !mounted) return;
    setState(() => _calendarBusy = true);
    try {
      final uri = await widget.api.googleCalendarLink(id, duration);
      final opened = await (widget.openCalendar ??
          (uri) => launchUrl(uri, mode: LaunchMode.externalApplication))(uri);
      if (mounted && !opened)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('No fue posible abrir Google Calendar.')));
    } catch (_) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text(
                'No fue posible preparar el calendario. Revisa que tu cita siga activa.')));
    } finally {
      if (mounted) setState(() => _calendarBusy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final title = switch (_step) {
      'specialties' => 'Elige una especialidad',
      'professionals' => 'Elige un profesional',
      'slots' => 'Horarios disponibles',
      _ => 'Mis citas',
    };
    return ListView(padding: const EdgeInsets.all(24), children: [
      Text(title,
          style: Theme.of(context)
              .textTheme
              .headlineSmall
              ?.copyWith(fontWeight: FontWeight.bold)),
      const SizedBox(height: 8),
      const Text('Las fechas se muestran en la hora de este dispositivo.'),
      if (_step != 'appointments')
        TextButton.icon(
            onPressed: _loading ? null : () => _load('appointments'),
            icon: const Icon(Icons.arrow_back),
            label: const Text('Volver a mis citas')),
      if (_error != null)
        Padding(
            padding: const EdgeInsets.symmetric(vertical: 12),
            child: Text(_error!, style: const TextStyle(color: Colors.red))),
      if (_loading)
        const Center(
            child: Padding(
                padding: EdgeInsets.all(20),
                child: CircularProgressIndicator()))
      else if (_rows.isEmpty && _error == null)
        const Padding(
            padding: EdgeInsets.symmetric(vertical: 20),
            child: Text('No hay resultados disponibles.')),
      if (!_loading)
        ..._rows.map((row) {
          final id = row['id'];
          final label = switch (_step) {
            'specialties' ||
            'professionals' =>
              row['name']?.toString() ?? 'Sin nombre',
            'slots' => _date(row['starts_at']),
            _ => row['specialty']?.toString() ?? 'Cita',
          };
          return Card(
              child: Column(children: [
            ListTile(
              title: Text(label),
              subtitle: _step == 'appointments'
                  ? Text('${_date(row['starts_at'])} · ${row['status'] ?? ''}')
                  : null,
              trailing: _step == 'appointments'
                  ? null
                  : const Icon(Icons.chevron_right),
              onTap: id is! String || id.isEmpty
                  ? null
                  : switch (_step) {
                      'specialties' => () => _load('professionals', id: id),
                      'professionals' => () {
                          _professional = id;
                          _load('slots', id: id);
                        },
                      'slots' => () => _book(row),
                      _ => null,
                    },
            ),
            if (_step == 'appointments' &&
                row['status'] == 'booked' &&
                row['appointment_id'] is String)
              Align(
                  alignment: Alignment.centerRight,
                  child: TextButton.icon(
                    onPressed: _calendarBusy ? null : () => _openCalendar(row),
                    icon: const Icon(Icons.calendar_today_outlined),
                    label: const Text('Añadir a Google Calendar'),
                  )),
          ]));
        }),
      const SizedBox(height: 16),
      if (_step == 'appointments')
        FilledButton.icon(
            onPressed: _loading ? null : () => _load('specialties'),
            icon: const Icon(Icons.add),
            label: const Text('Solicitar cita')),
    ]);
  }
}

class _CalendarDurationDialog extends StatefulWidget {
  const _CalendarDurationDialog();
  @override
  State<_CalendarDurationDialog> createState() =>
      _CalendarDurationDialogState();
}

class _CalendarDurationDialogState extends State<_CalendarDurationDialog> {
  final _duration = TextEditingController();
  String? _error;
  @override
  void dispose() {
    _duration.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: const Text('Añadir al calendario'),
        content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                  'La duración no está registrada en la cita. Introduce los minutos que quieres reservar en tu calendario; puedes ajustarlos allí. Se compartirá solo el título genérico y el horario.'),
              TextField(
                  controller: _duration,
                  keyboardType: TextInputType.number,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  decoration: InputDecoration(
                      labelText: 'Duración en minutos (5–480)',
                      errorText: _error)),
            ]),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Cancelar')),
          FilledButton(
              onPressed: () {
                final value = int.tryParse(_duration.text);
                if (value == null || value < 5 || value > 480) {
                  setState(() => _error = 'Introduce un número entre 5 y 480.');
                  return;
                }
                Navigator.pop(context, value);
              },
              child: const Text('Abrir Google Calendar')),
        ],
      );
}
