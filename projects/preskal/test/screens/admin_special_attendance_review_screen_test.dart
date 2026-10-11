import 'package:aplikasiabsensi/models/special_attendance_request.dart';
import 'package:aplikasiabsensi/screens/admin_special_attendance_review_screen.dart';
import 'package:aplikasiabsensi/services/special_attendance_request_service.dart';
import 'package:aplikasiabsensi/services/upload_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('admin opens review screen and approves a pending request', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'admin-reviewer',
      kPrefUserRole: 'admin',
      kPrefAdminSessionToken: 'admin-session-token',
    });

    final pendingRequest = _buildRequest(
      requesterIdentity: '19887766',
      requesterName: 'Sinta Admin',
    );
    final service = _FakeSpecialAttendanceRequestService(
      initialRequests: [pendingRequest],
      updateHandler: (update, currentRequest) {
        return currentRequest.copyWith(
          reviewStatus: SpecialAttendanceReviewStatus.approved,
          rejectReason: null,
          updatedAt: DateTime(2026, 4, 7, 9, 0),
        );
      },
    );

    await tester.pumpWidget(
      MaterialApp(home: AdminSpecialAttendanceReviewScreen(service: service)),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(find.text('Review Pengajuan Khusus'), findsOneWidget);
    expect(find.text('Pending (1)'), findsOneWidget);
    expect(find.text('Sinta Admin (19887766)'), findsOneWidget);

    await tester.tap(
      find.byKey(ValueKey('review-approve-${pendingRequest.uniqueKey}')),
    );
    await tester.pumpAndSettle();

    expect(find.text('Approve pengajuan?'), findsOneWidget);

    await tester.tap(
      find.byKey(ValueKey('approve-confirm-${pendingRequest.uniqueKey}')),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(service.updateCalls, hasLength(1));
    expect(
      service.updateCalls.single.status,
      SpecialAttendanceReviewStatus.approved,
    );
    expect(find.text('Pengajuan berhasil di-approve.'), findsOneWidget);
    expect(
      find.byKey(const ValueKey('admin-review-empty-state')),
      findsOneWidget,
    );

    await tester.tap(
      find.byKey(const ValueKey('admin-review-filter-approved')),
    );
    await tester.pumpAndSettle();

    expect(find.text('Approved'), findsOneWidget);
    expect(find.text('07 Apr 2026 09:00'), findsOneWidget);
    expect(
      find.byKey(ValueKey('review-approve-${pendingRequest.uniqueKey}')),
      findsNothing,
    );
    expect(
      find.text('Request ini sudah direview dan sekarang read-only.'),
      findsOneWidget,
    );
  });

  testWidgets('reject flow blocks empty reason then succeeds and updates UI', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'admin-reviewer',
      kPrefUserRole: 'admin',
      kPrefAdminSessionToken: 'admin-session-token',
    });

    final pendingRequest = _buildRequest(
      requesterIdentity: '44556677',
      requesterName: 'Budi Review',
      type: SpecialAttendanceType.sakit,
    );
    final service = _FakeSpecialAttendanceRequestService(
      initialRequests: [pendingRequest],
      updateHandler: (update, currentRequest) {
        return currentRequest.copyWith(
          reviewStatus: SpecialAttendanceReviewStatus.rejected,
          rejectReason: 'Dokumen pendukung tidak terbaca',
          updatedAt: DateTime(2026, 4, 7, 9, 5),
        );
      },
    );

    await tester.pumpWidget(
      MaterialApp(home: AdminSpecialAttendanceReviewScreen(service: service)),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    await tester.tap(
      find.byKey(ValueKey('review-reject-${pendingRequest.uniqueKey}')),
    );
    await tester.pumpAndSettle();

    await tester.tap(
      find.byKey(ValueKey('reject-submit-${pendingRequest.uniqueKey}')),
    );
    await tester.pump();

    expect(find.text('Alasan penolakan wajib diisi.'), findsOneWidget);
    expect(service.updateCalls, isEmpty);

    await tester.enterText(
      find.byKey(ValueKey('reject-reason-field-${pendingRequest.uniqueKey}')),
      ' Dokumen pendukung tidak terbaca ',
    );
    await tester.tap(
      find.byKey(ValueKey('reject-submit-${pendingRequest.uniqueKey}')),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(service.updateCalls, hasLength(1));
    expect(
      service.updateCalls.single.status,
      SpecialAttendanceReviewStatus.rejected,
    );
    expect(
      service.updateCalls.single.rejectReason,
      'Dokumen pendukung tidak terbaca',
    );
    expect(find.text('Pengajuan berhasil ditolak.'), findsOneWidget);

    await tester.tap(
      find.byKey(const ValueKey('admin-review-filter-rejected')),
    );
    await tester.pumpAndSettle();

    expect(find.text('Rejected'), findsOneWidget);
    expect(
      find.text('Alasan reject: Dokumen pendukung tidak terbaca'),
      findsOneWidget,
    );
    expect(find.text('07 Apr 2026 09:05'), findsOneWidget);
    expect(
      find.byKey(ValueKey('review-reject-${pendingRequest.uniqueKey}')),
      findsNothing,
    );
  });

  testWidgets('admin can open attachment URL when available', (tester) async {
    await tester.binding.setSurfaceSize(const Size(1200, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'admin-reviewer',
      kPrefUserRole: 'admin',
      kPrefAdminSessionToken: 'admin-session-token',
    });

    final request = _buildRequest(
      requesterIdentity: '77889900',
      requesterName: 'Rani Admin',
      attachmentUrl: 'https://drive.example.com/open/rani',
    );
    Uri? openedUri;

    await tester.pumpWidget(
      MaterialApp(
        home: AdminSpecialAttendanceReviewScreen(
          service: _FakeSpecialAttendanceRequestService(
            initialRequests: [request],
            updateHandler: (update, currentRequest) => currentRequest,
          ),
          openAttachmentUrl: (uri) async {
            openedUri = uri;
            return true;
          },
        ),
      ),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(
      find.byKey(ValueKey('review-open-attachment-${request.uniqueKey}')),
      findsOneWidget,
    );

    await tester.tap(
      find.byKey(ValueKey('review-open-attachment-${request.uniqueKey}')),
    );
    await tester.pump();

    expect(openedUri, Uri.parse('https://drive.example.com/open/rani'));
  });

  testWidgets('admin review screen falls back when attachment URL is missing', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 2200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'admin-reviewer',
      kPrefUserRole: 'admin',
      kPrefAdminSessionToken: 'admin-session-token',
    });

    final request = _buildRequest(
      requesterIdentity: '11223344',
      requesterName: 'Tanpa Url',
    );

    await tester.pumpWidget(
      MaterialApp(
        home: AdminSpecialAttendanceReviewScreen(
          service: _FakeSpecialAttendanceRequestService(
            initialRequests: [request],
            updateHandler: (update, currentRequest) => currentRequest,
          ),
        ),
      ),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(
      find.byKey(ValueKey('review-open-attachment-${request.uniqueKey}')),
      findsNothing,
    );
  });
}

