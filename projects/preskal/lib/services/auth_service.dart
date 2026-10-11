import 'dart:async';
import 'dart:convert';

import 'package:aplikasiabsensi/models/app_user.dart';
import 'package:aplikasiabsensi/services/face_validation_settings_service.dart';
import 'package:aplikasiabsensi/services/profile_service.dart';
import 'package:aplikasiabsensi/services/security_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

typedef TrustedNowLoader =
    Future<({DateTime time, bool ntpVerified})> Function();
typedef TimeIntegrityEvaluator =
    Future<TimeIntegrityStatus> Function({
      required bool ntpVerified,
      DateTime? trustedTime,
      DateTime? deviceNow,
    });
typedef AdminSessionTokenCreator =
    Future<String> Function({required String username, required String password});

class AuthServiceException implements Exception {
  AuthServiceException(this.message);

  final String message;

  @override
  String toString() => message;
}

class AuthService {
  AuthService({
    dynamic client,
    http.Client? httpClient,
    ProfileService? profileService,
    TrustedNowLoader? trustedNowLoader,
    TimeIntegrityEvaluator? timeIntegrityEvaluator,
    AdminSessionTokenCreator? adminSessionTokenCreator,
  }) : _client = client,
       _httpClient = httpClient,
       _profileService = profileService,
       _trustedNowLoader = trustedNowLoader,
       _timeIntegrityEvaluator = timeIntegrityEvaluator,
       _adminSessionTokenCreator = adminSessionTokenCreator;

  final dynamic _client;
  final http.Client? _httpClient;
  final ProfileService? _profileService;
  final TrustedNowLoader? _trustedNowLoader;
  final TimeIntegrityEvaluator? _timeIntegrityEvaluator;
  final AdminSessionTokenCreator? _adminSessionTokenCreator;

  dynamic get _supabaseClient => _client ?? Supabase.instance.client;

