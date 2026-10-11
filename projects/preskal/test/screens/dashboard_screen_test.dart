import 'package:aplikasiabsensi/models/special_attendance_request.dart';
import 'package:aplikasiabsensi/screens/admin_special_attendance_review_screen.dart';
import 'package:aplikasiabsensi/services/connection_status_service.dart';
import 'package:aplikasiabsensi/screens/dashboard_screen.dart';
import 'package:aplikasiabsensi/screens/special_attendance_request_screen.dart';
import 'package:aplikasiabsensi/screens/special_attendance_status_screen.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<Map<Permission, PermissionStatus>> grantedPermissions() async => {
  Permission.camera: PermissionStatus.granted,
  Permission.location: PermissionStatus.granted,
};

void main() {
  testWidgets(
    'user dashboard exposes submission and status routes without admin review',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1200, 1600));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      final now = DateTime.now();
      SharedPreferences.setMockInitialValues({
        kPrefUsername: 'test_user',
        kPrefUserRole: 'user',
        kPrefProfileName: 'Test User',
        kPrefProfileEmployeeType: 'ASN',
        kPrefProfileIdentityType: 'NIP/NIK',
        kPrefProfileIdentityNumber: '123456',
        kPrefProfileWorkLocation: 'Kantor Test',
        kPrefProfileSnvt: 'OPSDA Kalimantan V',
        kPrefSpecialPermIzin: true,
        kPrefLastMonitoringTime: now
            .subtract(const Duration(minutes: 5))
            .toIso8601String(),
        kPrefLastActionTime: now
            .subtract(const Duration(hours: 1))
            .toIso8601String(),
        kPrefLastActionType: 'masuk',
      });

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardScreen(
            connectionStatusService: ConnectionStatusService(
              trustedNowLoader: () async => (time: now, ntpVerified: true),
            ),
            skipRealtimeNotifications: true,
            permissionRequester: grantedPermissions,
          ),
          onGenerateRoute: (settings) {
            if (settings.name == '/camera') {
              return MaterialPageRoute<void>(
                builder: (_) => const Scaffold(body: Text('Fake Camera Page')),
              );
            }
            if (settings.name == '/profile-settings') {
              return MaterialPageRoute<void>(
                builder: (_) =>
                    const Scaffold(body: Text('Fake Profile Settings')),
              );
            }
            if (settings.name ==
                SpecialAttendanceContract.userSubmissionRoute) {
              return MaterialPageRoute<void>(
                builder: (_) => const SpecialAttendanceRequestScreen(),
              );
            }
            if (settings.name == SpecialAttendanceContract.userStatusRoute) {
              return MaterialPageRoute<void>(
                builder: (_) => const SpecialAttendanceStatusScreen(),
              );
            }
            return null;
          },
        ),
      );

      await tester.pumpAndSettle();

      expect(find.text('Absen Masuk'), findsOneWidget);
      expect(find.text('Absen Pulang'), findsOneWidget);
      expect(find.text('Absen Monitoring'), findsOneWidget);
      expect(find.text('Ajukan Izin / Sakit / Cuti'), findsOneWidget);
      expect(find.text('Status Pengajuan Saya'), findsOneWidget);
      expect(find.text('Review Pengajuan Khusus'), findsNothing);

      await tester.tap(find.text('Ajukan Izin / Sakit / Cuti'));
      await tester.pumpAndSettle();

      expect(find.text('Pengajuan Izin / Sakit / Cuti'), findsOneWidget);

      Navigator.of(
        tester.element(find.byType(SpecialAttendanceRequestScreen)),
      ).pop();
      await tester.pumpAndSettle();

      await tester.tap(find.text('Status Pengajuan Saya'));
      await tester.pumpAndSettle();

      expect(find.byType(SpecialAttendanceStatusScreen), findsOneWidget);

      Navigator.of(
        tester.element(find.byType(SpecialAttendanceStatusScreen)),
      ).pop();
      await tester.pumpAndSettle();

      await tester.tap(find.text('Absen Monitoring'));
      await tester.pumpAndSettle();

      expect(find.text('Fake Camera Page'), findsOneWidget);
    },
  );

  testWidgets(
    'admin dashboard hides user-scope menus and keeps admin review entry',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1200, 1600));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      final now = DateTime.now();
      SharedPreferences.setMockInitialValues({
        kPrefUsername: 'admin_user',
        kPrefUserRole: 'admin',
        kPrefAdminSessionToken: 'admin-session-token',
        kPrefProfileName: 'Admin User',
        kPrefProfileEmployeeType: 'ASN',
        kPrefProfileIdentityType: 'NIP/NIK',
        kPrefProfileIdentityNumber: '998877',
        kPrefProfileWorkLocation: 'Kantor Test',
        kPrefProfileSnvt: 'OPSDA Kalimantan V',
        kPrefLastMonitoringTime: now
            .subtract(const Duration(minutes: 5))
            .toIso8601String(),
        kPrefLastActionTime: now
            .subtract(const Duration(hours: 1))
            .toIso8601String(),
        kPrefLastActionType: 'masuk',
      });

      await tester.pumpWidget(
        MaterialApp(
          home: DashboardScreen(
            connectionStatusService: ConnectionStatusService(
              trustedNowLoader: () async => (time: now, ntpVerified: true),
            ),
            skipRealtimeNotifications: true,
            permissionRequester: grantedPermissions,
          ),
          onGenerateRoute: (settings) {
            if (settings.name == SpecialAttendanceContract.adminReviewRoute) {
              return MaterialPageRoute<void>(
                builder: (_) => const AdminSpecialAttendanceReviewScreen(),
              );
            }
            if (settings.name == SpecialAttendanceContract.userStatusRoute) {
              return MaterialPageRoute<void>(
                builder: (_) => const SpecialAttendanceStatusScreen(),
              );
            }
            if (settings.name == '/admin-users') {
              return MaterialPageRoute<void>(
                builder: (_) =>
                    const Scaffold(body: Text('Fake Admin User Page')),
              );
            }
            if (settings.name == '/profile-settings') {
              return MaterialPageRoute<void>(
                builder: (_) =>
                    const Scaffold(body: Text('Fake Profile Settings')),
              );
            }
            return null;
          },
        ),
      );

      await tester.pumpAndSettle();

      expect(find.text('Absen Masuk'), findsNothing);
      expect(find.text('Absen Pulang'), findsNothing);
      expect(find.text('Absen Monitoring'), findsNothing);
      expect(find.text('Ajukan Izin / Sakit / Cuti'), findsNothing);
      expect(find.text('Status Pengajuan Saya'), findsNothing);
      expect(find.text('Review Pengajuan Khusus'), findsOneWidget);

      await tester.tap(find.text('Review Pengajuan Khusus'));
      await tester.pumpAndSettle();

      expect(find.text('Admin Review Pengajuan'), findsOneWidget);
    },
  );

  testWidgets('monitoring remains accessible even within 2 hour interval', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1600));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final now = DateTime.now();
    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefUserRole: 'user',
      kPrefProfileName: 'Test User',
      kPrefProfileEmployeeType: 'ASN',
      kPrefProfileIdentityType: 'NIP/NIK',
      kPrefProfileIdentityNumber: '123456',
      kPrefProfileWorkLocation: 'Kantor Test',
      kPrefProfileSnvt: 'OPSDA Kalimantan V',
      kPrefLastMonitoringTime: now
          .subtract(const Duration(minutes: 5))
          .toIso8601String(),
      kPrefLastActionTime: now
          .subtract(const Duration(hours: 1))
          .toIso8601String(),
      kPrefLastActionType: 'masuk',
    });

    await tester.pumpWidget(
      MaterialApp(
          home: DashboardScreen(
            connectionStatusService: ConnectionStatusService(
              trustedNowLoader: () async => (time: now, ntpVerified: true),
            ),
            skipRealtimeNotifications: true,
            permissionRequester: grantedPermissions,
          ),
        onGenerateRoute: (settings) {
          if (settings.name == '/camera') {
            return MaterialPageRoute<void>(
              builder: (_) => const Scaffold(body: Text('Fake Camera Page')),
            );
          }
          if (settings.name == '/profile-settings') {
            return MaterialPageRoute<void>(
              builder: (_) =>
                  const Scaffold(body: Text('Fake Profile Settings')),
            );
          }
          return null;
        },
      ),
    );

    await tester.pumpAndSettle();

      await tester.scrollUntilVisible(find.text('Absen Monitoring'), 200);
      await tester.tap(find.text('Absen Monitoring'));
    await tester.pumpAndSettle();

    expect(find.text('Fake Camera Page'), findsOneWidget);
    expect(
      find.textContaining('Absen Monitoring berikutnya tersedia dalam'),
      findsNothing,
    );
  });

  testWidgets('greeting displays full_name, not username/NIK', (tester) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1600));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final now = DateTime.now();
    // Fixture: full_name="Budi Santoso", username="1987654321" (NIK)
    SharedPreferences.setMockInitialValues({
      kPrefUsername: '1987654321',
      kPrefUserRole: 'user',
      kPrefProfileName: 'Budi Santoso',
      kPrefProfileEmployeeType: 'ASN',
      kPrefProfileIdentityType: 'NIP/NIK',
      kPrefProfileIdentityNumber: '1987654321',
      kPrefProfileWorkLocation: 'Kantor Test',
      kPrefProfileSnvt: 'OPSDA Kalimantan V',
      kPrefLastMonitoringTime: now
          .subtract(const Duration(minutes: 5))
          .toIso8601String(),
      kPrefLastActionTime: now.subtract(const Duration(hours: 1)).toIso8601String(),
      kPrefLastActionType: 'masuk',
    });

    await tester.pumpWidget(
      MaterialApp(
        home: DashboardScreen(
          connectionStatusService: ConnectionStatusService(
            trustedNowLoader: () async => (time: now, ntpVerified: true),
          ),
          skipRealtimeNotifications: true,
        ),
        onGenerateRoute: (settings) => null,
      ),
    );

    await tester.pumpAndSettle();

    // Positive assertion: greeting contains full_name
      expect(find.text('Budi'), findsOneWidget);

    // Negative assertion: greeting does NOT contain username/NIK
    expect(find.textContaining('1987654321'), findsNothing);
  });

  testWidgets('pulang before separator asks for confirmation first', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1600));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final now = DateTime(2026, 4, 4, 9, 0);
    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefUserRole: 'user',
      kPrefProfileName: 'Test User',
      kPrefProfileEmployeeType: 'ASN',
      kPrefProfileIdentityType: 'NIP/NIK',
      kPrefProfileIdentityNumber: '123456',
      kPrefProfileWorkLocation: 'Kantor Test',
      kPrefProfileSnvt: 'OPSDA Kalimantan V',
      kPrefLastMonitoringTime: now
          .subtract(const Duration(minutes: 5))
          .toIso8601String(),
      kPrefLastActionTime: now
          .subtract(const Duration(hours: 1))
          .toIso8601String(),
      kPrefLastActionType: 'masuk',
    });

    await tester.pumpWidget(
      MaterialApp(
          home: DashboardScreen(
            connectionStatusService: ConnectionStatusService(
              trustedNowLoader: () async => (time: now, ntpVerified: true),
            ),
          skipRealtimeNotifications: true,
          nowProvider: () => now,
          permissionRequester: grantedPermissions,
        ),
        onGenerateRoute: (settings) {
          if (settings.name == '/camera') {
            return MaterialPageRoute<void>(
              builder: (_) => const Scaffold(body: Text('Fake Camera Page')),
            );
          }
          if (settings.name == '/profile-settings') {
            return MaterialPageRoute<void>(
              builder: (_) =>
                  const Scaffold(body: Text('Fake Profile Settings')),
            );
          }
          return null;
        },
      ),
    );

    await tester.pumpAndSettle();

    await tester.tap(find.text('Absen Pulang'));
    await tester.pumpAndSettle();

    expect(find.text('Konfirmasi Absen Pulang Lebih Awal'), findsOneWidget);
    expect(find.textContaining('yang Anda maksud adalah Absen Monitoring'), findsOneWidget);
    expect(find.text('Fake Camera Page'), findsNothing);

    await tester.tap(find.text('Batal'));
    await tester.pumpAndSettle();

    expect(find.text('Konfirmasi Absen Pulang Lebih Awal'), findsNothing);
    expect(find.text('Fake Camera Page'), findsNothing);
  });

  testWidgets('confirmed early pulang continues to camera flow', (tester) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1600));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final now = DateTime(2026, 4, 4, 9, 0);
    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefUserRole: 'user',
      kPrefProfileName: 'Test User',
      kPrefProfileEmployeeType: 'ASN',
      kPrefProfileIdentityType: 'NIP/NIK',
      kPrefProfileIdentityNumber: '123456',
      kPrefProfileWorkLocation: 'Kantor Test',
      kPrefProfileSnvt: 'OPSDA Kalimantan V',
      kPrefLastMonitoringTime: now
          .subtract(const Duration(minutes: 5))
          .toIso8601String(),
      kPrefLastActionTime: now
          .subtract(const Duration(hours: 1))
          .toIso8601String(),
      kPrefLastActionType: 'masuk',
    });

    await tester.pumpWidget(
      MaterialApp(
          home: DashboardScreen(
            connectionStatusService: ConnectionStatusService(
              trustedNowLoader: () async => (time: now, ntpVerified: true),
            ),
          skipRealtimeNotifications: true,
          nowProvider: () => now,
          permissionRequester: grantedPermissions,
        ),
        onGenerateRoute: (settings) {
          if (settings.name == '/camera') {
            return MaterialPageRoute<void>(
              builder: (_) => const Scaffold(body: Text('Fake Camera Page')),
            );
          }
          if (settings.name == '/profile-settings') {
            return MaterialPageRoute<void>(
              builder: (_) =>
                  const Scaffold(body: Text('Fake Profile Settings')),
            );
          }
          return null;
        },
      ),
    );

    await tester.pumpAndSettle();

    await tester.tap(find.text('Absen Pulang'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ya, Lanjutkan'));
    await tester.pumpAndSettle();

    expect(find.text('Fake Camera Page'), findsOneWidget);
  });
}
