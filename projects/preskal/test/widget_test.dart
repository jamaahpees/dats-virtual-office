// This is a basic Flutter widget test.
//
// To perform an interaction with a widget in your test, use the WidgetTester
// utility in the flutter_test package. For example, you can send tap and scroll
// gestures. You can also use WidgetTester to find child widgets in the widget
// tree, read text, and verify that the values of widget properties are correct.

import 'package:aplikasiabsensi/main.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('Login screen smoke test', (WidgetTester tester) async {
    // Build our app and trigger a frame.
    await tester.pumpWidget(const PresKalApp(initialRoute: '/login'));

    // Verify that login screen is shown.
    expect(find.text('Masuk PresKal'), findsOneWidget);
    expect(find.text('Username Pegawai'), findsOneWidget);
  });
}
