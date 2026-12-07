import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:medishi_demo/appointments_api.dart';
import 'package:medishi_demo/live_appointments_screen.dart';

class _Session implements AuthSession {
  @override
  Future<String?> accessToken() async => 'synthetic-session';
}

void main() {
  testWidgets(
      'allows choosing specialty, professional and slot before confirming booking',
      (tester) async {
    var booked = false;
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: _Session(),
        client: MockClient((request) async {
          if (request.url.path == '/v1/specialties')
            return http.Response('[{"id":"sp1","name":"Pediatría"}]', 200);
          if (request.url.path == '/v1/professionals')
            return http.Response(
                '[{"id":"p1","name":"Dra. Prueba","specialty_id":"sp1"}]', 200);
          if (request.url.path == '/v1/slots')
            return http.Response(
                '[{"id":"s1","starts_at":"2030-05-01T15:00:00Z","specialty":"Pediatría","professional_id":"p1"}]',
                200);
          if (request.method == 'POST') {
            booked = true;
            return http.Response(
                '{"status":"booked","slot_id":"s1","appointment_id":"a1"}',
                201);
          }
          return http.Response(
              booked
                  ? '[{"id":"s1","appointment_id":"a1","specialty":"Pediatría","starts_at":"2030-05-01T15:00:00Z","status":"booked"}]'
                  : '[]',
              200);
        }));
    await tester.pumpWidget(
        MaterialApp(home: Scaffold(body: LiveAppointmentsScreen(api: api))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Solicitar cita'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Pediatría'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Dra. Prueba'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(ListTile));
    await tester.pumpAndSettle();
    expect(booked, false);
    await tester.tap(find.text('Confirmar'));
    await tester.pumpAndSettle();
    expect(booked, true);
    expect(find.text('Pediatría'), findsOneWidget);
  });
}
