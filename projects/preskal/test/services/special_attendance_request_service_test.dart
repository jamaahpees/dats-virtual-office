import 'dart:io';

import 'package:aplikasiabsensi/models/special_attendance_request.dart';
import 'package:aplikasiabsensi/services/special_attendance_request_service.dart';
import 'package:aplikasiabsensi/services/upload_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:http/http.dart' as http;

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('SpecialAttendanceRequestService', () {
    test(
      'persistSubmittedRequest stores first request as pending and blocks duplicates deterministically',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'fallback-user',
          kPrefProfileIdentityNumber: '19887766',
        });
        final reviewGateway = _InMemoryPersistenceReviewGateway();
        final service = SpecialAttendanceRequestService(
          submissionGateway: _FakeSubmissionGateway.unused(),
          reviewGateway: reviewGateway,
        );

        final firstResult = await service.persistSubmittedRequest(
          _buildRequest(
            requesterIdentity: '',
            attachmentUrl: 'https://drive.example.com/open/first',
          ),
        );

        expect(firstResult.requesterIdentity, '19887766');
        expect(firstResult.reviewStatus, SpecialAttendanceReviewStatus.pending);
        expect(firstResult.rejectReason, isNull);
        expect(
          firstResult.attachmentUrl,
          'https://drive.example.com/open/first',
        );

        await expectLater(
          () => service.persistSubmittedRequest(
            _buildRequest(requesterIdentity: '19887766'),
          ),
          throwsA(
            isA<SpecialAttendanceServiceException>()
                .having((error) => error.code, 'code', 'duplicate-request')
                .having(
                  (error) => error.message,
                  'message',
                  SpecialAttendanceContract.duplicateConflictMessage,
                ),
          ),
        );
      },
    );

    test('submitRequest only uses submission gateway seam', () async {
      SharedPreferences.setMockInitialValues({});
      final submissionGateway = _FakeSubmissionGateway(
        result: const UploadResult(
          success: true,
          message: 'submitted',
          outcome: UploadOutcome.success,
        ),
      );
      final reviewGateway = _FakeReviewGateway();
      final service = SpecialAttendanceRequestService(
        submissionGateway: submissionGateway,
        reviewGateway: reviewGateway,
      );
      final request = _buildRequest();

      final result = await service.submitRequest(request);

      expect(result.success, isTrue);
      expect(submissionGateway.submittedRequests, [request]);
      expect(reviewGateway.fetchUserRequesterIdentities, isEmpty);
      expect(reviewGateway.fetchAdminCreds, isEmpty);
      expect(reviewGateway.reviewUpdates, isEmpty);
    });

    test(
      'submitRequest uses default webhook gateway when none is injected',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'pegawai01',
          kPrefProfileIdentityNumber: '19887766',
          kPrefProfileIdentityType: 'NIP',
          kPrefProfileName: 'Pegawai Satu',
        });
        late http.MultipartRequest sentRequest;
        final tempDir = await Directory.systemTemp.createTemp(
          'special_attendance_request_service_test',
        );
        addTearDown(() => tempDir.delete(recursive: true));
        final imageFile = File(
          '${tempDir.path}${Platform.pathSeparator}request.jpg',
        );
        await imageFile.writeAsBytes(<int>[1, 9, 8, 8, 7, 7, 6, 6]);

        final uploadService = UploadService(
          httpClient: _FakeMultipartClient((request) async {
            sentRequest = request as http.MultipartRequest;
            return http.StreamedResponse(Stream.value(const <int>[123]), 201);
          }),
        );
        final service = SpecialAttendanceRequestService(
          uploadService: uploadService,
          reviewGateway: _FakeReviewGateway(),
        );

        final result = await service.submitRequest(
          _buildRequest(
            requesterIdentity: '',
            attachmentImagePath: imageFile.path,
          ),
        );

        expect(result.success, isTrue);
        expect(sentRequest.url.toString(), kWebhookUrl);
        expect(sentRequest.fields['requester_identity'], '19887766');
        expect(sentRequest.fields['identity_number'], '19887766');
        expect(sentRequest.fields['requester_name'], 'Pegawai Satu');
        expect(sentRequest.fields['username'], 'pegawai01');
        expect(sentRequest.fields['identity_type'], 'NIP');
        expect(sentRequest.files.single.field, 'file');
        expect(
          sentRequest.files.single.filename,
          'IZIN_pegawai01_Pegawai_Satu_20260421_iz21.jpg',
        );
      },
    );

    test(
      'submitRequest includes end_date field for multi-day requests',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'pegawai02',
          kPrefProfileIdentityNumber: '20012345',
          kPrefProfileIdentityType: 'NIP',
          kPrefProfileName: 'Pegawai Dua',
        });
        late http.MultipartRequest sentRequest;
        final tempDir = await Directory.systemTemp.createTemp(
          'special_attendance_multiday_test',
        );
        addTearDown(() => tempDir.delete(recursive: true));
        final imageFile = File(
          '${tempDir.path}${Platform.pathSeparator}multiday.jpg',
        );
        await imageFile.writeAsBytes(<int>[1, 2, 3, 4, 5, 6, 7, 8]);

        final uploadService = UploadService(
          httpClient: _FakeMultipartClient((request) async {
            sentRequest = request as http.MultipartRequest;
            return http.StreamedResponse(Stream.value(const <int>[123]), 201);
          }),
        );
        final service = SpecialAttendanceRequestService(
          uploadService: uploadService,
          reviewGateway: _FakeReviewGateway(),
        );

        final multiDayRequest = _buildRequest(
          requesterIdentity: '',
          attachmentImagePath: imageFile.path,
          selectedDate: DateTime(2026, 4, 10),
        ).copyWith(endDate: DateTime(2026, 4, 15));

        final result = await service.submitRequest(multiDayRequest);

        expect(result.success, isTrue);
        expect(sentRequest.fields['end_date'], '2026-04-15', reason: 'end_date field must be included for multi-day requests');
        expect(sentRequest.fields['attendance_date'], '2026-04-10', reason: 'attendance_date should be the start date');
      },
    );

    test(
      'submitRequest omits end_date field for single-day requests',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'pegawai03',
          kPrefProfileIdentityNumber: '30012345',
          kPrefProfileIdentityType: 'NIP',
          kPrefProfileName: 'Pegawai Tiga',
        });
        late http.MultipartRequest sentRequest;
        final tempDir = await Directory.systemTemp.createTemp(
          'special_attendance_singleday_test',
        );
        addTearDown(() => tempDir.delete(recursive: true));
        final imageFile = File(
          '${tempDir.path}${Platform.pathSeparator}singleday.jpg',
        );
        await imageFile.writeAsBytes(<int>[9, 8, 7, 6, 5, 4, 3, 2]);

        final uploadService = UploadService(
          httpClient: _FakeMultipartClient((request) async {
            sentRequest = request as http.MultipartRequest;
            return http.StreamedResponse(Stream.value(const <int>[123]), 201);
          }),
        );
        final service = SpecialAttendanceRequestService(
          uploadService: uploadService,
          reviewGateway: _FakeReviewGateway(),
        );

        final singleDayRequest = _buildRequest(
          requesterIdentity: '',
          attachmentImagePath: imageFile.path,
          selectedDate: DateTime(2026, 4, 12),
        );

        final result = await service.submitRequest(singleDayRequest);

        expect(result.success, isTrue);
        expect(sentRequest.fields.containsKey('end_date'), isFalse, reason: 'end_date field should NOT be included for single-day requests');
        expect(sentRequest.fields['attendance_date'], '2026-04-12');
      },
    );

    test(
      'fetchUserRequests resolves requester identity from shared preferences',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'fallback-user',
          kPrefProfileIdentityNumber: '19887766',
        });
        final reviewGateway = _FakeReviewGateway(
          userRequests: [_buildRequest(requesterIdentity: '19887766')],
        );
        final service = SpecialAttendanceRequestService(
          submissionGateway: _FakeSubmissionGateway.unused(),
          reviewGateway: reviewGateway,
        );

        final result = await service.fetchUserRequests();

        expect(result, hasLength(1));
        expect(reviewGateway.fetchUserRequesterIdentities, ['19887766']);
        expect(reviewGateway.fetchAdminCreds, isEmpty);
        expect(reviewGateway.reviewUpdates, isEmpty);
      },
    );

    test(
      'deletePendingRequest resolves requester identity from shared preferences and uses delete gateway seam',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'fallback-user',
          kPrefProfileIdentityNumber: '19887766',
        });
        final reviewGateway = _FakeReviewGateway(
          deletedRequest: _buildRequest(requesterIdentity: '19887766'),
        );
        final service = SpecialAttendanceRequestService(
          submissionGateway: _FakeSubmissionGateway.unused(),
          reviewGateway: reviewGateway,
        );

        final result = await service.deletePendingRequest(_buildRequest());

        expect(result.requesterIdentity, '19887766');
        expect(reviewGateway.deletedRequests, hasLength(1));
        expect(
          reviewGateway.deletedRequests.single.requesterIdentity,
          '19887766',
        );
        expect(
          reviewGateway.deletedRequests.single.type,
          SpecialAttendanceType.izin,
        );
        expect(
          SpecialAttendanceRequest.formatAttendanceDate(
            reviewGateway.deletedRequests.single.selectedDate,
          ),
          '2026-04-21',
        );
      },
    );

    test(
      'fetchAdminRequests only uses review gateway with stored admin credentials',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'admin01',
          kPrefUserRole: 'admin',
          kPrefAdminSessionToken: 'admin-session-token-01',
        });
        final reviewGateway = _FakeReviewGateway(
          adminRequests: [_buildRequest(requesterIdentity: '445566')],
        );
        final service = SpecialAttendanceRequestService(
          submissionGateway: _FakeSubmissionGateway.unused(),
          reviewGateway: reviewGateway,
        );

        final result = await service.fetchAdminRequests();

        expect(result, hasLength(1));
        expect(reviewGateway.fetchAdminCreds, [
          'admin-session-token-01',
        ]);
        expect(reviewGateway.fetchUserRequesterIdentities, isEmpty);
        expect(reviewGateway.reviewUpdates, isEmpty);
      },
    );

    test(
      'supabase review gateway maps duplicate conflicts deterministically',
      () async {
        final gateway = SupabaseSpecialAttendanceReviewGateway(
          rpcInvoker: (functionName, {params}) async {
            throw Exception(
              '23505 duplicate key value violates unique constraint "special_attendance_requests_requester_identity_type_selected_date_key"',
            );
          },
        );

        await expectLater(
          () => gateway.createPendingRequest(request: _buildRequest()),
          throwsA(
            isA<SpecialAttendanceServiceException>()
                .having((error) => error.code, 'code', 'duplicate-request')
                .having(
                  (error) => error.message,
                  'message',
                  SpecialAttendanceContract.duplicateConflictMessage,
                ),
          ),
        );
      },
    );

    test(
      'supabase review gateway sends attachmentUrl when backend supports it',
      () async {
        late Map<String, dynamic>? capturedParams;
        final gateway = SupabaseSpecialAttendanceReviewGateway(
          rpcInvoker: (functionName, {params}) async {
            capturedParams = params;
            return _buildRequest(
              attachmentUrl: 'https://drive.example.com/open/123',
            ).toJson();
          },
        );

        final result = await gateway.createPendingRequest(
          request: _buildRequest(
            attachmentUrl: 'https://drive.example.com/open/123',
          ),
        );

        expect(
          capturedParams?['p_attachment_url'],
          'https://drive.example.com/open/123',
        );
        expect(result.attachmentUrl, 'https://drive.example.com/open/123');
      },
    );

    test(
      'supabase review gateway deletes only pending requester-owned records deterministically',
      () async {
        late String capturedFunctionName;
        late Map<String, dynamic>? capturedParams;
        final gateway = SupabaseSpecialAttendanceReviewGateway(
          rpcInvoker: (functionName, {params}) async {
            capturedFunctionName = functionName;
            capturedParams = params;
            return _buildRequest(requesterIdentity: 'USR-TEST-001').toJson();
          },
        );

        final result = await gateway.deletePendingRequest(
          requesterIdentity: 'USR-TEST-001',
          type: SpecialAttendanceType.izin,
          selectedDate: DateTime(2026, 4, 21),
        );

        expect(capturedFunctionName, SpecialAttendanceContract.userDeleteRpc);
        expect(capturedParams?['p_requester_identity'], 'USR-TEST-001');
        expect(capturedParams?['p_type'], 'izin');
        expect(capturedParams?['p_selected_date'], '2026-04-21');
        expect(result.requesterIdentity, 'USR-TEST-001');
      },
    );

    test(
      'supabase review gateway maps non-pending delete failures deterministically',
      () async {
        final gateway = SupabaseSpecialAttendanceReviewGateway(
          rpcInvoker: (functionName, {params}) async {
            throw Exception(
              'Delete only allowed for the requester pending special attendance request.',
            );
          },
        );

        await expectLater(
          () => gateway.deletePendingRequest(
            requesterIdentity: 'USR-TEST-001',
            type: SpecialAttendanceType.izin,
            selectedDate: DateTime(2026, 4, 21),
          ),
          throwsA(
            isA<SpecialAttendanceServiceException>()
                .having((error) => error.code, 'code', 'delete-pending-only')
                .having(
                  (error) => error.message,
                  'message',
                  SpecialAttendanceContract.deletePendingOnlyMessage,
                ),
          ),
        );
      },
    );

    test(
      'supabase review gateway retries without attachmentUrl and preserves it locally when backend is not ready',
      () async {
        final paramsHistory = <Map<String, dynamic>?>[];
        final gateway = SupabaseSpecialAttendanceReviewGateway(
          rpcInvoker: (functionName, {params}) async {
            paramsHistory.add(
              params == null ? null : Map<String, dynamic>.from(params),
            );
            if (params?['p_attachment_url'] != null) {
              throw Exception(
                'function pn_create_special_attendance_request has no parameter named p_attachment_url',
              );
            }

            return _buildRequest().toJson();
          },
        );

        final result = await gateway.createPendingRequest(
          request: _buildRequest(
            attachmentUrl: 'https://drive.example.com/open/fallback',
          ),
        );

        expect(paramsHistory, hasLength(2));
        expect(
          paramsHistory.first?['p_attachment_url'],
          'https://drive.example.com/open/fallback',
        );
        expect(paramsHistory.last?.containsKey('p_attachment_url'), isFalse);
        expect(result.attachmentUrl, 'https://drive.example.com/open/fallback');
      },
    );

    test(
      'updateAdminReview isolates review-state update from submission seam',
      () async {
        SharedPreferences.setMockInitialValues({
          kPrefUsername: 'admin02',
          kPrefUserRole: 'admin',
          kPrefAdminSessionToken: 'admin-session-token-02',
        });
        final reviewGateway = _FakeReviewGateway(
          updatedRequest: _buildRequest(
            requesterIdentity: '778899',
            type: SpecialAttendanceType.sakit,
            selectedDate: DateTime(2026, 4, 24),
            reviewStatus: SpecialAttendanceReviewStatus.rejected,
            rejectReason: 'Tanggal tidak valid',
          ),
        );
        final submissionGateway = _FakeSubmissionGateway.unused();
        final service = SpecialAttendanceRequestService(
          submissionGateway: submissionGateway,
          reviewGateway: reviewGateway,
        );
        final update = SpecialAttendanceReviewUpdate(
          requesterIdentity: '778899',
          type: SpecialAttendanceType.sakit,
          selectedDate: DateTime(2026, 4, 24),
          status: SpecialAttendanceReviewStatus.rejected,
          rejectReason: ' Tanggal tidak valid ',
        );

        final result = await service.updateAdminReview(update);

        expect(result.reviewStatus, SpecialAttendanceReviewStatus.rejected);
        expect(result.rejectReason, 'Tanggal tidak valid');
        expect(update.duplicateKey, '778899:sakit:2026-04-24');
        expect(submissionGateway.submittedRequests, isEmpty);
        expect(reviewGateway.reviewUpdates, hasLength(1));
        expect(
          reviewGateway.reviewUpdates.single.adminSessionToken,
          'admin-session-token-02',
        );
        expect(
          reviewGateway.reviewUpdates.single.update.rejectReason,
          'Tanggal tidak valid',
        );
      },
    );

    test('updateAdminReview approves pending requests', () async {
      SharedPreferences.setMockInitialValues({
        kPrefUsername: 'admin03',
        kPrefUserRole: 'admin',
        kPrefAdminSessionToken: 'admin-session-token-03',
      });
      final reviewGateway = _InMemoryPersistenceReviewGateway()
        ..seed(_buildRequest(requesterIdentity: '991122'));
      final service = SpecialAttendanceRequestService(
        submissionGateway: _FakeSubmissionGateway.unused(),
        reviewGateway: reviewGateway,
      );

      final result = await service.updateAdminReview(
        SpecialAttendanceReviewUpdate(
          requesterIdentity: '991122',
          type: SpecialAttendanceType.izin,
          selectedDate: DateTime(2026, 4, 21),
          status: SpecialAttendanceReviewStatus.approved,
        ),
      );

      expect(result.reviewStatus, SpecialAttendanceReviewStatus.approved);
      expect(result.rejectReason, isNull);
    });

    test('updateAdminReview rejects pending requests with a reason', () async {
      SharedPreferences.setMockInitialValues({
        kPrefUsername: 'admin04',
        kPrefUserRole: 'admin',
        kPrefAdminSessionToken: 'admin-session-token-04',
      });
      final reviewGateway = _InMemoryPersistenceReviewGateway()
        ..seed(_buildRequest(requesterIdentity: '331144'));
      final service = SpecialAttendanceRequestService(
        submissionGateway: _FakeSubmissionGateway.unused(),
        reviewGateway: reviewGateway,
      );

      final result = await service.updateAdminReview(
        SpecialAttendanceReviewUpdate(
          requesterIdentity: '331144',
          type: SpecialAttendanceType.izin,
          selectedDate: DateTime(2026, 4, 21),
          status: SpecialAttendanceReviewStatus.rejected,
          rejectReason: 'Dokumen pendukung tidak lengkap',
        ),
      );

      expect(result.reviewStatus, SpecialAttendanceReviewStatus.rejected);
      expect(result.rejectReason, 'Dokumen pendukung tidak lengkap');
    });

    test('reject without reason fails validation', () {
      expect(
        () => SpecialAttendanceReviewUpdate(
          requesterIdentity: '331144',
          type: SpecialAttendanceType.izin,
          selectedDate: DateTime(2026, 4, 21),
          status: SpecialAttendanceReviewStatus.rejected,
          rejectReason: '   ',
        ),
        throwsA(
          isA<ArgumentError>().having(
            (error) => error.message,
            'message',
            'Reject reason is required when review status is rejected.',
          ),
        ),
      );
    });
  });
}

