import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:medishi_demo/appointments_api.dart';
import 'package:medishi_demo/live_appointments_screen.dart';
import 'package:medishi_demo/orientation_result_screen.dart';

class _Session implements AuthSession {
  @override
  Future<String?> accessToken() async => 'synthetic-session';
}

const _id = '123e4567-e89b-42d3-a456-426614174000';
final _calendarUrl = Uri.https('calendar.google.com', '/calendar/render', {
  'action': 'TEMPLATE',
  'text': 'Cita Medishi',
  'dates': '20300501T150000Z/20300501T153000Z',
}).toString();

void main() {
  testWidgets(
      'processing requires explicit consent and sends version to the API',
      (tester) async {
    var posts = 0;
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: _Session(),
        client: MockClient((request) async {
          if (request.method == 'GET') return http.Response('{}', 409);
          posts++;
          expectSync(jsonDecode(request.body),
              {'processing_consent': true, 'consent_version': 'synthetic-v1'});
          return http.Response(
              jsonEncode({
                'status': 'review_pending',
                'patient_report': ['Relato ficticio'],
                'report_truncated': false,
                'available_slots': []
              }),
              200);
        }));
    await tester.pumpWidget(MaterialApp(
        home: OrientationResultScreen(
            api: api,
            sessionId: _id,
            consentVersion: 'synthetic-v1',
            onAppointments: () {})));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Procesar conversación'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ahora no'));
    await tester.pumpAndSettle();
    expect(posts, 0);
    await tester.tap(find.text('Procesar conversación'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Acepto y procesar'));
    await tester.pumpAndSettle();
    expect(posts, 1);
    expect(find.text('Relato ficticio'), findsOneWidget);
    expect(find.textContaining('La orientación no atiende emergencias.'),
        findsOneWidget);
  });
  testWidgets(
      'shows patient report and actual available slots as pending review',
      (tester) async {
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: _Session(),
        client: MockClient((request) async {
          expectSync(request.url.path, '/v1/orientation/sessions/$_id/draft');
          return http.Response(
              jsonEncode({
                'status': 'review_pending',
                'patient_report': ['Relato ficticio'],
                'report_truncated': false,
                'available_slots': [
                  {
                    'slot_id': 's1',
                    'professional_id': 'p1',
                    'professional_name': 'Dra. Prueba',
                    'specialty_id': 'sp1',
                    'specialty_name': 'Pediatría',
                    'starts_at': '2030-05-01T15:00:00Z'
                  }
                ],
              }),
              200);
        }));
    await tester.pumpWidget(MaterialApp(
        home: OrientationResultScreen(
            api: api, sessionId: _id, onAppointments: () {})));
    await tester.pumpAndSettle();
    expect(find.text('Relato ficticio'), findsOneWidget);
    expect(find.text('Dra. Prueba'), findsOneWidget);
    expect(find.textContaining('Pendiente de revisión'), findsOneWidget);
    expect(find.textContaining('Aún no tienes una reserva.'), findsOneWidget);
  });

  testWidgets(
      'calendar requires explicit duration and opens validated generic URL',
      (tester) async {
    Uri? opened;
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: _Session(),
        client: MockClient((request) async {
          if (request.url.path.endsWith('/calendar/google')) {
            expectSync(request.url.queryParameters['duration_minutes'], '30');
            return http.Response(
                jsonEncode({'url': _calendarUrl, 'duration_minutes': 30}), 200);
          }
          return http.Response(
              jsonEncode([
                {
                  'id': 'slot',
                  'appointment_id': _id,
                  'specialty': 'Pediatría',
                  'status': 'booked',
                  'starts_at': '2030-05-01T15:00:00Z'
                }
              ]),
              200);
        }));
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: LiveAppointmentsScreen(
                api: api,
                openCalendar: (uri) async {
                  opened = uri;
                  return true;
                }))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Añadir a Google Calendar'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Abrir Google Calendar'));
    await tester.pumpAndSettle();
    expect(find.text('Introduce un número entre 5 y 480.'), findsOneWidget);
    expect(opened, isNull);
    await tester.enterText(find.byType(TextField), '30');
    await tester.tap(find.text('Abrir Google Calendar'));
    await tester.pumpAndSettle();
    expect(opened.toString(), _calendarUrl);
  });

  test('refuses a calendar link with unexpected clinical data', () async {
    final uri = Uri.https('calendar.google.com', '/calendar/render', {
      'action': 'TEMPLATE',
      'text': 'Cita Medishi',
      'dates': '20300501T150000Z/20300501T153000Z',
      'details': 'información privada'
    });
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: _Session(),
        client: MockClient((request) async => http.Response(
            jsonEncode({'url': uri.toString(), 'duration_minutes': 30}), 200)));
    await expectLater(
        api.googleCalendarLink(_id, 30), throwsA(isA<ApiFailure>()));
  });
}
