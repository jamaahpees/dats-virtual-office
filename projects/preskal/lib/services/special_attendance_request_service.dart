import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import '../models/special_attendance_request.dart';
import '../utils/constants.dart';
import 'upload_service.dart';

abstract class SpecialAttendanceSubmissionGateway {
  Future<UploadResult> submitRequest(SpecialAttendanceRequest request);
}

abstract class SpecialAttendanceReviewGateway {
  Future<SpecialAttendanceRequest> createPendingRequest({
    required SpecialAttendanceRequest request,
  });

  Future<List<SpecialAttendanceRequest>> fetchUserRequests({
    required String requesterIdentity,
  });

  Future<SpecialAttendanceRequest> deletePendingRequest({
    required String requesterIdentity,
    required SpecialAttendanceType type,
    required DateTime selectedDate,
  });

  Future<List<SpecialAttendanceRequest>> fetchAdminRequests({
    required String adminSessionToken,
  });

  Future<SpecialAttendanceRequest> updateReview({
    required String adminSessionToken,
    required SpecialAttendanceReviewUpdate update,
  });
}

class SpecialAttendanceServiceException implements Exception {
  const SpecialAttendanceServiceException({
    required this.code,
    required this.message,
  });

  final String code;
  final String message;

  factory SpecialAttendanceServiceException.duplicateRequest() {
    return const SpecialAttendanceServiceException(
      code: 'duplicate-request',
      message: SpecialAttendanceContract.duplicateConflictMessage,
    );
  }

  factory SpecialAttendanceServiceException.rejectReasonRequired() {
    return const SpecialAttendanceServiceException(
      code: 'reject-reason-required',
      message: SpecialAttendanceContract.rejectReasonRequiredMessage,
    );
  }

  factory SpecialAttendanceServiceException.invalidReviewTransition() {
    return const SpecialAttendanceServiceException(
      code: 'invalid-review-transition',
      message: SpecialAttendanceContract.invalidReviewTransitionMessage,
    );
  }

  factory SpecialAttendanceServiceException.deletePendingOnly() {
    return const SpecialAttendanceServiceException(
      code: 'delete-pending-only',
      message: SpecialAttendanceContract.deletePendingOnlyMessage,
    );
  }

  @override
  String toString() => 'SpecialAttendanceServiceException($code): $message';
}

typedef SpecialAttendanceRpcInvoker =
    Future<dynamic> Function(
      String functionName, {
      Map<String, dynamic>? params,
    });

class SpecialAttendanceReviewUpdate {
  SpecialAttendanceReviewUpdate({
    required this.requesterIdentity,
    required this.type,
    required this.selectedDate,
    required this.status,
    String? rejectReason,
  }) : rejectReason = SpecialAttendanceRules.normalizeRejectReason(
         status: status,
         rejectReason: rejectReason,
       );

  final String requesterIdentity;
  final SpecialAttendanceType type;
  final DateTime selectedDate;
  final SpecialAttendanceReviewStatus status;
  final String? rejectReason;

  String get duplicateKey => SpecialAttendanceDuplicateKey.build(
    requesterIdentity: requesterIdentity,
    type: type,
    selectedDate: selectedDate,
  );
}

class SpecialAttendanceRequestService {
  SpecialAttendanceRequestService({
    SpecialAttendanceSubmissionGateway? submissionGateway,
    SpecialAttendanceReviewGateway? reviewGateway,
    Future<SharedPreferences> Function()? sharedPreferencesLoader,
    UploadService? uploadService,
  }) : _sharedPreferencesLoader =
           sharedPreferencesLoader ?? SharedPreferences.getInstance,
       _submissionGateway =
           submissionGateway ??
           WebhookSpecialAttendanceSubmissionGateway(
             uploadService: uploadService ?? UploadService(),
             sharedPreferencesLoader:
                 sharedPreferencesLoader ?? SharedPreferences.getInstance,
           ),
       _reviewGateway =
           reviewGateway ?? SupabaseSpecialAttendanceReviewGateway();

  final SpecialAttendanceSubmissionGateway _submissionGateway;
  final SpecialAttendanceReviewGateway _reviewGateway;
  final Future<SharedPreferences> Function() _sharedPreferencesLoader;

  Future<UploadResult> submitRequest(SpecialAttendanceRequest request) async {
    return _submissionGateway.submitRequest(request);
  }