SpecialAttendanceRequest _buildRequest({
  String requesterIdentity = '1234567890',
  SpecialAttendanceType type = SpecialAttendanceType.izin,
  DateTime? selectedDate,
  String attachmentImagePath = '/app/special/request.jpg',
  String? attachmentUrl,
  SpecialAttendanceReviewStatus reviewStatus =
      SpecialAttendanceReviewStatus.pending,
  String? rejectReason,
}) {
  return SpecialAttendanceRequest(
    requesterIdentity: requesterIdentity,
    type: type,
    selectedDate: selectedDate ?? DateTime(2026, 4, 21),
    attendanceTime: '08:15:30',
    keterangan: 'Perlu izin keluarga',
    attachmentImagePath: attachmentImagePath,
    attachmentUrl: attachmentUrl,
    reviewStatus: reviewStatus,
    rejectReason: rejectReason,
    createdAt: DateTime(2026, 4, 7, 8, 15, 30),
    updatedAt: DateTime(2026, 4, 7, 8, 15, 30),
  );
}

class _FakeSubmissionGateway implements SpecialAttendanceSubmissionGateway {
  _FakeSubmissionGateway({required this.result});

  _FakeSubmissionGateway.unused()
    : result = const UploadResult(
        success: false,
        message: 'unused',
        outcome: UploadOutcome.nonRetryableFailure,
      );

