import 'package:aplikasiabsensi/models/app_user.dart';
import 'package:aplikasiabsensi/models/user_work_location.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../utils/constants.dart';

class AdminUserService {
  AdminUserService({SupabaseClient? client}) : _client = client;

  final SupabaseClient? _client;

  SupabaseClient get _supabaseClient => _client ?? Supabase.instance.client;

  Future<List<UserWorkLocation>> listUserWorkLocations({
    required String targetUsername,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_list_user_work_locations',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_username': targetUsername.trim(),
      },
    );

    final rows = (response as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map>()
        .map((item) => UserWorkLocation.fromJson(item.cast<String, dynamic>()))
        .toList(growable: false);
  }

  Future<List<UserWorkLocation>> upsertUserWorkLocation({
    required String targetUsername,
    required String locationName,
    required double workLat,
    required double workLng,
    required int workRadiusMeters,
    bool isActive = true,
    bool setAsPrimary = false,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_upsert_user_work_location',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_username': targetUsername.trim(),
        'p_location_name': locationName.trim(),
        'p_work_lat': workLat,
        'p_work_lng': workLng,
        'p_work_radius_meters': workRadiusMeters,
        'p_is_active': isActive,
        'p_set_as_primary': setAsPrimary,
      },
    );

    final rows = (response as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map>()
        .map((item) => UserWorkLocation.fromJson(item.cast<String, dynamic>()))
        .toList(growable: false);
  }

  Future<List<UserWorkLocation>> deleteUserWorkLocation({
    required String targetUsername,
    required String locationName,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_delete_user_work_location',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_username': targetUsername.trim(),
        'p_location_name': locationName.trim(),
      },
    );