  Future<AppUser?> login(String username, String password) async {
    final cleanedUsername = username.trim();
    final cleanedPassword = password.trim();
    if (cleanedUsername.isEmpty || cleanedPassword.isEmpty) {
      return null;
    }

    dynamic userResponse;
    try {
      userResponse = await _supabaseClient
          .rpc(
            'pn_login',
            params: {
              'p_username': cleanedUsername,
              'p_password': cleanedPassword,
            },
          )
          .timeout(const Duration(seconds: kNetworkTimeoutSeconds));
    } on TimeoutException {
      throw AuthServiceException(
        'Layanan login timeout. Coba lagi beberapa saat.',
      );
    } catch (e) {
      // PostgrestException or network error - treat as invalid credentials
      if (e.toString().contains('Invalid credentials') ||
          e.toString().contains('invalid password') ||
          e.toString().contains('user not found')) {
        return null;
      }
      throw AuthServiceException(
        'Layanan login sedang bermasalah. Periksa koneksi lalu coba lagi.',
      );
    }

    if (userResponse == null) {
      return null;
    }

    Map<String, dynamic> userJson;
    try {
      if (userResponse is List) {
        if (userResponse.isEmpty) {
          return null;
        }
        final first = userResponse.first;
        userJson = (first as Map).cast<String, dynamic>();
      } else if (userResponse is Map) {
        userJson = (userResponse).cast<String, dynamic>();
      } else {
        throw const FormatException('unexpected type');
      }
    } catch (_) {
      throw AuthServiceException('Respons login tidak valid dari server.');
    }

    final user = AppUser.fromJson(userJson);

    if (user.username.isEmpty) {
      throw AuthServiceException('Data login user tidak valid.');
    }

    await _enforceTrustedTimeGate();

    String? adminSessionToken;
    if (user.role == 'admin') {
      adminSessionToken = await _createAdminSessionToken(
        username: cleanedUsername,
        password: cleanedPassword,
      );
    }

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(kPrefUsername, user.username);
    await prefs.setBool(kPrefIsTester, false);
    await prefs.setString(kPrefUserRole, user.role);
    if (adminSessionToken != null) {
      await prefs.remove(kPrefUserPassword);
      await prefs.setString(kPrefAdminSessionToken, adminSessionToken);
    } else {
      await prefs.remove(kPrefAdminSessionToken);
      await prefs.setString(kPrefUserPassword, cleanedPassword);
    }
    await prefs.setString(kPrefUserFullName, user.fullName);
    await prefs.setString(kPrefUserNikNip, user.nikNip);
    await prefs.setString(kPrefProfileName, user.fullName);
    await prefs.setString(kPrefProfileEmployeeType, 'ASN');
    await prefs.setString(
      kPrefProfileIdentityType,
      ProfileService.combinedIdentityType,
    );
    await prefs.setString(kPrefProfileIdentityNumber, user.nikNip);
    await prefs.setString(kPrefProfileWorkLocation, user.workLocation);
    await prefs.setString(kPrefProfileSnvt, '');
    await prefs.setString(kPrefProfileJabatan, user.jabatan);
    await prefs.setString(kPrefProfileStatusPegawai, user.statusPegawai);

    if (user.workLat != null) {
      await prefs.setDouble(kPrefUserWorkLat, user.workLat!);
    } else {
      await prefs.remove(kPrefUserWorkLat);
    }

    if (user.workLng != null) {
      await prefs.setDouble(kPrefUserWorkLng, user.workLng!);
    } else {
      await prefs.remove(kPrefUserWorkLng);
    }

    await prefs.setInt(kPrefUserWorkRadiusMeters, user.workRadiusMeters);

    await (_profileService ?? ProfileService(client: _supabaseClient))
        .refreshProfileFromServer(
          username: cleanedUsername,
          password: adminSessionToken == null ? cleanedPassword : null,
          adminSessionToken: adminSessionToken,
        );

    if (user.role != 'admin') {
      try {
        final statusResp = await _supabaseClient.rpc(
          'pn_get_own_attendance_status',
          params: {
            'p_username': cleanedUsername,
            'p_password': cleanedPassword,
          },
        );

        if (statusResp != null && statusResp['has_attendance'] == true) {
          final typeTerakhir = statusResp['type_terakhir']?.toString();
          final tanggalRaw = statusResp['tanggal']?.toString();

          String? jam;
          if (typeTerakhir == 'masuk') {
            jam = statusResp['jam_masuk']?.toString();
          } else if (typeTerakhir == 'pulang') {
            jam = statusResp['jam_pulang']?.toString();
          }

          if (typeTerakhir != null && tanggalRaw != null && jam != null) {
            final dtStr = '${tanggalRaw}T$jam';
            await prefs.setString(kPrefLastActionTime, dtStr);
            await prefs.setString(kPrefLastActionType, typeTerakhir);
          }
        }
      } catch (_) {
        // Abaikan jika gagal (kembali ke default: Belum Absen)
      }
    }

    // Sinkronisasi riwayat absensi dari server (30 hari terakhir)
    if (user.role != 'admin') {
      try {
        final historyResp = await _supabaseClient.rpc(
          'pn_get_own_attendance_history',
          params: {
            'p_username': cleanedUsername,
            'p_password': cleanedPassword,
          },
        );

        if (historyResp is List) {
          await prefs.setString(
            kPrefAttendanceHistory,
            jsonEncode(historyResp),
          );
        }
      } catch (_) {
        // Abaikan jika gagal — riwayat tetap dari lokal (jika ada)
      }
    }

    // Sinkronisasi pengaturan izin pengajuan khusus (global)
    try {
      final permResp = await _supabaseClient.rpc(
        'pn_get_special_attendance_permissions',
      );
      if (permResp != null) {
        await prefs.setBool(
          kPrefSpecialPermIzin,
          permResp['izin'] == true,
        );
        await prefs.setBool(
          kPrefSpecialPermSakit,
          permResp['sakit'] == true,
        );
        await prefs.setBool(
          kPrefSpecialPermCuti,
          permResp['cuti'] == true,
        );
      }
    } catch (_) {
      // Default: semua diizinkan jika gagal fetch
      await prefs.setBool(kPrefSpecialPermIzin, true);
      await prefs.setBool(kPrefSpecialPermSakit, true);
      await prefs.setBool(kPrefSpecialPermCuti, true);
    }

    try {
      await FaceValidationSettingsService(
        client: _supabaseClient,
      ).refreshCachedMinimumQualityScore();
    } catch (_) {
      await prefs.setInt(
        kPrefFaceMinimumQualityScore,
        normalizeFaceMinimumQualityScore(
          prefs.getInt(kPrefFaceMinimumQualityScore),
        ),
      );
    }

    return user;
  }

  Future<void> loginTesterBypass({
    required String username,
    required String password,
  }) async {
    await _enforceTrustedTimeGate();

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(kPrefUsername, username.trim());
    await prefs.setBool(kPrefIsTester, true);
    await prefs.setString(kPrefUserRole, 'admin');
    await prefs.remove(kPrefUserPassword);
    await prefs.setString(kPrefAdminSessionToken, kTesterAdminSessionToken);
    await prefs.remove(kPrefUserFullName);
    await prefs.remove(kPrefUserNikNip);
    await prefs.remove(kPrefUserWorkLat);
    await prefs.remove(kPrefUserWorkLng);
    await prefs.setInt(kPrefUserWorkRadiusMeters, 5000);
  }