  Future<SpecialAttendanceRequest> persistSubmittedRequest(
    SpecialAttendanceRequest request,
  ) async {
    final resolvedRequesterIdentity =
        request.requesterIdentity.trim().isNotEmpty
        ? request.requesterIdentity.trim()
        : await _getRequesterIdentity();

    return _reviewGateway.createPendingRequest(
      request: request.copyWith(
        requesterIdentity: resolvedRequesterIdentity,
        reviewStatus: SpecialAttendanceReviewStatus.pending,
        rejectReason: null,
      ),
    );
  }

  Future<List<SpecialAttendanceRequest>> fetchUserRequests({
    String? requesterIdentity,
  }) async {
    final resolvedRequesterIdentity =
        requesterIdentity ?? await _getRequesterIdentity();

    return _reviewGateway.fetchUserRequests(
      requesterIdentity: resolvedRequesterIdentity,
    );
  }

  Future<SpecialAttendanceRequest> deletePendingRequest(
    SpecialAttendanceRequest request,
  ) async {
    final resolvedRequesterIdentity = await _getRequesterIdentity();

    return _reviewGateway.deletePendingRequest(
      requesterIdentity: resolvedRequesterIdentity,
      type: request.type,
      selectedDate: request.selectedDate,
    );
  }

  Future<List<SpecialAttendanceRequest>> fetchAdminRequests() async {
    final adminSessionToken = await _getAdminSessionToken();
    return _reviewGateway.fetchAdminRequests(
      adminSessionToken: adminSessionToken,
    );
  }

  Future<SpecialAttendanceRequest> updateAdminReview(
    SpecialAttendanceReviewUpdate update,
  ) async {
    final adminSessionToken = await _getAdminSessionToken();
    return _reviewGateway.updateReview(
      adminSessionToken: adminSessionToken,
      update: update,
    );
  }

  Future<String> _getRequesterIdentity() async {
    final prefs = await _sharedPreferencesLoader();
    final requesterIdentity =
        prefs.getString(kPrefProfileIdentityNumber)?.trim() ?? '';
    if (requesterIdentity.isNotEmpty) {
      return requesterIdentity;
    }

    final username = prefs.getString(kPrefUsername)?.trim() ?? '';
    if (username.isEmpty) {
      throw StateError('Requester identity is unavailable.');
    }

    return username;
  }

  Future<String> _getAdminSessionToken() async {
    final prefs = await _sharedPreferencesLoader();
    final adminSessionToken =
        prefs.getString(kPrefAdminSessionToken)?.trim() ?? '';
    final role = (prefs.getString(kPrefUserRole) ?? '').trim().toLowerCase();

    if (role != 'admin' || adminSessionToken.isEmpty) {
      throw StateError('Admin credentials are unavailable.');
    }

    if (adminSessionToken == kTesterAdminSessionToken) {
      throw StateError(
        'Mode tester bypass tidak menyediakan sesi admin server.',
      );
    }

    return adminSessionToken;
  }
}

class WebhookSpecialAttendanceSubmissionGateway
    implements SpecialAttendanceSubmissionGateway {
  WebhookSpecialAttendanceSubmissionGateway({
    required UploadService uploadService,
    Future<SharedPreferences> Function()? sharedPreferencesLoader,
  }) : _uploadService = uploadService,
       _sharedPreferencesLoader =
           sharedPreferencesLoader ?? SharedPreferences.getInstance;

  final UploadService _uploadService;
  final Future<SharedPreferences> Function() _sharedPreferencesLoader;

  @override
  Future<UploadResult> submitRequest(SpecialAttendanceRequest request) async {
    final prefs = await _sharedPreferencesLoader();
    final requesterIdentity = request.requesterIdentity.trim();
    final storedIdentity =
        prefs.getString(kPrefProfileIdentityNumber)?.trim() ?? '';
    final resolvedIdentity = requesterIdentity.isNotEmpty
        ? requesterIdentity
        : storedIdentity;
    final effectiveRequest = resolvedIdentity == requesterIdentity
        ? request
        : request.copyWith(requesterIdentity: resolvedIdentity);

    return _uploadService.uploadSpecialAttendanceRequest(
      effectiveRequest,
      metadata: SpecialAttendanceUploadMetadata(
        username: prefs.getString(kPrefUsername)?.trim(),
        profileName:
            prefs.getString(kPrefProfileName)?.trim() ??
            prefs.getString(kPrefUserFullName)?.trim(),
        identityType: prefs.getString(kPrefProfileIdentityType)?.trim(),
      ),
    );
  }
}