SpecialAttendanceRequest _buildRequest({
  required String requesterIdentity,
  String? requesterName,
  SpecialAttendanceType type = SpecialAttendanceType.izin,
  String? attachmentUrl,
}) {
  return SpecialAttendanceRequest(
    requesterIdentity: requesterIdentity,
    requesterName: requesterName,
    type: type,
    selectedDate: DateTime(2026, 4, 21),
    attendanceTime: '08:15:30',
    keterangan: 'Perlu penyesuaian jadwal keluarga',
    attachmentImagePath: 'C:/special/request-${type.value}.png',
    attachmentUrl: attachmentUrl,
    createdAt: DateTime(2026, 4, 7, 8, 15),
    updatedAt: DateTime(2026, 4, 7, 8, 15),
  );
}

class _FakeSpecialAttendanceRequestService
    extends SpecialAttendanceRequestService {
  _FakeSpecialAttendanceRequestService({
    required List<SpecialAttendanceRequest> initialRequests,
    required this.updateHandler,
  }) : _requests = [...initialRequests],
       super(
         submissionGateway: _UnusedSubmissionGateway(),
         reviewGateway: _UnusedReviewGateway(),
       );

  final List<SpecialAttendanceRequest> _requests;
  final SpecialAttendanceRequest Function(
    SpecialAttendanceReviewUpdate update,
    SpecialAttendanceRequest currentRequest,
  )
  updateHandler;
  final List<SpecialAttendanceReviewUpdate> updateCalls =
      <SpecialAttendanceReviewUpdate>[];

  @override
  Future<List<SpecialAttendanceRequest>> fetchAdminRequests() async {
    return List<SpecialAttendanceRequest>.from(_requests);
  }

  @override
  Future<SpecialAttendanceRequest> updateAdminReview(
    SpecialAttendanceReviewUpdate update,
  ) async {
    updateCalls.add(update);
    final index = _requests.indexWhere(
      (request) => request.uniqueKey == update.duplicateKey,
    );
    final current = _requests[index];
    final updated = updateHandler(update, current);
    _requests[index] = updated;
    return updated;
  }
}

class _UnusedSubmissionGateway implements SpecialAttendanceSubmissionGateway {
  @override
  Future<UploadResult> submitRequest(SpecialAttendanceRequest request) {
    throw UnimplementedError();
  }
}

class _UnusedReviewGateway implements SpecialAttendanceReviewGateway {
  @override
  Future<SpecialAttendanceRequest> createPendingRequest({
    required SpecialAttendanceRequest request,
  }) {
    throw UnimplementedError();
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchAdminRequests({
    required String adminSessionToken,
  }) {
    throw UnimplementedError();
  }

  @override
  Future<List<SpecialAttendanceRequest>> fetchUserRequests({
    required String requesterIdentity,
  }) {
    throw UnimplementedError();
  }

  @override
  Future<SpecialAttendanceRequest> deletePendingRequest({
    required String requesterIdentity,
    required SpecialAttendanceType type,
    required DateTime selectedDate,
  }) {
    throw UnimplementedError();
  }

  @override
  Future<SpecialAttendanceRequest> updateReview({
    required String adminSessionToken,
    required SpecialAttendanceReviewUpdate update,
  }) {
    throw UnimplementedError();
  }
}
