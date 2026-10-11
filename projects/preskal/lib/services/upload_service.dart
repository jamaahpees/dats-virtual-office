import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:http/http.dart' as http;
import '../models/attendance_payload.dart';
import '../models/special_attendance_request.dart';
import '../utils/constants.dart';

enum UploadOutcome { success, retryableNetworkFailure, nonRetryableFailure }

class SpecialAttendanceUploadMetadata {
  const SpecialAttendanceUploadMetadata({
    this.username,
    this.profileName,
    this.identityType,
  });

  final String? username;
  final String? profileName;
  final String? identityType;
}

class UploadResult {
  final bool success;
  final String message;
  final UploadOutcome outcome;
  final String? attachmentUrl;

  const UploadResult({
    required this.success,
    required this.message,
    required this.outcome,
    this.attachmentUrl,
  });

  bool get isRetryable => outcome == UploadOutcome.retryableNetworkFailure;
}

class UploadService {
  UploadService({http.Client? httpClient})
    : _httpClient = httpClient ?? http.Client();

  final http.Client _httpClient;

  static const Set<String> _attachmentUrlKeys = <String>{
    'attachment_url',
    'attachmenturl',
    'webviewlink',
    'web_view_link',
    'file_url',
    'fileurl',
    'url',
  };

  String _buildNamaNik(AttendancePayload payload) {
    final id = payload.identityNumber.trim();
    if (RegExp(r'^\d+$').hasMatch(id)) return id;

    final fallbackDigits = payload.username.replaceAll(RegExp(r'\D'), '');
    if (fallbackDigits.isNotEmpty) return fallbackDigits;
    return '0';
  }

  /// Builds additive legacy webhook fields for special requests.
  ///
  /// Review state is intentionally excluded here because Flutter must read the
  /// user-visible/admin-visible status from Supabase-backed request records,
  /// not from the legacy webhook ingest payload.
  Map<String, String> buildLegacyCompatibleSpecialRequestFields(
    SpecialAttendanceRequest request,
  ) {
    return {
      'type': request.type.value,
      'attendance_date': request.attendanceDate,
      'attendance_time': request.attendanceTime,
      'requester_identity': request.requesterIdentity,
      'attachment_image_path': request.attachmentImagePath,
      if (request.keterangan != null) 'keterangan': request.keterangan!,
      if (request.endDate != null) 'end_date': SpecialAttendanceRequest.formatAttendanceDate(request.endDate!),
    };
  }

  Map<String, String> buildLegacyCompatibleSpecialRequestMultipartFields(
    SpecialAttendanceRequest request, {
    SpecialAttendanceUploadMetadata metadata =
        const SpecialAttendanceUploadMetadata(),
  }) {
    final requesterIdentity = request.requesterIdentity.trim();
    final username = metadata.username?.trim();
    final profileName = metadata.profileName?.trim();
    final identityType = metadata.identityType?.trim();

    return {
      ...buildLegacyCompatibleSpecialRequestFields(request),
      'attendance_datetime':
          '${request.attendanceDate}T${request.attendanceTime}',
      if (username != null && username.isNotEmpty) 'username': username,
      if (profileName != null && profileName.isNotEmpty) ...{
        'requester_name': profileName,
        'profile_name': profileName,
        'nama': profileName,
      },
      if (identityType != null && identityType.isNotEmpty)
        'identity_type': identityType,
      if (requesterIdentity.isNotEmpty) ...{
        'identity_number': requesterIdentity,
        'nik_nip': requesterIdentity,
        'nip_nik': requesterIdentity,
      },
    };
  }

  Future<bool> canReachUploadBackend() async {
    try {
      final response = await _httpClient
          .get(Uri.parse(kSupabaseUrl))
          .timeout(const Duration(seconds: 5));
      return response.statusCode > 0;
    } catch (_) {
      return false;
    }
  }

