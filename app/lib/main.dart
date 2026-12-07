import 'package:flutter/material.dart';
import 'appointments_api.dart';
import 'live_appointments_screen.dart';
import 'orientation_result_screen.dart';
import 'local_camera_preview.dart';

void main() => runApp(const MedishiApp());

const navy = Color(0xFF293969);
const blue = Color(0xFF2E67C9);
const green = Color(0xFF16876D);
const background = Color(0xFFF5F8FD);

class MedishiApp extends StatelessWidget {
  const MedishiApp({super.key, this.appointmentsApi, this.orientationSessionId, this.orientationConsentVersion});
  /// The host application injects a configured HTTPS client and auth session.
  /// Without one the synthetic demonstration remains available.
  final AppointmentsApi? appointmentsApi;
  final String? orientationSessionId;
  final String? orientationConsentVersion;
  @override
  Widget build(BuildContext context) => MaterialApp(
        debugShowCheckedModeBanner: false,
        title: 'Medishi · Demo',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: navy),
          scaffoldBackgroundColor: background,
          useMaterial3: true,
          fontFamily: 'Roboto',
        ),
        home: Home(appointmentsApi: appointmentsApi, orientationSessionId: orientationSessionId, orientationConsentVersion: orientationConsentVersion),
      );
}

class Home extends StatefulWidget {
  const Home({super.key, this.appointmentsApi, this.orientationSessionId, this.orientationConsentVersion});
  final AppointmentsApi? appointmentsApi;
  final String? orientationSessionId;
  final String? orientationConsentVersion;
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  int page = 1;
  @override
  Widget build(BuildContext context) {
    final screens = [
      VoiceScreen(onAppointments: () => setState(() => page = 2), api: widget.appointmentsApi, orientationSessionId: widget.orientationSessionId, orientationConsentVersion: widget.orientationConsentVersion),
      StartScreen(onNavigate: (index) => setState(() => page = index)),
      widget.appointmentsApi == null ? const AppointmentsScreen() : LiveAppointmentsScreen(api: widget.appointmentsApi!),
      const HistoryScreen(),
      const ProfileScreen(),
    ];
    return Scaffold(
      appBar: AppBar(
        backgroundColor: background,
        title: Image.asset('assets/medishi-logo.png', height: 38),
        actions: [IconButton(onPressed: () => showNotice(context, 'Las notificaciones aún no están conectadas.'), icon: const Icon(Icons.notifications_none_rounded), tooltip: 'Notificaciones')],
      ),
      body: SafeArea(child: AnimatedSwitcher(
        duration: const Duration(milliseconds: 200),
        // Drop the previous page immediately so the camera is released on navigation.
        layoutBuilder: (current, previous) => current ?? const SizedBox.shrink(),
        child: KeyedSubtree(key: ValueKey(page), child: screens[page]),
      )),
      bottomNavigationBar: FloatingNavigation(
        selectedIndex: page,
        onSelected: (index) => setState(() => page = index),
      ),
    );
  }
}

class FloatingNavigation extends StatelessWidget {
  const FloatingNavigation({super.key, required this.selectedIndex, required this.onSelected});
  final int selectedIndex;
  final ValueChanged<int> onSelected;

  @override
  Widget build(BuildContext context) {
    const icons = [Icons.mic_none_rounded, Icons.home_outlined, Icons.calendar_month_outlined, Icons.folder_outlined, Icons.person_outline];
    const labels = ['Voz', 'Inicio', 'Citas', 'Historia', 'Perfil'];
    final duration = MediaQuery.disableAnimationsOf(context) ? Duration.zero : const Duration(milliseconds: 250);
    return SafeArea(
      minimum: const EdgeInsets.fromLTRB(16, 0, 16, 14),
      child: Container(
        height: 70,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(40),
          boxShadow: [BoxShadow(color: blue.withValues(alpha: .17), blurRadius: 22, offset: const Offset(0, 7))],
        ),
        child: LayoutBuilder(builder: (context, constraints) {
          final width = constraints.maxWidth / labels.length;
          return Stack(children: [
            AnimatedPositioned(
              duration: duration,
              curve: Curves.easeInOut,
              left: width * selectedIndex + (width - 52) / 2,
              top: 8,
              child: Container(
                width: 52,
                height: 52,
                decoration: BoxDecoration(
                  color: const Color(0xFFE8F0FF),
                  shape: BoxShape.circle,
                  boxShadow: [BoxShadow(color: blue.withValues(alpha: .18), blurRadius: 12)],
                ),
              ),
            ),
            Row(children: List.generate(labels.length, (index) {
              final selected = index == selectedIndex;
              return Expanded(child: Semantics(
                selected: selected,
                button: true,
                label: labels[index],
                child: InkWell(
                  borderRadius: BorderRadius.circular(35),
                  onTap: () => onSelected(index),
                  child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                    Icon(icons[index], size: 23, color: selected ? blue : navy.withValues(alpha: .65)),
                    const SizedBox(height: 2),
                    Text(labels[index], style: TextStyle(fontSize: 10, color: selected ? blue : navy, fontWeight: selected ? FontWeight.bold : FontWeight.normal)),
                  ]),
                ),
              ));
            })),
          ]);
        }),
      ),
    );
  }
}

