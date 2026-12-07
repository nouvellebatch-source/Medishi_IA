import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:medishi_demo/main.dart';

void main() {
  testWidgets('navega por pantallas de demostración', (tester) async {
    await tester.pumpWidget(const MedishiApp());
    expect(find.text('Hola, Ana 👋'), findsOneWidget);
    await tester.tap(find.text('Citas').last);
    await tester.pumpAndSettle();
    expect(find.text('Horarios disponibles'), findsOneWidget);
    await tester.tap(find.text('Historia').last);
    await tester.pumpAndSettle();
    expect(find.text('Constancia de prueba'), findsOneWidget);
  });

  testWidgets('inicia y finaliza la simulación de voz', (tester) async {
    await tester.pumpWidget(const MedishiApp());
    expect(find.text('Cuéntanos cómo te sientes'), findsNothing);
    await tester.tap(find.text('Voz'));
    await tester.pumpAndSettle();
    final start = find.text('Simular conversación');
    await tester.scrollUntilVisible(start, 180, scrollable: find.byType(Scrollable).last);
    await tester.tap(start);
    await tester.pump(const Duration(milliseconds: 120));
    await tester.scrollUntilVisible(find.text('Escuchando · Simulación'), -120,
        scrollable: find.byType(Scrollable).last);
    expect(find.text('Escuchando · Simulación'), findsOneWidget);
    final stop = find.text('Finalizar simulación');
    await tester.scrollUntilVisible(stop, 180, scrollable: find.byType(Scrollable).last);
    await tester.tap(stop);
    await tester.pumpAndSettle();
    expect(find.text('Escuchando · Simulación'), findsNothing);
    await tester.scrollUntilVisible(find.text('Resumen de ejemplo'), -120,
        scrollable: find.byType(Scrollable).last);
    expect(find.text('Resumen de ejemplo'), findsOneWidget);
  });
}
