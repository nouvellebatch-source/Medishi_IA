import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:medishi_demo/appointments_api.dart';

class TestSession implements AuthSession {
  TestSession(this.token);
  final String? token;
  @override
  Future<String?> accessToken() async => token;
}

void main() {
  test('uses session token, encodes filters and sends booking body', () async {
    final requests = <http.Request>[];
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: TestSession('synthetic-token'),
        client: MockClient((request) async {
          requests.add(request);
          return http.Response(
              request.method == 'POST'
                  ? '{"status":"booked","slot_id":"franja 1","appointment_id":"a1"}'
                  : '[]',
              request.method == 'POST' ? 201 : 200);
        }));
    await api.specialties();
    await api.professionals('especialidad 1');
    await api.slots('profesional 1');
    await api.appointments();
    await api.book('franja 1');
    expect(
        requests.every(
            (r) => r.headers['Authorization'] == 'Bearer synthetic-token'),
        isTrue);
    expect(requests[1].url.queryParameters['specialty_id'], 'especialidad 1');
    expect(requests[2].url.queryParameters['professional_id'], 'profesional 1');
    expect(jsonDecode(requests.last.body), {'slot_id': 'franja 1'});
  });

  test(
      'rejects missing session without network traffic and rejects non-HTTPS URL',
      () async {
    var calls = 0;
    final client = MockClient((request) async {
      calls++;
      return http.Response('[]', 200);
    });
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: TestSession(null),
        client: client);
    await expectLater(api.specialties(),
        throwsA(isA<ApiFailure>().having((e) => e.status, 'status', 401)));
    expect(calls, 0);
    expect(
        () => AppointmentsApi(
            baseUrl: Uri.parse('http://example.test'),
            session: TestSession('x'),
            client: client),
        throwsArgumentError);
  });

  test('reports a booking conflict without exposing server body', () async {
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: TestSession('synthetic-token'),
        client: MockClient(
            (request) async => http.Response('private server message', 409)));
    await expectLater(
        api.book('franja-1'),
        throwsA(isA<ApiFailure>().having((e) => e.status, 'status', 409).having(
            (e) => e.message.contains('private'),
            'does not expose body',
            false)));
  });

  test('rejects an incomplete booking response and disables redirects',
      () async {
    final api = AppointmentsApi(
        baseUrl: Uri.parse('https://api.example.test'),
        session: TestSession('synthetic-token'),
        client: MockClient((request) async {
          expect(request.followRedirects, isFalse);
          return http.Response('{"status":"booked"}', 201);
        }));
    await expectLater(
        api.book('franja-1'),
        throwsA(isA<ApiFailure>().having(
            (e) => e.message, 'message', contains('Consulta tus citas'))));
  });
}