class StartScreen extends StatelessWidget {
  const StartScreen({super.key, required this.onNavigate});
  final ValueChanged<int> onNavigate;
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(24), children: [
        const DemoTag(),
        const SizedBox(height: 22),
        Text('Hola, Ana 👋', style: Theme.of(context).textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.bold, color: navy)),
        const SizedBox(height: 6),
        const Text('Tu bienestar, acompañado en cada paso.', style: TextStyle(color: Color(0xFF64748B), fontSize: 15)),
        const SizedBox(height: 24),
        Container(
          padding: const EdgeInsets.all(22),
          decoration: BoxDecoration(color: navy, borderRadius: BorderRadius.circular(24)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('ESTAMOS PARA TI', style: TextStyle(color: Color(0xFFB6CCFF), fontWeight: FontWeight.bold, letterSpacing: 1.1, fontSize: 11)),
            const SizedBox(height: 12),
            const Text('¿Cómo te sientes hoy?', style: TextStyle(color: Colors.white, fontSize: 23, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            const Text('Conoce cómo funcionará nuestro asistente de orientación.', style: TextStyle(color: Colors.white70, height: 1.4)),
            const SizedBox(height: 18),
            const Text('Selecciona el micrófono para empezar.', style: TextStyle(color: Colors.white70)),
          ]),
        ),
        const SizedBox(height: 26),
        const SectionTitle('Tus servicios'),
        const SizedBox(height: 12),
        Row(children: [Expanded(child: ActionCard(icon: Icons.calendar_month, title: 'Mis citas', color: blue, onTap: () => onNavigate(2))), const SizedBox(width: 12), Expanded(child: ActionCard(icon: Icons.folder_outlined, title: 'Mi historia', color: green, onTap: () => onNavigate(3)))]),
        const SizedBox(height: 25),
        const SectionTitle('Próxima cita'),
        const SizedBox(height: 12),
        const InfoCard(icon: Icons.event_available, title: 'Medicina general', subtitle: 'Ejemplo de cita · Fecha por confirmar', badge: 'DEMO'),
        const SizedBox(height: 18),
        const Text('Esta pantalla usa información ficticia y no ofrece atención médica.', style: TextStyle(color: Color(0xFF718096), fontSize: 12)),
      ]);
}

class AppointmentsScreen extends StatelessWidget {
  const AppointmentsScreen({super.key});
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(24), children: [
        const DemoTag(), const SizedBox(height: 20), const PageHeading('Mis citas', 'Consulta tus citas y horarios disponibles.'),
        const SizedBox(height: 22), const SectionTitle('Próximas'), const SizedBox(height: 12),
        const InfoCard(icon: Icons.event_available, title: 'Medicina general', subtitle: 'Cita ficticia · Fecha por confirmar', badge: 'EJEMPLO'),
        const SizedBox(height: 24), const SectionTitle('Horarios disponibles'), const SizedBox(height: 12),
        const InfoCard(icon: Icons.schedule, title: 'Medicina general', subtitle: 'Horario de demostración', badge: 'DEMO'),
        const SizedBox(height: 16), FilledButton.icon(onPressed: () => showNotice(context, 'La aplicación móvil aún no está conectada con la API. No se reservó ninguna cita.'), icon: const Icon(Icons.add), label: const Text('Solicitar cita')),
      ]);
}

