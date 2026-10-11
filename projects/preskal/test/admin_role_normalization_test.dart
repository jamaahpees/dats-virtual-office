import 'package:aplikasiabsensi/models/app_user.dart';
import 'package:aplikasiabsensi/screens/admin_user_management_screen.dart';
import 'package:aplikasiabsensi/services/admin_user_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('AppUser role normalization', () {
    test('maps legacy pegawai role to user', () {
      final user = AppUser.fromJson(const {
        'id': '1',
        'username': 'legacy-user',
        'full_name': 'Legacy User',
        'role': 'pegawai',
        'nik_nip': '123',
        'is_active': true,
        'work_radius_meters': 200,
      });

      expect(user.role, 'user');
      expect(user.isAdmin, isFalse);
    });
  });

  group('Admin add user dialog roles', () {
    testWidgets('shows only admin and user roles in dropdown', (
      WidgetTester tester,
    ) async {
      await tester.pumpWidget(
        MaterialApp(
          home: AdminUserManagementScreen(service: _FakeAdminUserService()),
        ),
      );

      await tester.pumpAndSettle();

      expect(find.text('Tambah User'), findsOneWidget);
      await tester.tap(find.text('Tambah User'));
      await tester.pumpAndSettle();

      expect(find.text('Role'), findsOneWidget);
      await tester.tap(find.byType(DropdownButtonFormField<String>));
      await tester.pumpAndSettle();

      expect(find.text('admin'), findsWidgets);
      expect(find.text('user'), findsWidgets);
      expect(find.text('pegawai'), findsNothing);
    });
  });
}

class _FakeAdminUserService extends AdminUserService {
  @override
  Future<List<AppUser>> fetchUsers() async => const [];
}
