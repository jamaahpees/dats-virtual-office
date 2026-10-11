
import 'package:aplikasiabsensi/models/user_profile.dart';
import 'package:aplikasiabsensi/services/auth_service.dart';
import 'package:aplikasiabsensi/services/profile_service.dart';
import 'package:aplikasiabsensi/services/security_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  group('AuthService.login', () {
    test(
      'returns AppUser and persists session only after trusted-time gate passes',
      () async {
        final client = _FakeSupabaseClient(
          loginResponse: _successfulUserData(),
        );

        final profileService = _FakeProfileService(
          profileToReturn: const UserProfile(
            name: 'Dummy User 01',
            employeeType: 'ASN',
            identityType: 'NIP/NIK',
            identityNumber: '10001',
            workLocation: 'Kantor Test',
            snvt: 'OPSDA Kalimantan V',
            jabatan: 'Operator',
            statusPegawai: 'AKTIF',
          ),
        );
        var timeGateCalled = false;

        final service = AuthService(
          client: client,
          profileService: profileService,
          trustedNowLoader: () async =>
              (time: DateTime.utc(2026, 4, 7, 8), ntpVerified: true),
          timeIntegrityEvaluator:
              ({
                required bool ntpVerified,
                DateTime? trustedTime,
                DateTime? deviceNow,
              }) async {
                timeGateCalled = true;
                expect(ntpVerified, isTrue);
                expect(trustedTime, DateTime.utc(2026, 4, 7, 8));

                final prefs = await SharedPreferences.getInstance();
                expect(prefs.getString(kPrefUsername), isNull);
                expect(prefs.getString(kPrefProfileName), isNull);

                return const TimeIntegrityStatus(hasAnomaly: false);
              },
        );

        final user = await service.login(' dummy_user_01 ', ' 1234 ');

        expect(timeGateCalled, isTrue);
        expect(user, isNotNull);
        expect(user!.username, 'dummy_user_01');
        expect(user.fullName, 'Dummy User 01');
        expect(user.role, 'user');
        expect(user.nikNip, '10001');
        expect(user.workRadiusMeters, 250);

        final prefs = await SharedPreferences.getInstance();
        expect(prefs.getString(kPrefUsername), 'dummy_user_01');
        expect(prefs.getString(kPrefUserRole), 'user');
        expect(prefs.getString(kPrefUserFullName), 'Dummy User 01');
        expect(prefs.getString(kPrefUserNikNip), '10001');
        expect(prefs.getString(kPrefUserPassword), '1234');
        expect(prefs.getDouble(kPrefUserWorkLat), 3.325474);
        expect(prefs.getDouble(kPrefUserWorkLng), 117.581979);
        expect(prefs.getInt(kPrefUserWorkRadiusMeters), 250);
        expect(prefs.getBool(kPrefIsTester), isFalse);
        expect(prefs.getString(kPrefProfileWorkLocation), 'Kantor Test');
        expect(prefs.getString(kPrefProfileSnvt), 'OPSDA Kalimantan V');
        expect(profileService.refreshCallCount, 1);
      },
    );

    test(
      'rejects login when NTP verification fails and leaves no session prefs',
      () async {
        final profileService = _FakeProfileService();
        final service = AuthService(
          client: _successfulLoginClient(),
          profileService: profileService,
          trustedNowLoader: () async =>
              (time: DateTime.utc(2026, 4, 7, 8), ntpVerified: false),
          timeIntegrityEvaluator:
              ({
                required bool ntpVerified,
                DateTime? trustedTime,
                DateTime? deviceNow,
              }) async {
                expect(ntpVerified, isFalse);
                return const TimeIntegrityStatus(hasAnomaly: false);
              },
        );

        await expectLater(
          () => service.login('dummy_user_01', '1234'),
          throwsA(
            isA<AuthServiceException>().having(
              (error) => error.message,
              'message',
              'Verifikasi waktu server wajib berhasil sebelum login. Pastikan jaringan/data aktif lalu coba lagi.',
            ),
          ),
        );

        expect(profileService.refreshCallCount, 0);
        await _expectNoSessionOrProfilePrefs();
      },
    );

    test(
      'rejects login when Auto Date & Time is disabled and leaves no session prefs',
      () async {
        final profileService = _FakeProfileService();
        final service = AuthService(
          client: _successfulLoginClient(),
          profileService: profileService,
          trustedNowLoader: () async =>
              (time: DateTime.utc(2026, 4, 7, 8), ntpVerified: true),
          timeIntegrityEvaluator:
              ({
                required bool ntpVerified,
                DateTime? trustedTime,
                DateTime? deviceNow,
              }) async => const TimeIntegrityStatus(
                hasAnomaly: true,
                failureType: TimeIntegrityFailureType.autoTimeDisabled,
                failureReason:
                    'Pengaturan tanggal & waktu otomatis wajib aktif sebelum melanjutkan.',
              ),
        );

        await expectLater(
          () => service.login('dummy_user_01', '1234'),
          throwsA(
            isA<AuthServiceException>().having(
              (error) => error.message,
              'message',
              'Pengaturan tanggal & waktu otomatis wajib aktif sebelum melanjutkan.',
            ),
          ),
        );

        expect(profileService.refreshCallCount, 0);
        await _expectNoSessionOrProfilePrefs();
      },
    );

    test(
      'rejects login on rollback anomaly and leaves no session prefs',
      () async {
        final profileService = _FakeProfileService();
        final service = AuthService(
          client: _successfulLoginClient(),
          profileService: profileService,
          trustedNowLoader: () async =>
              (time: DateTime.utc(2026, 4, 7, 8), ntpVerified: true),
          timeIntegrityEvaluator:
              ({
                required bool ntpVerified,
                DateTime? trustedTime,
                DateTime? deviceNow,
              }) async => const TimeIntegrityStatus(
                hasAnomaly: true,
                failureType: TimeIntegrityFailureType.rollbackDetected,
                failureReason: kTimeAnomalyMessage,
              ),
        );

        await expectLater(
          () => service.login('dummy_user_01', '1234'),
          throwsA(
            isA<AuthServiceException>().having(
              (error) => error.message,
              'message',
              kTimeAnomalyMessage,
            ),
          ),
        );

        expect(profileService.refreshCallCount, 0);
        await _expectNoSessionOrProfilePrefs();
      },
    );

    test('returns null for invalid credentials', () async {
      final client = _FakeSupabaseClient(
        loginResponse: null, // Invalid credentials return null
      );

      final service = AuthService(
        client: client,
        profileService: _FakeProfileService(),
      );
      final user = await service.login('dummy_user_01', 'wrong-password');

      expect(user, isNull);

      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getString(kPrefUsername), isNull);
    });

    test('throws AuthServiceException for service errors', () async {
      final client = _FakeSupabaseClient(
        shouldThrowOnLogin: true,
      );

      final service = AuthService(
        client: client,
        profileService: _FakeProfileService(),
      );

      await expectLater(
        () => service.login('dummy_user_01', '1234'),
        throwsA(
          isA<AuthServiceException>().having(
            (error) => error.message,
            'message',
            'Layanan login sedang bermasalah. Periksa koneksi lalu coba lagi.',
          ),
        ),
      );
    });

    test('stores admin session token without persisting raw password', () async {
      final client = _FakeSupabaseClient(
        loginResponse: _successfulAdminData(),
      );

      final profileService = _FakeProfileService();
      final service = AuthService(
        client: client,
        profileService: profileService,
        adminSessionTokenCreator:
            ({required username, required password}) async {
              expect(username, 'admin_user_01');
              expect(password, 'admin-secret');
              return 'admin-session-token';
            },
        trustedNowLoader: () async =>
            (time: DateTime.utc(2026, 4, 7, 8), ntpVerified: true),
        timeIntegrityEvaluator:
            ({
              required bool ntpVerified,
              DateTime? trustedTime,
              DateTime? deviceNow,
            }) async => const TimeIntegrityStatus(hasAnomaly: false),
      );

      final user = await service.login('admin_user_01', 'admin-secret');

      expect(user, isNotNull);
      expect(user!.role, 'admin');

      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getString(kPrefUserRole), 'admin');
      expect(prefs.getString(kPrefUserPassword), isNull);
      expect(prefs.getString(kPrefAdminSessionToken), 'admin-session-token');
      expect(profileService.refreshCallCount, 1);
      expect(profileService.lastAdminSessionToken, 'admin-session-token');
      expect(profileService.lastPassword, isNull);
    });
  });

  group('AuthService.loginTesterBypass', () {
    test(
      'uses the same trusted-time gate before persisting tester session',
      () async {
        var timeGateCalled = false;
        final service = AuthService(
          trustedNowLoader: () async =>
              (time: DateTime.utc(2026, 4, 7, 8), ntpVerified: false),
          timeIntegrityEvaluator:
              ({
                required bool ntpVerified,
                DateTime? trustedTime,
                DateTime? deviceNow,
              }) async {
                timeGateCalled = true;
                final prefs = await SharedPreferences.getInstance();
                expect(prefs.getString(kPrefUsername), isNull);
                return const TimeIntegrityStatus(hasAnomaly: false);
              },
        );

        await expectLater(
          () => service.loginTesterBypass(
            username: kTesterUsername,
            password: kTesterPassword,
          ),
          throwsA(
            isA<AuthServiceException>().having(
              (error) => error.message,
              'message',
              'Verifikasi waktu server wajib berhasil sebelum login. Pastikan jaringan/data aktif lalu coba lagi.',
            ),
          ),
        );

        expect(timeGateCalled, isTrue);
        await _expectNoSessionOrProfilePrefs();
      },
    );
  });
}