  final UploadResult result;
  final List<SpecialAttendanceRequest> submittedRequests =
      <SpecialAttendanceRequest>[];

  @override
  Future<UploadResult> submitRequest(SpecialAttendanceRequest request) async {
    submittedRequests.add(request);
    return result;
  }
}

class _FakeMultipartClient extends http.BaseClient {
  _FakeMultipartClient(this._handler);

  final Future<http.StreamedResponse> Function(http.BaseRequest request)
  _handler;

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) {
    return _handler(request);
  }
}

class _FakeReviewGateway implements SpecialAttendanceReviewGateway {
  _FakeReviewGateway({
    this.userRequests = const <SpecialAttendanceRequest>[],
    this.adminRequests = const <SpecialAttendanceRequest>[],
    SpecialAttendanceRequest? deletedRequest,
    SpecialAttendanceRequest? updatedRequest,
  }) : deletedRequest = deletedRequest ?? _buildRequest(),
       updatedRequest = updatedRequest ?? _buildRequest();

  final List<SpecialAttendanceRequest> userRequests;
  final List<SpecialAttendanceRequest> adminRequests;
  final SpecialAttendanceRequest deletedRequest;
  final SpecialAttendanceRequest updatedRequest;
  final List<String> fetchUserRequesterIdentities = <String>[];
  final List<String> fetchAdminCreds = <String>[];
  final List<({String adminSessionToken, SpecialAttendanceReviewUpdate update})>
  reviewUpdates = [];
  final List<
    ({
      String requesterIdentity,
      SpecialAttendanceType type,
      DateTime selectedDate,
    })
  >
  deletedRequests = [];