  Future<UploadResult> uploadSpecialAttendanceRequest(
    SpecialAttendanceRequest request, {
    SpecialAttendanceUploadMetadata metadata =
        const SpecialAttendanceUploadMetadata(),
  }) async {
    try {
      final attachmentPath = request.attachmentImagePath.trim();
      if (attachmentPath.isEmpty) {
        return const UploadResult(
          success: false,
          message: 'Attachment image path is missing from special request.',
          outcome: UploadOutcome.nonRetryableFailure,
        );
      }

      final file = File(attachmentPath);
      if (!await file.exists()) {
        return UploadResult(
          success: false,
          message:
              'Special request attachment file not found at $attachmentPath',
          outcome: UploadOutcome.nonRetryableFailure,
        );
      }

      final multipartFields =
          buildLegacyCompatibleSpecialRequestMultipartFields(
            request,
            metadata: metadata,
          );
      var multipartRequest = http.MultipartRequest(
        'POST',
        Uri.parse(kWebhookUrl),
      );

      final String username = 'preskal_app';
      final String password = 'SecurePreskal2026';
      final String basicAuth =
          'Basic ${base64Encode(utf8.encode('$username:$password'))}';
      multipartRequest.headers['Authorization'] = basicAuth;
      multipartRequest.fields.addAll(multipartFields);
      String sanitize(String input) => input.replaceAll(RegExp(r'[^a-zA-Z0-9]'), '_').replaceAll(RegExp(r'_+'), '_');
      
      final typeVal = request.type.value.toLowerCase();
      final typeCaps = typeVal.toUpperCase();
      final shortType = typeVal == 'izin' ? 'iz' : (typeVal == 'sakit' ? 'sk' : 'ct');
      final dayStr = request.selectedDate.day.toString().padLeft(2, '0');
      final dateSuffix = '$shortType$dayStr';
      
      final dateStr = request.attendanceDate.replaceAll('-', '');
      final uName = sanitize(metadata.username ?? request.requesterIdentity);
      final pName = sanitize(metadata.profileName ?? 'User');
      
      final ext = attachmentPath.contains('.') ? attachmentPath.split('.').last : 'jpg';
      final customFileName = '${typeCaps}_${uName}_${pName}_${dateStr}_$dateSuffix.$ext';

      multipartRequest.files.add(
        await http.MultipartFile.fromPath(
          'file', 
          attachmentPath,
          filename: customFileName,
        ),
      );

      final streamedResponse = await _httpClient
          .send(multipartRequest)
          .timeout(const Duration(seconds: kNetworkTimeoutSeconds));

      final response = await http.Response.fromStream(streamedResponse);

      if (response.statusCode == 200 || response.statusCode == 201) {
        return UploadResult(
          success: true,
          message: 'Special attendance request uploaded successfully.',
          outcome: UploadOutcome.success,
          attachmentUrl: _extractAttachmentUrl(response.body),
        );
      }

      return UploadResult(
        success: false,
        message:
            'Upload failed with status code: ${response.statusCode}. Response: ${response.body}',
        outcome: UploadOutcome.nonRetryableFailure,
      );
    } on SocketException {
      return const UploadResult(
        success: false,
        message: 'Network error. Please check your internet connection.',
        outcome: UploadOutcome.retryableNetworkFailure,
      );
    } on TimeoutException {
      return UploadResult(
        success: false,
        message: 'Upload timed out after $kNetworkTimeoutSeconds seconds.',
        outcome: UploadOutcome.retryableNetworkFailure,
      );
    } catch (e) {
      return UploadResult(
        success: false,
        message: 'An unexpected error occurred: $e',
        outcome: UploadOutcome.nonRetryableFailure,
      );
    }
  }

  String? _extractAttachmentUrl(String responseBody) {
    if (responseBody.trim().isEmpty) {
      return null;
    }

    try {
      final decoded = jsonDecode(responseBody);
      return _findAttachmentUrl(decoded);
    } catch (_) {
      return null;
    }
  }

  String? _findAttachmentUrl(dynamic value) {
    if (value is Map) {
      for (final entry in value.entries) {
        final key = entry.key.toString().trim().toLowerCase();
        final candidateValue = entry.value;
        if (_attachmentUrlKeys.contains(key)) {
          final normalized = candidateValue?.toString().trim();
          if (normalized != null && normalized.isNotEmpty) {
            return normalized;
          }
        }
      }

      for (final nestedValue in value.values) {
        final nestedResult = _findAttachmentUrl(nestedValue);
        if (nestedResult != null) {
          return nestedResult;
        }
      }
    }

    if (value is List) {
      for (final item in value) {
        final nestedResult = _findAttachmentUrl(item);
        if (nestedResult != null) {
          return nestedResult;
        }
      }
    }

    return null;
  }

