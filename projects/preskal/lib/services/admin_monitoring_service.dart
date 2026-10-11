import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../utils/constants.dart';

typedef AdminMonitoringRpcInvoker =
    Future<dynamic> Function(
      String functionName, {
      Map<String, dynamic>? params,
    });

class AdminMonitoringServiceException implements Exception {
  const AdminMonitoringServiceException({
    required this.code,
    required this.message,
  });

  final String code;
  final String message;

  factory AdminMonitoringServiceException.unauthorized() {
    return const AdminMonitoringServiceException(
      code: 'admin-monitoring-unauthorized',
      message: 'Kredensial admin tidak valid.',
    );
  }

  factory AdminMonitoringServiceException.failure(String reason) {
    return AdminMonitoringServiceException(
      code: 'admin-monitoring-failure',
      message: reason,
    );
  }

  @override
  String toString() => 'AdminMonitoringServiceException($code): $message';
}

class EmployeeAttendanceStatus {
  const EmployeeAttendanceStatus({
    required this.nama,
    required this.nik,
    required this.jabatan,
    required this.statusPegawai,
    required this.workLocation,
    required this.statusKehadiran,
    required this.jamMasuk,
    required this.jamPulang,
    required this.tanggalData,
  });

  final String nama;
  final String nik;
  final String jabatan;
  final String statusPegawai;
  final String workLocation;
  final String statusKehadiran;
  final String? jamMasuk;
  final String? jamPulang;
  final DateTime? tanggalData;

  factory EmployeeAttendanceStatus.fromJson(Map<String, dynamic> json) {
    DateTime? parsedDate;
    final rawDate = (json['tanggal_data'] ?? json['tanggalData'])?.toString();
    if (rawDate != null && rawDate.trim().isNotEmpty) {
      parsedDate = DateTime.tryParse(rawDate);
    }

    String? normalizeColumn(String key, {String Function(String)? normalizer}) {
      final value = json[key];
      if (value == null) return null;
      final stringValue = value.toString().trim();
      return normalizer?.call(stringValue) ?? stringValue;
    }

    return EmployeeAttendanceStatus(
      nama: normalizeColumn('nama') ?? '',
      nik: normalizeColumn('nik') ?? '',
      jabatan: normalizeColumn('jabatan') ?? '',
      statusPegawai: normalizeColumn('status_pegawai') ?? '',
      workLocation: normalizeColumn('work_location') ?? '',
      statusKehadiran: normalizeColumn('status_kehadiran') ?? '',
      jamMasuk: normalizeColumn('jam_masuk'),
      jamPulang: normalizeColumn('jam_pulang'),
      tanggalData: parsedDate,
    );
  }
}

class AdminMonitoringService {
  AdminMonitoringService({
    SupabaseClient? client,
    AdminMonitoringRpcInvoker? rpcInvoker,
    Future<SharedPreferences> Function()? sharedPreferencesLoader,
  }) : _client = client,
       _rpcInvoker = rpcInvoker,
       _sharedPreferencesLoader =
           sharedPreferencesLoader ?? SharedPreferences.getInstance;

  final SupabaseClient? _client;
  final AdminMonitoringRpcInvoker? _rpcInvoker;
  final Future<SharedPreferences> Function() _sharedPreferencesLoader;

  SupabaseClient get _supabaseClient => _client ?? Supabase.instance.client;

  Future<dynamic> _callRpc(
    String functionName, {
    Map<String, dynamic>? params,
  }) {
    final rpcInvoker = _rpcInvoker;
    if (rpcInvoker != null) {
      return rpcInvoker(functionName, params: params);
    }

    return _supabaseClient.rpc(functionName, params: params);
  }

  Future<List<EmployeeAttendanceStatus>> fetchEmployeeAttendanceStatus() async {
    final adminSessionToken = await _getAdminSessionToken();
    try {
      final response = await _callRpc(
        'pn_admin_list_employee_attendance_status',
        params: {
          'p_admin_session_token': adminSessionToken,
        },
      );

      final rows = (response as List<dynamic>?) ?? <dynamic>[];
      return rows
          .map(
            (item) => EmployeeAttendanceStatus.fromJson(
              (item as Map).cast<String, dynamic>(),
            ),
          )
          .toList();
    } on PostgrestException catch (error) {
      throw _mapPostgrestError(error);
    } catch (error) {
      throw AdminMonitoringServiceException.failure(error.toString());
    }
  }

  Future<String> _getAdminSessionToken() async {
    final prefs = await _sharedPreferencesLoader();
    final adminSessionToken =
        prefs.getString(kPrefAdminSessionToken)?.trim() ?? '';
    final role = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();

    if (role != 'admin' || adminSessionToken.isEmpty) {
      throw AdminMonitoringServiceException.unauthorized();
    }

    if (adminSessionToken == kTesterAdminSessionToken) {
      throw AdminMonitoringServiceException.failure(
        'Mode tester bypass tidak menyediakan sesi admin server.',
      );
    }

    return adminSessionToken;
  }

  AdminMonitoringServiceException _mapPostgrestError(PostgrestException error) {
    final normalized = [
      error.code,
      error.message,
      error.details,
      error.hint,
    ].whereType<String>().join(' ').toLowerCase();

    if (_looksLikeUnauthorized(normalized)) {
      return AdminMonitoringServiceException.unauthorized();
    }

    return AdminMonitoringServiceException.failure(error.toString());
  }

  bool _looksLikeUnauthorized(String normalizedError) {
    return normalizedError.contains('401') ||
        normalizedError.contains('permission denied') ||
        normalizedError.contains('admin credentials');
  }
}
