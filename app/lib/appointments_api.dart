import 'dart:convert';
import 'package:http/http.dart' as http;

/// The login implementation supplies a short-lived token at runtime.
/// Never put a patient token in a build configuration or source file.
abstract interface class AuthSession {
  Future<String?> accessToken();
}

class ApiFailure implements Exception {
  const ApiFailure(this.message, {this.status});
  final String message;
  final int? status;
}

class AppointmentsApi {
  AppointmentsApi(
      {required this.baseUrl, required this.session, required this.client}) {
    if (baseUrl.scheme != 'https' ||
        baseUrl.host.isEmpty ||
        baseUrl.userInfo.isNotEmpty ||
        baseUrl.hasQuery ||
        baseUrl.hasFragment ||
        (baseUrl.path.isNotEmpty && baseUrl.path != '/')) {
      throw ArgumentError(
          'La URL de la API debe ser un origen HTTPS sin ruta.');
    }
  }
  final Uri baseUrl;
  final AuthSession session;
  final http.Client client;

  Future<dynamic> _request(String method, String path,
      {Map<String, String>? query,
      Map<String, dynamic>? body,
      String conflictMessage =
          'Este horario ya no está disponible. Elige otro.'}) async {
    final token = await session.accessToken();
    if (token == null || token.isEmpty) {
      throw const ApiFailure('Inicia sesión para consultar tu agenda.',
          status: 401);
    }
    final uri = baseUrl.replace(path: path, queryParameters: query);
    final request = http.Request(method, uri)
      ..followRedirects = false
      ..headers.addAll(
          {'Authorization': 'Bearer $token', 'Accept': 'application/json'});
    if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(body);
    }
    late http.Response response;
    try {
      response = await (() async =>
              http.Response.fromStream(await client.send(request)))()
          .timeout(const Duration(seconds: 15));
    } catch (_) {
      throw const ApiFailure(
          'No fue posible conectar con la agenda. Intenta nuevamente.');
    }
    if (response.statusCode == 401 || response.statusCode == 403) {
      throw ApiFailure(
          'Tu sesión no está autorizada. Inicia sesión nuevamente.',
          status: response.statusCode);
    }
    if (response.statusCode == 409) {
      throw ApiFailure(conflictMessage, status: 409);
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw ApiFailure('No fue posible completar la solicitud.',
          status: response.statusCode);
    }
    try {
      return jsonDecode(response.body);
    } catch (_) {
      throw const ApiFailure('La agenda devolvió una respuesta inesperada.');
    }
  }

  Future<List<Map<String, dynamic>>> _list(String path,
      [Map<String, String>? query]) async {
    final data = await _request('GET', path, query: query);
    try {
      return (data as List)
          .map((row) => Map<String, dynamic>.from(row as Map))
          .toList();
    } catch (_) {
      throw const ApiFailure('La agenda devolvió una respuesta inesperada.');
    }
  }

  Future<List<Map<String, dynamic>>> specialties() => _list('/v1/specialties');
  Future<List<Map<String, dynamic>>> professionals(String specialtyId) =>
      _list('/v1/professionals', {'specialty_id': specialtyId});
  Future<List<Map<String, dynamic>>> slots(String professionalId) =>
      _list('/v1/slots', {'professional_id': professionalId});
  Future<List<Map<String, dynamic>>> appointments() =>
      _list('/v1/appointments');

  static final _id = RegExp(
      r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$');

  Future<Map<String, dynamic>> orientationDraft(String sessionId) async {
    if (!_id.hasMatch(sessionId))
      throw const ApiFailure('Sesión de orientación no válida.');
    final result = await _request(
        'GET', '/v1/orientation/sessions/$sessionId/draft',
        conflictMessage: 'El resumen todavía no está disponible.');
    return _validateOrientationDraft(result);
  }

  Future<Map<String, dynamic>> generateOrientationDraft(String sessionId,
      {required String consentVersion, required bool processingConsent}) async {
    if (!_id.hasMatch(sessionId) ||
        consentVersion.isEmpty ||
        consentVersion.length > 64 ||
        !processingConsent) {
      throw const ApiFailure(
          'Se requiere consentimiento para procesar la conversación.');
    }
    final result = await _request(
        'POST', '/v1/orientation/sessions/$sessionId/draft',
        body: {'processing_consent': true, 'consent_version': consentVersion},
        conflictMessage:
            'La transcripción o el resumen todavía no están disponibles.');
    return _validateOrientationDraft(result);
  }

  Map<String, dynamic> _validateOrientationDraft(dynamic result) {
    if (result is! Map ||
        result['status'] != 'review_pending' ||
        result['patient_report'] is! List ||
        result['available_slots'] is! List ||
        result['report_truncated'] is! bool) {
      throw const ApiFailure('El resumen no está disponible en este momento.');
    }
    return Map<String, dynamic>.from(result);
  }

  Future<Uri> googleCalendarLink(
      String appointmentId, int durationMinutes) async {
    if (!_id.hasMatch(appointmentId) ||
        durationMinutes < 5 ||
        durationMinutes > 480) {
      throw const ApiFailure('Selecciona una cita y una duración válidas.');
    }
    final result = await _request(
        'GET', '/v1/appointments/$appointmentId/calendar/google',
        query: {'duration_minutes': '$durationMinutes'},
        conflictMessage: 'La cita ya no está activa.');
    if (result is! Map ||
        result['duration_minutes'] != durationMinutes ||
        result['url'] is! String) {
      throw const ApiFailure('No fue posible preparar el calendario.');
    }
    final uri = Uri.tryParse(result['url'] as String);
    if (uri == null ||
        uri.scheme != 'https' ||
        uri.host != 'calendar.google.com' ||
        uri.path != '/calendar/render' ||
        uri.userInfo.isNotEmpty ||
        uri.hasFragment) {
      throw const ApiFailure('El enlace de calendario no es válido.');
    }
    final params = uri.queryParametersAll;
    final dates = params['dates'];
    if (params.length != 3 ||
        params['action']?.length != 1 ||
        params['action']?.single != 'TEMPLATE' ||
        params['text']?.length != 1 ||
        params['text']?.single != 'Cita Medishi' ||
        dates?.length != 1 ||
        !RegExp(r'^\d{8}T\d{6}Z/\d{8}T\d{6}Z$').hasMatch(dates!.single)) {
      throw const ApiFailure('El enlace de calendario no es válido.');
    }
    return uri;
  }

  Future<void> book(String slotId) async {
    dynamic result;
    try {
      result =
          await _request('POST', '/v1/appointments', body: {'slot_id': slotId});
    } on ApiFailure catch (e) {
      if (e.status == 401 || e.status == 403 || e.status == 409) rethrow;
      throw const ApiFailure(
          'No se pudo confirmar la reserva. Consulta tus citas antes de volver a intentarlo.');
    }
    if (result is! Map ||
        result['status'] != 'booked' ||
        result['slot_id'] != slotId ||
        result['appointment_id'] is! String ||
        (result['appointment_id'] as String).isEmpty) {
      throw const ApiFailure(
          'No se pudo confirmar la reserva. Consulta tus citas antes de volver a intentarlo.');
    }
  }
}
