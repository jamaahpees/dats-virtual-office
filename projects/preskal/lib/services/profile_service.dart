import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../models/user_work_location.dart';
import '../models/user_profile.dart';
import '../utils/constants.dart';

class ProfileService {
  ProfileService({SupabaseClient? client}) : _client = client;

  final SupabaseClient? _client;

  SupabaseClient get _supabaseClient => _client ?? Supabase.instance.client;

  static const String combinedIdentityType = 'NIP/NIK';
  static const List<String> snvtOptions = [
    'OPSDA Kalimantan V',
    'PJPA Kalimantan V',
    'Satker Kalimantan V',
    'PJSA Kalimantan V',
  ];
  static const List<String> identityOptions = [combinedIdentityType];
  static const List<String> employeeTypeOptions = ['ASN', 'NON_ASN'];

  Future<UserProfile> loadProfile() async {
    final remoteProfile = await refreshProfileFromServer();
    if (remoteProfile != null) {
      return remoteProfile;
    }

    final prefs = await SharedPreferences.getInstance();
    return UserProfile(
      name: prefs.getString(kPrefProfileName) ?? '',
      employeeType: prefs.getString(kPrefProfileEmployeeType) ?? 'ASN',
      identityType: _normalizeIdentityType(
        prefs.getString(kPrefProfileIdentityType) ?? combinedIdentityType,
      ),
      identityNumber: prefs.getString(kPrefProfileIdentityNumber) ?? '',
      workLocation: prefs.getString(kPrefProfileWorkLocation) ?? '',
      snvt: _normalizeSnvt(prefs.getString(kPrefProfileSnvt) ?? ''),
      jabatan: prefs.getString(kPrefProfileJabatan) ?? '',
      statusPegawai: prefs.getString(kPrefProfileStatusPegawai) ?? '',
    );
  }