class SupabaseSpecialAttendanceReviewGateway
    implements SpecialAttendanceReviewGateway {
  SupabaseSpecialAttendanceReviewGateway({
    SupabaseClient? client,
    SpecialAttendanceRpcInvoker? rpcInvoker,
  }) : _client = client,
       _rpcInvoker = rpcInvoker;

  final SupabaseClient? _client;
  final SpecialAttendanceRpcInvoker? _rpcInvoker;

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

  @override
  Future<SpecialAttendanceRequest> createPendingRequest({
    required SpecialAttendanceRequest request,
  }) async {
    final baseParams = <String, dynamic>{
      'p_requester_identity': request.requesterIdentity.trim(),
      'p_type': request.type.value,
      'p_selected_date': SpecialAttendanceRequest.formatAttendanceDate(
        request.selectedDate,
      ),
      'p_attendance_time': request.attendanceTime.trim(),
      'p_keterangan': request.keterangan,
      'p_attachment_image_path': request.attachmentImagePath.trim(),
      if (request.endDate != null)
        'p_end_date': SpecialAttendanceRequest.formatAttendanceDate(
          request.endDate!,
        ),
    };
    final attachmentUrl = request.attachmentUrl?.trim();
    final requestParams = <String, dynamic>{
      ...baseParams,
      if (attachmentUrl != null && attachmentUrl.isNotEmpty)
        'p_attachment_url': attachmentUrl,
    };

    try {
      final response = await _callRpc(
        SpecialAttendanceContract.createRpc,
        params: requestParams,
      );

      return _mergeAttachmentUrl(
        request: request,
        mappedRequest: _mapRequestRow(response),
      );
    } catch (error) {
      if (_shouldRetryCreateWithoutAttachmentUrl(error, attachmentUrl)) {
        try {
          final fallbackResponse = await _callRpc(
            SpecialAttendanceContract.createRpc,
            params: baseParams,
          );
          return _mergeAttachmentUrl(
            request: request,
            mappedRequest: _mapRequestRow(fallbackResponse),
          );
        } catch (fallbackError) {
          throw _mapGatewayError(fallbackError);
        }
      }

      throw _mapGatewayError(error);
    }
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchUserRequests({
    required String requesterIdentity,
  }) async {
    final response = await _callRpc(
      SpecialAttendanceContract.userListRpc,
      params: {'p_requester_identity': requesterIdentity.trim()},
    );

    final rows = (response as List<dynamic>?) ?? <dynamic>[];
    return rows.map(_mapRequestRow).toList();
  }

  @override
  Future<SpecialAttendanceRequest> deletePendingRequest({
    required String requesterIdentity,
    required SpecialAttendanceType type,
    required DateTime selectedDate,
  }) async {
    try {
      final response = await _callRpc(
        SpecialAttendanceContract.userDeleteRpc,
        params: {
          'p_requester_identity': requesterIdentity.trim(),
          'p_type': type.value,
          'p_selected_date': SpecialAttendanceRequest.formatAttendanceDate(
            selectedDate,
          ),
        },
      );

      return _mapRequestRow(response);
    } catch (error) {
      throw _mapGatewayError(error);
    }
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchAdminRequests({
    required String adminSessionToken,
  }) async {
    final response = await _callRpc(
      SpecialAttendanceContract.adminListBySessionRpc,
      params: {
        'p_admin_session_token': adminSessionToken.trim(),
      },
    );

    final rows = (response as List<dynamic>?) ?? <dynamic>[];
    return rows.map(_mapRequestRow).toList();
  }

  @override
  Future<SpecialAttendanceRequest> updateReview({
    required String adminSessionToken,
    required SpecialAttendanceReviewUpdate update,
  }) async {
    try {
      final response = await _callRpc(
        SpecialAttendanceContract.adminReviewBySessionRpc,
        params: {
          'p_admin_session_token': adminSessionToken.trim(),
          'p_requester_identity': update.requesterIdentity.trim(),
          'p_type': update.type.value,
          'p_selected_date': SpecialAttendanceRequest.formatAttendanceDate(
            update.selectedDate,
          ),
          'p_review_status': update.status.value,
          'p_reject_reason': update.rejectReason,
        },
      );

      return _mapRequestRow(response);
    } catch (error) {
      throw _mapGatewayError(error);
    }
  }

  SpecialAttendanceRequest _mapRequestRow(dynamic item) {
    return SpecialAttendanceRequest.fromJson(
      (item as Map).cast<String, dynamic>(),
    );
  }

  SpecialAttendanceRequest _mergeAttachmentUrl({
    required SpecialAttendanceRequest request,
    required SpecialAttendanceRequest mappedRequest,
  }) {
    final requestAttachmentUrl = request.attachmentUrl?.trim();
    final mappedAttachmentUrl = mappedRequest.attachmentUrl?.trim();
    if (mappedAttachmentUrl != null && mappedAttachmentUrl.isNotEmpty) {
      return mappedRequest;
    }
    if (requestAttachmentUrl == null || requestAttachmentUrl.isEmpty) {
      return mappedRequest;
    }

    return mappedRequest.copyWith(attachmentUrl: requestAttachmentUrl);
  }

  bool _shouldRetryCreateWithoutAttachmentUrl(
    Object error,
    String? attachmentUrl,
  ) {
    if (attachmentUrl == null || attachmentUrl.isEmpty) {
      return false;
    }

    final normalized = error.toString().toLowerCase();
    return normalized.contains('p_attachment_url') &&
        (normalized.contains('parameter') ||
            normalized.contains('named') ||
            normalized.contains('unexpected') ||
            normalized.contains('function') ||
            normalized.contains('does not exist'));
  }

  SpecialAttendanceServiceException _mapGatewayError(Object error) {
    if (error is SpecialAttendanceServiceException) {
      return error;
    }

    final genericNormalized = error.toString().toLowerCase();

    if (error is PostgrestException) {
      final normalized = [
        error.code,
        error.message,
        error.details,
        error.hint,
      ].whereType<String>().join(' ').toLowerCase();

      if (_looksLikeDuplicateConflict(normalized)) {
        return SpecialAttendanceServiceException.duplicateRequest();
      }

      if (_looksLikeRejectReasonValidation(normalized)) {
        return SpecialAttendanceServiceException.rejectReasonRequired();
      }

      if (_looksLikeInvalidReviewTransition(normalized)) {
        return SpecialAttendanceServiceException.invalidReviewTransition();
      }

      if (_looksLikeDeletePendingOnly(normalized)) {
        return SpecialAttendanceServiceException.deletePendingOnly();
      }
    }

    if (_looksLikeDuplicateConflict(genericNormalized)) {
      return SpecialAttendanceServiceException.duplicateRequest();
    }

    if (_looksLikeRejectReasonValidation(genericNormalized)) {
      return SpecialAttendanceServiceException.rejectReasonRequired();
    }

    if (_looksLikeInvalidReviewTransition(genericNormalized)) {
      return SpecialAttendanceServiceException.invalidReviewTransition();
    }

    if (_looksLikeDeletePendingOnly(genericNormalized)) {
      return SpecialAttendanceServiceException.deletePendingOnly();
    }

    return SpecialAttendanceServiceException(
      code: 'special-attendance-review-gateway-failure',
      message: error.toString(),
    );
  }

  bool _looksLikeDuplicateConflict(String normalizedError) {
    return normalizedError.contains('23505') ||
        normalizedError.contains(
          SpecialAttendanceContract.uniqueConstraintName.toLowerCase(),
        ) ||
        (normalizedError.contains('duplicate') &&
            normalizedError.contains('selected_date'));
  }

  bool _looksLikeRejectReasonValidation(String normalizedError) {
    return normalizedError.contains('reject reason') ||
        normalizedError.contains('reject_reason') ||
        normalizedError.contains('alasan penolakan');
  }

  bool _looksLikeInvalidReviewTransition(String normalizedError) {
    return normalizedError.contains('invalid review transition') ||
        normalizedError.contains('review hanya bisa') ||
        (normalizedError.contains('pending') &&
            normalizedError.contains('approved')) ||
        (normalizedError.contains('pending') &&
            normalizedError.contains('rejected'));
  }

  bool _looksLikeDeletePendingOnly(String normalizedError) {
    return normalizedError.contains('hanya pengajuan pending') ||
        normalizedError.contains(
          'delete only allowed for the requester pending',
        ) ||
        (normalizedError.contains('pending') &&
            normalizedError.contains('delete') &&
            normalizedError.contains('requester'));
  }
}