    final rows = (response as List<dynamic>?) ?? const <dynamic>[];
    return rows
        .whereType<Map>()
        .map((item) => UserWorkLocation.fromJson(item.cast<String, dynamic>()))
        .toList(growable: false);
  }

  Future<List<Map<String, dynamic>>> assignUserWorkLocationBatch({
    required List<String> targetUsernames,
    required String locationName,
    required double workLat,
    required double workLng,
    required int workRadiusMeters,
    bool isActive = true,
    bool setAsPrimary = false,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_assign_user_work_location_batch',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_usernames': targetUsernames,
        'p_location_name': locationName.trim(),
        'p_work_lat': workLat,
        'p_work_lng': workLng,
        'p_work_radius_meters': workRadiusMeters,
        'p_is_active': isActive,
        'p_set_as_primary': setAsPrimary,
      },
    );

    final rows = (response as List<dynamic>?) ?? const <dynamic>[];
    return rows.whereType<Map>().map((item) => item.cast<String, dynamic>()).toList(growable: false);
  }

  Future<List<AppUser>> fetchUsers() async {
    final adminSessionToken = await _getAdminSessionToken();

    final response = await _supabaseClient.rpc(
      'pn_admin_list_users',
      params: {
        'p_admin_session_token': adminSessionToken,
      },
    );

    final rows = (response as List<dynamic>?) ?? <dynamic>[];
    return rows
        .map((item) => AppUser.fromJson((item as Map).cast<String, dynamic>()))
        .toList();
  }

  Future<AppUser> createUser({
    required String username,
    required String password,
    required String fullName,
    required String nikNip,
    required String role,
    double? workLat,
    double? workLng,
    required int workRadiusMeters,
    String jabatan = '',
    String workLocation = '',
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_create_user',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_username': username.trim(),
        'p_password': password.trim(),
        'p_full_name': fullName.trim(),
        'p_nik_nip': nikNip.trim(),
        'p_role': role.trim().toLowerCase(),
        'p_work_lat': workLat,
        'p_work_lng': workLng,
        'p_work_radius_meters': workRadiusMeters,
        'p_employee_type': jabatan.trim(),
        'p_work_location': workLocation.trim(),
      },
    );

    final data = response is List ? response.first as Map : response as Map;
    return AppUser.fromJson(data.cast<String, dynamic>());
  }

  Future<AppUser> updateUserRadius({
    required String targetUsername,
    required double workLat,
    required double workLng,
    required int workRadiusMeters,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_update_user_radius',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_username': targetUsername.trim(),
        'p_work_lat': workLat,
        'p_work_lng': workLng,
        'p_work_radius_meters': workRadiusMeters,
      },
    );

    return AppUser.fromJson((response as Map).cast<String, dynamic>());
  }

  Future<void> deleteUser({required String targetUsername}) async {
    final adminSessionToken = await _getAdminSessionToken();
    await _supabaseClient.rpc(
      'pn_admin_delete_user',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_username': targetUsername.trim(),
      },
    );
  }

  Future<AppUser> resetUserPassword({
    required String targetUsername,
    required String newPassword,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_reset_user_password',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_username': targetUsername.trim(),
        'p_new_password': newPassword.trim(),
      },
    );

    return AppUser.fromJson((response as Map).cast<String, dynamic>());
  }

  Future<AppUser> editUserData({
    required String targetUsername,
    required String newNikNip,
    required String newJabatan,
    required String newWorkLocation,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_edit_user_data',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_target_username': targetUsername.trim(),
        'p_new_nik_nip': newNikNip.trim(),
        'p_new_jabatan': newJabatan.trim(),
        'p_new_work_location': newWorkLocation.trim(),
      },
    );

    final data = response is List ? response.first as Map : response as Map;
    return AppUser.fromJson(data.cast<String, dynamic>());
  }

  Future<Map<String, bool>> fetchSpecialAttendancePermissions() async {
    final response = await _supabaseClient.rpc(
      'pn_get_special_attendance_permissions',
    );

    final data = response as Map<String, dynamic>? ?? {};
    return {
      'izin': data['izin'] == true,
      'sakit': data['sakit'] == true,
      'cuti': data['cuti'] == true,
    };
  }

  Future<Map<String, bool>> updateSpecialAttendancePermissions({
    required bool izin,
    required bool sakit,
    required bool cuti,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_update_special_attendance_permissions',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_izin': izin,
        'p_sakit': sakit,
        'p_cuti': cuti,
      },
    );

    final data = response as Map<String, dynamic>? ?? {};
    return {
      'izin': data['izin'] == true,
      'sakit': data['sakit'] == true,
      'cuti': data['cuti'] == true,
    };
  }

  Future<int> updateFaceMinimumQualityScore({
    required int minimumQualityScore,
  }) async {
    final adminSessionToken = await _getAdminSessionToken();
    final response = await _supabaseClient.rpc(
      'pn_admin_update_face_validation_settings',
      params: {
        'p_admin_session_token': adminSessionToken,
        'p_minimum_quality_score_percent':
            normalizeFaceMinimumQualityScore(minimumQualityScore),
      },
    );

    final data = response as Map<String, dynamic>? ?? {};
    final rawValue = data['minimum_quality_score_percent'];

    return normalizeFaceMinimumQualityScore(
      rawValue is num ? rawValue.round() : null,
    );
  }

  Future<String> _getAdminSessionToken() async {
    final prefs = await SharedPreferences.getInstance();
    final adminSessionToken =
        prefs.getString(kPrefAdminSessionToken)?.trim() ?? '';
    final role = (prefs.getString(kPrefUserRole) ?? '').toLowerCase();

    if (role != 'admin' || adminSessionToken.isEmpty) {
      throw Exception(
        'Sesi admin tidak valid. Silakan login ulang sebagai admin.',
      );
    }

    if (adminSessionToken == kTesterAdminSessionToken) {
      throw Exception(
        'Mode tester bypass tidak menyediakan sesi admin server. Gunakan login admin biasa untuk RPC admin.',
      );
    }

    return adminSessionToken;
  }
}