  Future<List<UserWorkLocation>> loadOwnWorkLocations({
    String? username,
    String? password,
    String? adminSessionToken,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    final resolvedUsername = (username ?? prefs.getString(kPrefUsername) ?? '').trim();
    final resolvedPassword = (password ?? prefs.getString(kPrefUserPassword) ?? '').trim();
    final resolvedAdminToken =
        (adminSessionToken ?? prefs.getString(kPrefAdminSessionToken) ?? '').trim();
    final resolvedRole = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();

    try {
      dynamic response;
      if (resolvedRole == 'admin' && resolvedAdminToken.isNotEmpty) {
        response = await _supabaseClient.rpc(
          'pn_list_own_work_locations',
          params: {
            'p_admin_session_token': resolvedAdminToken,
          },
        );
      } else if (resolvedUsername.isNotEmpty && resolvedPassword.isNotEmpty) {
        response = await _supabaseClient.rpc(
          'pn_list_own_work_locations',
          params: {
            'p_username': resolvedUsername,
            'p_password': resolvedPassword,
          },
        );
      } else {
        return const [];
      }

      final rows = (response as List<dynamic>?) ?? const <dynamic>[];
      return rows
          .whereType<Map>()
          .map((item) => UserWorkLocation.fromJson(item.cast<String, dynamic>()))
          .where((item) => item.isActive)
          .toList(growable: false);
    } catch (_) {
      // Network failure — fallback to cached work locations
      return _loadCachedWorkLocations(prefs);
    }
  }

  /// Load cached work locations from SharedPreferences JSON
  static List<UserWorkLocation> _loadCachedWorkLocations(SharedPreferences prefs) {
    final cachedJson = prefs.getString(kPrefUserWorkLocationsCache);
    if (cachedJson == null || cachedJson.isEmpty) return const [];

    try {
      final List<dynamic> decoded = jsonDecode(cachedJson) as List<dynamic>;
      return decoded
          .whereType<Map<String, dynamic>>()
          .map((item) => UserWorkLocation.fromJson(item))
          .where((item) => item.isActive)
          .toList(growable: false);
    } catch (_) {
      return const [];
    }
  }

  Future<void> saveProfile(UserProfile profile) async {
    final validationError = validate(profile);
    if (validationError != null) {
      throw Exception(validationError);
    }

    final prefs = await SharedPreferences.getInstance();
    final username = prefs.getString(kPrefUsername)?.trim() ?? '';
    final password = prefs.getString(kPrefUserPassword)?.trim() ?? '';
    final role = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();
    final adminSessionToken =
        prefs.getString(kPrefAdminSessionToken)?.trim() ?? '';

    if (role == 'admin' && username.isNotEmpty && adminSessionToken.isNotEmpty) {
      await _supabaseClient.rpc(
        'pn_upsert_own_profile',
        params: {
          'p_admin_session_token': adminSessionToken,
          'p_name': profile.name.trim(),
          'p_employee_type': profile.employeeType.trim(),
          'p_identity_type': _normalizeIdentityType(profile.identityType),
          'p_identity_number': profile.identityNumber.trim(),
          'p_work_location': profile.workLocation.trim(),
          'p_snvt': _normalizeSnvt(profile.snvt),
        },
      );
    } else if (username.isNotEmpty && password.isNotEmpty) {
      await _supabaseClient.rpc(
        'pn_upsert_own_profile',
        params: {
          'p_username': username,
          'p_password': password,
          'p_name': profile.name.trim(),
          'p_employee_type': profile.employeeType.trim(),
          'p_identity_type': _normalizeIdentityType(profile.identityType),
          'p_identity_number': profile.identityNumber.trim(),
          'p_work_location': profile.workLocation.trim(),
          'p_snvt': _normalizeSnvt(profile.snvt),
        },
      );
    }

    await _saveProfileToPrefs(profile);
  }

  Future<UserProfile?> refreshProfileFromServer({
    String? username,
    String? password,
    String? adminSessionToken,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    final effectiveUsername =
        username?.trim() ?? prefs.getString(kPrefUsername)?.trim() ?? '';
    final effectivePassword =
        password?.trim() ?? prefs.getString(kPrefUserPassword)?.trim() ?? '';
    final effectiveAdminSessionToken =
        adminSessionToken?.trim() ??
        prefs.getString(kPrefAdminSessionToken)?.trim() ??
        '';
    final role = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();

    try {
      final dynamic response;
      if (role == 'admin' && effectiveAdminSessionToken.isNotEmpty) {
        response = await _supabaseClient.rpc(
          'pn_get_own_profile',
          params: {
            'p_admin_session_token': effectiveAdminSessionToken,
          },
        );
      } else {
        if (effectiveUsername.isEmpty || effectivePassword.isEmpty) {
          return null;
        }

        response = await _supabaseClient.rpc(
          'pn_get_own_profile',
          params: {
            'p_username': effectiveUsername,
            'p_password': effectivePassword,
          },
        );
      }

      final rows = (response as List<dynamic>?) ?? <dynamic>[];
      if (rows.isEmpty) {
        return null;
      }

      final profile = _normalizeProfile(
        UserProfile.fromJson((rows.first as Map).cast<String, dynamic>()),
      );
      await _saveProfileToPrefs(profile);
      return profile;
    } catch (_) {
      return null;
    }
  }

  Future<void> clearLocalProfile() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(kPrefProfileName);
    await prefs.remove(kPrefProfileEmployeeType);
    await prefs.remove(kPrefProfileIdentityType);
    await prefs.remove(kPrefProfileIdentityNumber);
    await prefs.remove(kPrefProfileWorkLocation);
    await prefs.remove(kPrefProfileSnvt);
    await prefs.remove(kPrefProfileJabatan);
    await prefs.remove(kPrefProfileStatusPegawai);
  }

  String? validate(UserProfile profile) {
    if (!profile.isComplete) {
      return 'Semua data profile wajib diisi.';
    }

    if (_normalizeIdentityType(profile.identityType) != combinedIdentityType) {
      return 'Jenis identitas tidak valid. Gunakan NIP/NIK.';
    }

    if (!snvtOptions.contains(profile.snvt)) {
      return 'SNVT wajib dipilih.';
    }

    final identity = profile.identityNumber.trim();
    if (!RegExp(r'^[a-zA-Z0-9]+$').hasMatch(identity)) {
      return 'Nomor identitas hanya boleh huruf dan angka.';
    }

    return null;
  }

  static String _normalizeIdentityType(String identityType) {
    final normalized = identityType.trim().toUpperCase();
    if (normalized == 'NIP' || normalized == 'NIK' || normalized == 'NIP/NIK') {
      return combinedIdentityType;
    }
    return combinedIdentityType;
  }

  static String _normalizeSnvt(String snvt) {
    final normalized = snvt.trim().toUpperCase();
    if (normalized.isEmpty) {
      return '';
    }

    switch (normalized) {
      case 'OP':
      case 'OPSDA KALIMANTAN V':
        return 'OPSDA Kalimantan V';
      case 'PJPA':
      case 'PJPA KALIMANTAN V':
        return 'PJPA Kalimantan V';
      case 'BALAI':
      case 'SATKER BWS KALIMANTAN V':
      case 'SATKER KALIMANTAN V':
        return 'Satker Kalimantan V';
      case 'PJSA':
      case 'PJSA KALIMANTAN V':
        return 'PJSA Kalimantan V';
      default:
        return snvt.trim();
    }
  }

  UserProfile _normalizeProfile(UserProfile profile) {
    return profile.copyWith(
      employeeType: profile.employeeType.trim().toUpperCase() == 'NON ASN'
          ? 'NON_ASN'
          : profile.employeeType.trim().toUpperCase(),
      identityType: _normalizeIdentityType(profile.identityType),
      snvt: _normalizeSnvt(profile.snvt),
      jabatan: profile.jabatan.trim(),
      statusPegawai: profile.statusPegawai.trim(),
    );
  }

  Future<void> _saveProfileToPrefs(UserProfile profile) async {
    final normalizedProfile = _normalizeProfile(profile);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(kPrefProfileName, normalizedProfile.name.trim());
    await prefs.setString(
      kPrefProfileEmployeeType,
      normalizedProfile.employeeType.trim(),
    );
    await prefs.setString(
      kPrefProfileIdentityType,
      normalizedProfile.identityType.trim(),
    );
    await prefs.setString(
      kPrefProfileIdentityNumber,
      normalizedProfile.identityNumber.trim(),
    );
    await prefs.setString(
      kPrefProfileWorkLocation,
      normalizedProfile.workLocation.trim(),
    );
    await prefs.setString(kPrefProfileSnvt, normalizedProfile.snvt.trim());
    await prefs.setString(
      kPrefProfileJabatan,
      normalizedProfile.jabatan.trim(),
    );
    await prefs.setString(
      kPrefProfileStatusPegawai,
      normalizedProfile.statusPegawai.trim(),
    );
  }

  /// Fetches work locations from Supabase and caches them to SharedPreferences
  /// Returns the fetched locations, or empty list if failed
  Future<List<UserWorkLocation>> fetchAndCacheWorkLocations({
    String? username,
    String? password,
    String? adminSessionToken,
  }) async {
    try {
      final locations = await loadOwnWorkLocations(
        username: username,
        password: password,
        adminSessionToken: adminSessionToken,
      );

      if (locations.isNotEmpty) {
        final prefs = await SharedPreferences.getInstance();

        // Cache first active location to SharedPreferences for legacy offline fallback
        final firstLocation = locations.first;
        await prefs.setDouble(kPrefUserWorkLat, firstLocation.latitude);
        await prefs.setDouble(kPrefUserWorkLng, firstLocation.longitude);
        await prefs.setInt(kPrefUserWorkRadiusMeters, firstLocation.radiusMeters);
        await prefs.setString(kPrefProfileWorkLocation, firstLocation.effectiveWorkLabel);

        // Cache full locations list as JSON for multi-radius offline support
        final jsonList = jsonEncode(locations.map((l) => l.toJson()).toList());
        await prefs.setString(kPrefUserWorkLocationsCache, jsonList);
      }

      return locations;
    } catch (_) {
      // Return cached data if fetch fails
      return const [];
    }
  }
}