  Future<UploadResult> uploadAttendance(AttendancePayload payload) async {
    try {
      if (payload.imagePath == null) {
        return const UploadResult(
          success: false,
          message: 'Image path is missing from payload.',
          outcome: UploadOutcome.nonRetryableFailure,
        );
      }

      final file = File(payload.imagePath!);
      if (!await file.exists()) {
        return UploadResult(
          success: false,
          message: 'Watermarked image file not found at ${payload.imagePath}',
          outcome: UploadOutcome.nonRetryableFailure,
        );
      }

      var request = http.MultipartRequest('POST', Uri.parse(kWebhookUrl));

      // Add authentication headers
      final String username = 'preskal_app';
      final String password = 'SecurePreskal2026';
      final String basicAuth =
          'Basic ${base64Encode(utf8.encode('$username:$password'))}';
      request.headers['Authorization'] = basicAuth;

      // Add text fields
      request.fields['username'] = payload.username;
      request.fields['attendance_type'] = payload.attendanceType;
      request.fields['timestamp'] = payload.trustedTimestamp.toIso8601String();
      request.fields['attendance_datetime'] = payload.trustedTimestamp
          .toIso8601String();
      request.fields['attendance_date'] = payload.attendanceDate;
      request.fields['attendance_time'] = payload.attendanceTime;
      request.fields['latitude'] = payload.latitude.toString();
      request.fields['longitude'] = payload.longitude.toString();
      request.fields['lat'] = payload.latitude.toStringAsFixed(6);
      request.fields['lng'] = payload.longitude.toStringAsFixed(6);
      request.fields['google_maps_url'] =
          'https://maps.google.com/?q=${payload.latitude.toStringAsFixed(6)},${payload.longitude.toStringAsFixed(6)}';
      request.fields['address'] = payload.address;
      request.fields['is_mocked'] = payload.isMocked.toString();
      request.fields['face_detected'] = payload.faceDetected.toString();
      request.fields['ntp_verified'] = payload.ntpVerified.toString();
      request.fields['profile_name'] = payload.profileName;
      request.fields['identity_type'] = payload.identityType;
      request.fields['identity_number'] = payload.identityNumber;
      request.fields['nama'] = payload.profileName;
      request.fields['nik_nip'] = payload.identityNumber;
      request.fields['nip_nik'] = payload.identityNumber;
      request.fields['work_location'] = payload.workLocation;
      request.fields['snvt'] = payload.snvt;

      // n8n workflow contract
      request.fields['type'] = payload.attendanceType;
      request.fields['lokasi'] = payload.address;
      request.fields['nama_nik'] = _buildNamaNik(payload);

      // Add image file
      request.files.add(
        await http.MultipartFile.fromPath('file', payload.imagePath!),
      );

      final streamedResponse = await _httpClient
          .send(request)
          .timeout(const Duration(seconds: kNetworkTimeoutSeconds));

      final response = await http.Response.fromStream(streamedResponse);

      if (response.statusCode == 200 || response.statusCode == 201) {
        return const UploadResult(
          success: true,
          message: 'Attendance uploaded successfully.',
          outcome: UploadOutcome.success,
        );
      } else {
        return UploadResult(
          success: false,
          message:
              'Upload failed with status code: ${response.statusCode}. Response: ${response.body}',
          outcome: UploadOutcome.nonRetryableFailure,
        );
      }
    } on SocketException {
      return const UploadResult(
        success: false,
        message: 'Network error. Please check your internet connection.',
        outcome: UploadOutcome.retryableNetworkFailure,
      );
    } on TimeoutException {
      return UploadResult(
        success: false,
        message: 'Upload timed out after $kNetworkTimeoutSeconds seconds.',
        outcome: UploadOutcome.retryableNetworkFailure,
      );
    } catch (e) {
      return UploadResult(
        success: false,
        message: 'An unexpected error occurred: $e',
        outcome: UploadOutcome.nonRetryableFailure,
      );
    }
  }
}