class HistoryScreen extends StatelessWidget {
  const HistoryScreen({super.key});
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(24), children: [
        const DemoTag(), const SizedBox(height: 20), const PageHeading('Mi historia', 'Tus documentos en un solo lugar.'),
        const SizedBox(height: 22), const InfoCard(icon: Icons.description_outlined, title: 'Constancia de prueba', subtitle: 'Documento ficticio · Sin validez clínica', badge: 'DEMO'),
        const SizedBox(height: 12), const InfoCard(icon: Icons.receipt_long_outlined, title: 'Recibo de prueba', subtitle: 'Documento ficticio · Sin valor comercial', badge: 'DEMO'),
        const SizedBox(height: 20), const Text('Los documentos mostrados son ejemplos locales.', style: TextStyle(color: Color(0xFF64748B))),
      ]);
}

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});
  @override
  Widget build(BuildContext context) => ListView(padding: const EdgeInsets.all(24), children: [
        const DemoTag(), const SizedBox(height: 20), const PageHeading('Mi perfil', 'Preferencias y datos de la cuenta.'), const SizedBox(height: 22),
        const InfoCard(icon: Icons.person_outline, title: 'Ana Prueba', subtitle: 'Paciente de demostración', badge: 'DEMO'),
        const SizedBox(height: 16),
        ...['Datos personales', 'Notificaciones', 'Privacidad y permisos'].map((name) => Card(child: ListTile(title: Text(name), trailing: const Icon(Icons.chevron_right), onTap: () => showNotice(context, 'Esta función está pendiente de integración.')))),
      ]);
}

class VoiceScreen extends StatefulWidget {
  const VoiceScreen({super.key, required this.onAppointments, this.api, this.orientationSessionId, this.orientationConsentVersion});
  final VoidCallback onAppointments;
  final AppointmentsApi? api;
  final String? orientationSessionId;
  final String? orientationConsentVersion;

  @override
  State<VoiceScreen> createState() => _VoiceScreenState();
}

class _VoiceScreenState extends State<VoiceScreen>
    with SingleTickerProviderStateMixin {
  late final AnimationController _wave = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 580),
  );
  bool _listening = false;
  bool _showResult = false;
  bool _processing = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _updateAnimation();
  }

  void _updateAnimation() {
    if (_listening && !MediaQuery.disableAnimationsOf(context)) {
      if (!_wave.isAnimating) _wave.repeat(reverse: true);
    } else {
      _wave.reset();
    }
  }

  Future<void> _toggle() async {
    if (_listening) {
      setState(() {
        _listening = false;
        _processing = true;
      });
      _updateAnimation();
      await Future<void>.delayed(const Duration(milliseconds: 800));
      if (!mounted) return;
      setState(() {
        _processing = false;
        _showResult = true;
      });
      return;
    }
    setState(() {
      _showResult = false;
      _listening = true;
    });
    _updateAnimation();
  }

  @override
  void dispose() {
    _wave.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(appBar: AppBar(title: const Text('Orientación')), body: SafeArea(child: ListView(padding: const EdgeInsets.all(24), children: [
        const DemoTag(), const SizedBox(height: 30), const Icon(Icons.mic_none_rounded, size: 68, color: blue), const SizedBox(height: 20),
        const PageHeading('Cuéntanos cómo te sientes', 'Pulsa el botón para probar la conversación.'),
        const SizedBox(height: 24),
        if (_listening) ...[
          const Text('Hola, ¿cómo te sientes hoy?',
              style: TextStyle(fontWeight: FontWeight.bold, color: navy)),
          const SizedBox(height: 12),
          ExcludeSemantics(child: SizedBox(
            height: 48,
            child: AnimatedBuilder(
              animation: _wave,
              builder: (context, _) => Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: List.generate(9, (index) {
                  final peak = const [14, 26, 17, 35, 42, 21, 32, 16, 12][index];
                  final phase = index.isEven ? _wave.value : 1 - _wave.value;
                  return Container(
                    width: 6, height: 8 + peak * (.35 + .5 * phase),
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    decoration: BoxDecoration(color: blue, borderRadius: BorderRadius.circular(4)),
                  );
                }),
              ),
            ),
          )),
          Semantics(liveRegion: true, child: const Text('Escuchando · Simulación')),
          const SizedBox(height: 12),
        ],
        if (_processing) ...[
          const CircularProgressIndicator(),
          const SizedBox(height: 12),
          Semantics(liveRegion: true, child: const Text('Preparando el resumen de ejemplo…')),
          const SizedBox(height: 20),
        ],
        if (_showResult) ...[
          const SectionTitle('Resumen de ejemplo'),
          const SizedBox(height: 8),
          const Text('Aquí aparecerá lo que compartiste y una orientación para revisar con un profesional.'),
          const SizedBox(height: 20),
          const SectionTitle('Profesionales de ejemplo'),
          const InfoCard(icon: Icons.person_outline, title: 'Dra. Valeria Ríos', subtitle: 'Pediatría · Horario por confirmar', badge: 'DEMO'),
          const InfoCard(icon: Icons.person_outline, title: 'Dr. Mateo Salcedo', subtitle: 'Medicina familiar · Horario por confirmar', badge: 'DEMO'),
          const SizedBox(height: 12),
          const Text('El resultado deberá ser revisado por un profesional. En una emergencia, usa el canal de urgencias de tu localidad.'),
          const SizedBox(height: 16),
          OutlinedButton(
            onPressed: widget.onAppointments,
            child: const Text('Ver citas'),
          ),
          const SizedBox(height: 16),
        ],
        const LocalCameraPreview(),
        if (widget.api != null && widget.orientationSessionId != null) ...[
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => OrientationResultScreen(api: widget.api!, sessionId: widget.orientationSessionId!, onAppointments: widget.onAppointments, consentVersion: widget.orientationConsentVersion))),
            icon: const Icon(Icons.description_outlined),
            label: const Text('Ver resumen de orientación'),
          ),
        ],
        const SizedBox(height: 18),
        const Text('Este servicio no está disponible y no reemplaza la atención de urgencias. Si tienes una emergencia, comunícate con los servicios de emergencia de tu localidad.', style: TextStyle(color: Color(0xFFAA3030), height: 1.4)),
        const SizedBox(height: 24),
        FilledButton(onPressed: _processing ? null : _toggle, child: Text(_listening ? 'Finalizar simulación' : 'Simular conversación')),
      ])));
}