_FakeSupabaseClient _successfulLoginClient() {
  return _FakeSupabaseClient(
    loginResponse: _successfulUserData(),
  );
}

Map<String, dynamic> _successfulUserData() {
  return {
    'id': 'user-1',
    'username': 'dummy_user_01',
    'full_name': 'Dummy User 01',
    'role': 'pegawai',
    'nik_nip': '10001',
    'is_active': true,
    'work_lat': 3.325474,
    'work_lng': 117.581979,
    'work_radius_meters': 250,
    'work_location': 'Kantor Test',
    'jabatan': 'Operator',
    'status_pegawai': 'AKTIF',
  };
}

Map<String, dynamic> _successfulAdminData() {
  return {
    'id': 'admin-1',
    'username': 'admin_user_01',
    'full_name': 'Admin User 01',
    'role': 'admin',
    'nik_nip': '90001',
    'is_active': true,
    'work_lat': 3.325474,
    'work_lng': 117.581979,
    'work_radius_meters': 250,
    'work_location': 'Kantor Test',
    'jabatan': 'Administrator',
    'status_pegawai': 'AKTIF',
  };
}

Future<void> _expectNoSessionOrProfilePrefs() async {
  final prefs = await SharedPreferences.getInstance();

  expect(prefs.getString(kPrefUsername), isNull);
  expect(prefs.getBool(kPrefIsTester), isNull);
  expect(prefs.getString(kPrefUserRole), isNull);
  expect(prefs.getString(kPrefUserPassword), isNull);
  expect(prefs.getString(kPrefAdminSessionToken), isNull);
  expect(prefs.getString(kPrefUserFullName), isNull);
  expect(prefs.getString(kPrefUserNikNip), isNull);
  expect(prefs.getDouble(kPrefUserWorkLat), isNull);
  expect(prefs.getDouble(kPrefUserWorkLng), isNull);
  expect(prefs.getInt(kPrefUserWorkRadiusMeters), isNull);
  expect(prefs.getString(kPrefProfileName), isNull);
  expect(prefs.getString(kPrefProfileEmployeeType), isNull);
  expect(prefs.getString(kPrefProfileIdentityType), isNull);
  expect(prefs.getString(kPrefProfileIdentityNumber), isNull);
  expect(prefs.getString(kPrefProfileWorkLocation), isNull);
  expect(prefs.getString(kPrefProfileSnvt), isNull);
  expect(prefs.getString(kPrefProfileJabatan), isNull);
  expect(prefs.getString(kPrefProfileStatusPegawai), isNull);
}