  @override
  Future<SpecialAttendanceRequest> createPendingRequest({
    required SpecialAttendanceRequest request,
  }) async {
    return request;
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchUserRequests({
    required String requesterIdentity,
  }) async {
    fetchUserRequesterIdentities.add(requesterIdentity);
    return userRequests;
  }

  @override
  Future<SpecialAttendanceRequest> deletePendingRequest({
    required String requesterIdentity,
    required SpecialAttendanceType type,
    required DateTime selectedDate,
  }) async {
    deletedRequests.add((
      requesterIdentity: requesterIdentity,
      type: type,
      selectedDate: selectedDate,
    ));
    return deletedRequest;
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchAdminRequests({
    required String adminSessionToken,
  }) async {
    fetchAdminCreds.add(adminSessionToken);
    return adminRequests;
  }

  @override
  Future<SpecialAttendanceRequest> updateReview({
    required String adminSessionToken,
    required SpecialAttendanceReviewUpdate update,
  }) async {
    reviewUpdates.add((
      adminSessionToken: adminSessionToken,
      update: update,
    ));
    return updatedRequest;
  }
}

class _InMemoryPersistenceReviewGateway
    implements SpecialAttendanceReviewGateway {
  final Map<String, SpecialAttendanceRequest> _requestsByKey =
      <String, SpecialAttendanceRequest>{};

  void seed(SpecialAttendanceRequest request) {
    _requestsByKey[request.uniqueKey] = request;
  }

  @override
  Future<SpecialAttendanceRequest> createPendingRequest({
    required SpecialAttendanceRequest request,
  }) async {
    final normalizedRequest = request.copyWith(
      reviewStatus: SpecialAttendanceReviewStatus.pending,
      rejectReason: null,
    );
    final duplicateKey = normalizedRequest.uniqueKey;
    if (_requestsByKey.containsKey(duplicateKey)) {
      throw SpecialAttendanceServiceException.duplicateRequest();
    }

    _requestsByKey[duplicateKey] = normalizedRequest;
    return normalizedRequest;
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchUserRequests({
    required String requesterIdentity,
  }) async {
    return _requestsByKey.values
        .where((request) => request.requesterIdentity == requesterIdentity)
        .toList();
  }

  @override
  Future<SpecialAttendanceRequest> deletePendingRequest({
    required String requesterIdentity,
    required SpecialAttendanceType type,
    required DateTime selectedDate,
  }) async {
    final duplicateKey = SpecialAttendanceDuplicateKey.build(
      requesterIdentity: requesterIdentity,
      type: type,
      selectedDate: selectedDate,
    );
    final existing = _requestsByKey[duplicateKey];
    if (existing == null ||
        existing.reviewStatus != SpecialAttendanceReviewStatus.pending) {
      throw SpecialAttendanceServiceException.deletePendingOnly();
    }

    _requestsByKey.remove(duplicateKey);
    return existing;
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchAdminRequests({
    required String adminSessionToken,
  }) async {
    return _requestsByKey.values.toList();
  }

  @override
  Future<SpecialAttendanceRequest> updateReview({
    required String adminSessionToken,
    required SpecialAttendanceReviewUpdate update,
  }) async {
    final existing = _requestsByKey[update.duplicateKey];
    if (existing == null) {
      throw const SpecialAttendanceServiceException(
        code: 'not-found',
        message: 'Request not found.',
      );
    }

    if (existing.reviewStatus != SpecialAttendanceReviewStatus.pending) {
      throw SpecialAttendanceServiceException.invalidReviewTransition();
    }

    final updated = existing.copyWith(
      reviewStatus: update.status,
      rejectReason: update.rejectReason,
      updatedAt: existing.updatedAt.add(const Duration(minutes: 5)),
    );
    _requestsByKey[update.duplicateKey] = updated;
    return updated;
  }
}
