import 'package:aplikasiabsensi/models/app_user.dart';
import 'package:aplikasiabsensi/models/user_profile.dart';
import 'package:aplikasiabsensi/screens/profile_settings_screen.dart';
import 'package:aplikasiabsensi/services/auth_service.dart';
import 'package:aplikasiabsensi/services/profile_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('permanent profile fields render as read-only', (tester) async {
    await _pumpScreen(tester);

    final usernameNikField = tester.widget<TextFormField>(
      find.byKey(const Key('profile_username_nik_field')),
    );
    final jabatanField = tester.widget<TextFormField>(
      find.byKey(const Key('profile_jabatan_field')),
    );
    final statusPegawaiField = tester.widget<TextFormField>(
      find.byKey(const Key('profile_status_pegawai_field')),
    );

    expect(usernameNikField.enabled, isFalse);
    expect(jabatanField.enabled, isFalse);
    expect(statusPegawaiField.enabled, isFalse);

    expect(find.text('1234567890'), findsOneWidget);
    expect(find.text('Staff'), findsOneWidget);
    expect(find.text('Aktif'), findsOneWidget);
  });

  testWidgets('self password change rejects mismatched confirmation', (
    tester,
  ) async {
    await _pumpScreen(tester);

    await tester.tap(find.widgetWithText(OutlinedButton, 'Ganti Password'));
    await tester.pumpAndSettle();

    await tester.enterText(
      find.widgetWithText(TextField, 'Password lama'),
      'lama1234',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Password baru'),
      'baru1234',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Konfirmasi password baru'),
      'beda1234',
    );

    await tester.tap(find.widgetWithText(FilledButton, 'Simpan Password'));
    await tester.pump();

    expect(find.text('Konfirmasi password baru tidak sama.'), findsOneWidget);
  });

  testWidgets('self password change submits valid payload', (tester) async {
    String? currentPassword;
    String? newPassword;

    final authService = _FakeAuthService(
      onChangeOwnPassword:
          ({required oldPassword, required nextPassword}) async {
            currentPassword = oldPassword;
            newPassword = nextPassword;
          },
    );

    await _pumpScreen(tester, authService: authService);

    await tester.tap(find.widgetWithText(OutlinedButton, 'Ganti Password'));
    await tester.pumpAndSettle();

    await tester.enterText(
      find.widgetWithText(TextField, 'Password lama'),
      'lama1234',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Password baru'),
      'baru1234',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Konfirmasi password baru'),
      'baru1234',
    );

    await tester.tap(
      find.descendant(
        of: find.byType(AlertDialog),
        matching: find.widgetWithText(FilledButton, 'Simpan Password'),
      ),
    );
    await tester.pumpAndSettle();

    expect(authService.changeOwnPasswordCallCount, 1);
    expect(currentPassword, 'lama1234');
    expect(newPassword, 'baru1234');
    expect(find.text('Password berhasil diganti.'), findsOneWidget);
  });
}

Future<void> _pumpScreen(
  WidgetTester tester, {
  ProfileService? profileService,
  AuthService? authService,
}) async {
  await tester.pumpWidget(
    MaterialApp(
      home: ProfileSettingsScreen(
        profileService: profileService ?? _FakeProfileService(),
        authService: authService ?? _FakeAuthService(),
      ),
    ),
  );

  await tester.pumpAndSettle();
}

class _FakeProfileService extends ProfileService {
  @override
  Future<UserProfile> loadProfile() async {
    return const UserProfile(
      name: 'Test User',
      employeeType: 'ASN',
      identityType: ProfileService.combinedIdentityType,
      identityNumber: '1234567890',
      workLocation: 'Kantor Test',
      snvt: 'OPSDA Kalimantan V',
      jabatan: 'Staff',
      statusPegawai: 'Aktif',
    );
  }

  @override
  Future<void> saveProfile(UserProfile profile) async {}
}

class _FakeAuthService extends AuthService {
  _FakeAuthService({this.onChangeOwnPassword});

  final Future<void> Function({
    required String oldPassword,
    required String nextPassword,
  })?
  onChangeOwnPassword;

  int changeOwnPasswordCallCount = 0;

  @override
  Future<AppUser> changeOwnPassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    changeOwnPasswordCallCount += 1;
    final handler = onChangeOwnPassword;
    if (handler != null) {
      await handler(oldPassword: currentPassword, nextPassword: newPassword);
    }

    return AppUser(
      id: '1',
      username: 'test_user',
      fullName: 'Test User',
      role: 'user',
      nikNip: '1234567890',
      isActive: true,
      workLat: 3.3254742475410577,
      workLng: 117.58197895898047,
      workRadiusMeters: 200,
      workLocation: 'Kantor Test',
      jabatan: 'Staff',
      statusPegawai: 'aktif',
    );
  }
}