class DemoTag extends StatelessWidget {
  const DemoTag({super.key});
  @override
  Widget build(BuildContext context) => Align(alignment: Alignment.centerLeft, child: Container(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5), decoration: BoxDecoration(color: const Color(0xFFE3EDFF), borderRadius: BorderRadius.circular(20)), child: const Text('PROTOTIPO · DATOS FICTICIOS', style: TextStyle(color: blue, fontWeight: FontWeight.w700, fontSize: 10, letterSpacing: .4))));
}

class PageHeading extends StatelessWidget {
  const PageHeading(this.title, this.subtitle, {super.key});
  final String title, subtitle;
  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(title, style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: navy, fontWeight: FontWeight.bold)), const SizedBox(height: 8), Text(subtitle, style: const TextStyle(color: Color(0xFF64748B), height: 1.4))]);
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.title, {super.key});
  final String title;
  @override
  Widget build(BuildContext context) => Text(title, style: const TextStyle(color: navy, fontSize: 18, fontWeight: FontWeight.bold));
}

class ActionCard extends StatelessWidget {
  const ActionCard({super.key, required this.icon, required this.title, required this.color, required this.onTap});
  final IconData icon;
  final String title;
  final Color color;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) => Material(color: Colors.white, borderRadius: BorderRadius.circular(20), child: InkWell(borderRadius: BorderRadius.circular(20), onTap: onTap, child: Padding(padding: const EdgeInsets.all(18), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Icon(icon, color: color, size: 30), const SizedBox(height: 20), Text(title, style: const TextStyle(color: navy, fontWeight: FontWeight.bold))]))));
}

class InfoCard extends StatelessWidget {
  const InfoCard({super.key, required this.icon, required this.title, required this.subtitle, required this.badge});
  final IconData icon;
  final String title, subtitle, badge;
  @override
  Widget build(BuildContext context) => Card(color: Colors.white, elevation: 0, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)), child: Padding(padding: const EdgeInsets.all(16), child: Row(children: [Container(padding: const EdgeInsets.all(10), decoration: BoxDecoration(color: const Color(0xFFEAF1FF), borderRadius: BorderRadius.circular(12)), child: Icon(icon, color: blue)), const SizedBox(width: 14), Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(title, style: const TextStyle(color: navy, fontWeight: FontWeight.bold)), const SizedBox(height: 5), Text(subtitle, style: const TextStyle(color: Color(0xFF718096), fontSize: 12))])), const SizedBox(width: 5), Text(badge, style: const TextStyle(color: green, fontSize: 9, fontWeight: FontWeight.bold))])));
}

void showNotice(BuildContext context, String message) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