  http.Client get _loginHttpClient => _httpClient ?? http.Client();

  Future<void> _enforceTrustedTimeGate() async {
    final trustedTime =
        await (_trustedNowLoader?.call() ?? SecurityService().getTrustedNow());
    final integrityStatus =
        await (_timeIntegrityEvaluator?.call(
              ntpVerified: trustedTime.ntpVerified,
              trustedTime: trustedTime.time,
            ) ??
            SecurityService().evaluateTimeIntegrity(
              ntpVerified: trustedTime.ntpVerified,
              trustedTime: trustedTime.time,
            ));

    if (integrityStatus.failureType ==
        TimeIntegrityFailureType.autoTimeDisabled) {
      throw AuthServiceException(
        integrityStatus.failureReason ??
            'Pengaturan tanggal & waktu otomatis wajib aktif sebelum login.',
      );
    }

    if (integrityStatus.failureType ==
            TimeIntegrityFailureType.rollbackDetected ||
        integrityStatus.hasAnomaly) {
      throw AuthServiceException(
        integrityStatus.failureReason ?? kTimeAnomalyMessage,
      );
    }

    if (!trustedTime.ntpVerified) {
      throw AuthServiceException(
        'Verifikasi waktu server wajib berhasil sebelum login. Pastikan jaringan/data aktif lalu coba lagi.',
      );
    }
  }

  Future<void> logout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(kPrefUsername);
    await prefs.remove(kPrefIsTester);
    await prefs.remove(kPrefUserRole);
    await prefs.remove(kPrefUserPassword);
    await prefs.remove(kPrefAdminSessionToken);
    await prefs.remove(kPrefUserFullName);
    await prefs.remove(kPrefUserNikNip);
    await prefs.remove(kPrefUserWorkLat);
    await prefs.remove(kPrefUserWorkLng);
    await prefs.remove(kPrefUserWorkRadiusMeters);
    await prefs.remove(kPrefLastActionTime);
    await prefs.remove(kPrefLastActionType);
    await prefs.remove(kPrefLastMonitoringTime);
    await prefs.remove(kPrefLastMonitoringReminderTime);
    await (_profileService ?? ProfileService(client: _supabaseClient))
        .clearLocalProfile();
    await SecurityService().clearTrustedTimeCheckpoint();
  }

  Future<void> clearOwnLocalHistory() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(kPrefAttendanceHistory);
    await prefs.remove(kPrefPendingAttendanceQueue);
    await prefs.remove(kPrefLastMonitoringTime);
    await prefs.remove(kPrefLastMonitoringReminderTime);
    await prefs.remove(kPrefLastActionTime);
    await prefs.remove(kPrefLastActionType);
  }

  Future<AppUser> changeOwnPassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    final username = prefs.getString(kPrefUsername)?.trim() ?? '';
    final role = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();

    if (username.isEmpty || (role != 'admin' && role != 'user')) {
      throw Exception('Sesi user tidak valid. Silakan login ulang.');
    }

    final response = await _supabaseClient.rpc(
      'pn_change_own_password',
      params: {
        'p_username': username,
        'p_current_password': currentPassword.trim(),
        'p_new_password': newPassword.trim(),
      },
    );

    if (role == 'admin') {
      final adminSessionToken = await _createAdminSessionToken(
        username: username,
        password: newPassword.trim(),
      );
      await prefs.remove(kPrefUserPassword);
      await prefs.setString(kPrefAdminSessionToken, adminSessionToken);
    } else {
      await prefs.remove(kPrefAdminSessionToken);
      await prefs.setString(kPrefUserPassword, newPassword.trim());
    }

    return AppUser.fromJson((response as Map).cast<String, dynamic>());
  }

  Future<String> getCurrentRole() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(kPrefUserRole) ?? 'user';
  }

  Future<String> _createAdminSessionToken({
    required String username,
    required String password,
  }) async {
    final sessionTokenCreator = _adminSessionTokenCreator;
    if (sessionTokenCreator != null) {
      return sessionTokenCreator(
        username: username.trim(),
        password: password.trim(),
      );
    }

    final response = await _supabaseClient.rpc(
      'pn_admin_create_session',
      params: {
        'p_username': username.trim(),
        'p_password': password.trim(),
      },
    );

    final data = response as Map<String, dynamic>? ?? <String, dynamic>{};
    final token = (data['admin_session_token'] ?? '').toString().trim();
    if (token.isEmpty) {
      throw AuthServiceException(
        'Sesi admin tidak dapat dibuat. Silakan coba login lagi.',
      );
    }

    return token;
  }
}