class _FakeSupabaseClient {
  _FakeSupabaseClient({
    this.loginResponse,
    this.shouldThrowOnLogin = false,
  }) : adminSessionToken = null;

  final dynamic loginResponse;
  final String? adminSessionToken;
  final bool shouldThrowOnLogin;

  Future<dynamic> rpc(String functionName, {Map<String, dynamic>? params}) async {
    // Handle pn_login
    if (functionName == 'pn_login') {
      if (shouldThrowOnLogin) {
        throw Exception('Database connection failed');
      }
      return loginResponse == null ? null : [loginResponse];
    }
    
    // Handle pn_admin_create_session
    if (functionName == 'pn_admin_create_session') {
      if (adminSessionToken != null) {
        return {'admin_session_token': adminSessionToken};
      }
      throw Exception('Admin session creation failed');
    }
    
    // Handle common RPCs that are called after login with safe defaults
    if (functionName == 'pn_get_own_attendance_status') {
      return {'has_attendance': false};
    }
    if (functionName == 'pn_get_own_attendance_history') {
      return <dynamic>[];
    }
    if (functionName == 'pn_get_special_attendance_permissions') {
      return {'izin': true, 'sakit': true, 'cuti': true};
    }
    if (functionName == 'pn_get_own_profile') {
      return <dynamic>[];
    }
    
    // Return null for any other RPC (safe default)
    return null;
  }
}

class _FakeProfileService extends ProfileService {
  _FakeProfileService({this.profileToReturn});

  final UserProfile? profileToReturn;
  int refreshCallCount = 0;
  String? lastUsername;
  String? lastPassword;
  String? lastAdminSessionToken;

  @override
  Future<UserProfile?> refreshProfileFromServer({
    String? username,
    String? password,
    String? adminSessionToken,
  }) async {
    refreshCallCount += 1;
    lastUsername = username;
    lastPassword = password;
    lastAdminSessionToken = adminSessionToken;
    final profile = profileToReturn;
    if (profile != null) {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(kPrefProfileName, profile.name);
      await prefs.setString(kPrefProfileEmployeeType, profile.employeeType);
      await prefs.setString(kPrefProfileIdentityType, profile.identityType);
      await prefs.setString(kPrefProfileIdentityNumber, profile.identityNumber);
      await prefs.setString(kPrefProfileWorkLocation, profile.workLocation);
      await prefs.setString(kPrefProfileSnvt, profile.snvt);
      await prefs.setString(kPrefProfileJabatan, profile.jabatan);
      await prefs.setString(kPrefProfileStatusPegawai, profile.statusPegawai);
    }
    return profileToReturn;
  }

  @override
  Future<void> clearLocalProfile() async {}
}
