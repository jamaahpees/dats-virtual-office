import 'package:aplikasiabsensi/models/special_attendance_request.dart';
import 'package:aplikasiabsensi/screens/special_attendance_status_screen.dart';
import 'package:aplikasiabsensi/services/special_attendance_request_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('user status screen shows pending approved and rejected cards', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1600));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefProfileIdentityNumber: '123456',
    });

    final requests = <SpecialAttendanceRequest>[
      _request(
        type: SpecialAttendanceType.izin,
        status: SpecialAttendanceReviewStatus.pending,
        selectedDate: DateTime(2026, 4, 7),
        createdAt: DateTime(2026, 4, 7, 8, 15),
        attendanceTime: '08:15',
        keterangan: 'Ada keperluan keluarga.',
      ),
      _request(
        type: SpecialAttendanceType.sakit,
        status: SpecialAttendanceReviewStatus.approved,
        selectedDate: DateTime(2026, 4, 6),
        createdAt: DateTime(2026, 4, 6, 7, 45),
        attendanceTime: '07:45',
      ),
      _request(
        type: SpecialAttendanceType.cuti,
        status: SpecialAttendanceReviewStatus.rejected,
        selectedDate: DateTime(2026, 4, 5),
        createdAt: DateTime(2026, 4, 5, 9, 30),
        attendanceTime: '09:30',
        rejectReason: 'Kuota cuti belum tersedia.',
      ),
    ];

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceStatusScreen(
          service: _FakeSpecialAttendanceRequestService(requests),
        ),
      ),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    await tester.scrollUntilVisible(find.text('Cuti'), 200);

    expect(find.byType(SpecialAttendanceStatusScreen), findsOneWidget);
    expect(find.text('Riwayat Pengajuan'), findsOneWidget);

    expect(find.text('Izin'), findsOneWidget);
    expect(find.text('Sakit'), findsOneWidget);
    expect(find.text('Cuti'), findsOneWidget);

    expect(find.text('Pending'), findsOneWidget);
    expect(find.text('Approved'), findsOneWidget);
    expect(find.text('Rejected'), findsOneWidget);

    expect(find.text('Ada keperluan keluarga.'), findsOneWidget);
    expect(find.text('Alasan penolakan'), findsOneWidget);
    expect(find.text('Kuota cuti belum tersedia.'), findsOneWidget);
    expect(find.textContaining('Tanggal dipilih:'), findsNWidgets(3));
    expect(find.textContaining('Diajukan:'), findsNWidgets(3));
    expect(find.textContaining('Jam pengajuan:'), findsNWidgets(3));
    expect(find.text('Lihat lampiran'), findsOneWidget);
    expect(find.text('Hapus & ajukan ulang'), findsOneWidget);
  });

  testWidgets('open button appears when attachment is available', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefProfileIdentityNumber: '123456',
    });

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceStatusScreen(
          service: _FakeSpecialAttendanceRequestService([
            _request(
              type: SpecialAttendanceType.izin,
              status: SpecialAttendanceReviewStatus.pending,
              selectedDate: DateTime(2026, 4, 7),
              createdAt: DateTime(2026, 4, 7, 8, 15),
              attendanceTime: '08:15',
              attachmentImagePath: '/tmp/lampiran.jpg',
            ),
          ]),
          openAttachment: (_) async => true,
        ),
      ),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(find.text('Lihat lampiran'), findsOneWidget);
  });

  testWidgets('URL path is preferred when attachmentUrl exists', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefProfileIdentityNumber: '123456',
    });

    final openedUris = <Uri>[];

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceStatusScreen(
          service: _FakeSpecialAttendanceRequestService([
            _request(
              type: SpecialAttendanceType.izin,
              status: SpecialAttendanceReviewStatus.pending,
              selectedDate: DateTime(2026, 4, 7),
              createdAt: DateTime(2026, 4, 7, 8, 15),
              attendanceTime: '08:15',
              attachmentImagePath: '/tmp/local-lampiran.jpg',
              attachmentUrl: 'https://example.com/lampiran.pdf',
            ),
          ]),
          openAttachment: (uri) async {
            openedUris.add(uri);
            return true;
          },
        ),
      ),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    await tester.tap(find.text('Lihat lampiran'));
    await tester.pumpAndSettle();

    expect(openedUris, hasLength(1));
    expect(openedUris.single.toString(), 'https://example.com/lampiran.pdf');
  });

  testWidgets('local file fallback path is used when URL is absent', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefProfileIdentityNumber: '123456',
    });

    final openedUris = <Uri>[];

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceStatusScreen(
          service: _FakeSpecialAttendanceRequestService([
            _request(
              type: SpecialAttendanceType.izin,
              status: SpecialAttendanceReviewStatus.pending,
              selectedDate: DateTime(2026, 4, 7),
              createdAt: DateTime(2026, 4, 7, 8, 15),
              attendanceTime: '08:15',
              attachmentImagePath: '/tmp/local-lampiran.jpg',
              attachmentUrl: null,
            ),
          ]),
          openAttachment: (uri) async {
            openedUris.add(uri);
            return true;
          },
        ),
      ),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    await tester.tap(find.text('Lihat lampiran'));
    await tester.pumpAndSettle();

    expect(openedUris, hasLength(1));
    expect(openedUris.single.scheme, 'file');
    expect(openedUris.single.path, contains('local-lampiran.jpg'));
  });

  testWidgets('shows helpful snackbar when no attachment is available', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({
      kPrefUsername: 'test_user',
      kPrefProfileIdentityNumber: '123456',
    });

    var openCallCount = 0;

    await tester.pumpWidget(
      MaterialApp(
        home: SpecialAttendanceStatusScreen(
          service: _FakeSpecialAttendanceRequestService([
            _request(
              type: SpecialAttendanceType.izin,
              status: SpecialAttendanceReviewStatus.pending,
              selectedDate: DateTime(2026, 4, 7),
              createdAt: DateTime(2026, 4, 7, 8, 15),
              attendanceTime: '08:15',
              attachmentImagePath: '',
              attachmentUrl: null,
            ),
          ]),
          openAttachment: (_) async {
            openCallCount += 1;
            return true;
          },
        ),
      ),
    );

    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    await tester.tap(find.text('Lihat lampiran'));
    await tester.pumpAndSettle();

    expect(openCallCount, 0);
    expect(
      find.text('Lampiran tidak tersedia untuk pengajuan ini.'),
      findsOneWidget,
    );
  });

  testWidgets(
    'delete action only appears for pending requests and removes item after confirmation',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1200, 1600));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      SharedPreferences.setMockInitialValues({
        kPrefUsername: 'test_user',
        kPrefProfileIdentityNumber: '123456',
      });

      final service = _FakeSpecialAttendanceRequestService([
        _request(
          type: SpecialAttendanceType.izin,
          status: SpecialAttendanceReviewStatus.pending,
          selectedDate: DateTime(2026, 4, 7),
          createdAt: DateTime(2026, 4, 7, 8, 15),
          attendanceTime: '08:15',
        ),
        _request(
          type: SpecialAttendanceType.sakit,
          status: SpecialAttendanceReviewStatus.approved,
          selectedDate: DateTime(2026, 4, 6),
          createdAt: DateTime(2026, 4, 6, 7, 45),
          attendanceTime: '07:45',
        ),
      ]);

      await tester.pumpWidget(
        MaterialApp(home: SpecialAttendanceStatusScreen(service: service)),
      );

      await tester.pump();
      await tester.pump(const Duration(milliseconds: 50));

      expect(find.text('Hapus & ajukan ulang'), findsOneWidget);

      await tester.tap(find.text('Hapus & ajukan ulang'));
      await tester.pumpAndSettle();

      expect(find.text('Hapus pengajuan pending?'), findsOneWidget);

      await tester.tap(find.text('Hapus'));
      await tester.pumpAndSettle();

      expect(service.deletedRequests, hasLength(1));
      expect(find.text('Izin'), findsNothing);
      expect(find.text('Sakit'), findsOneWidget);
      expect(
        find.text(
          'Pengajuan pending dihapus. Silakan ajukan ulang dengan lampiran yang sudah diperbaiki.',
        ),
        findsOneWidget,
      );
    },
  );
}

class _FakeSpecialAttendanceRequestService
    extends SpecialAttendanceRequestService {
  _FakeSpecialAttendanceRequestService(this.requests);

  final List<SpecialAttendanceRequest> requests;
  final List<SpecialAttendanceRequest> deletedRequests =
      <SpecialAttendanceRequest>[];

  @override
  Future<List<SpecialAttendanceRequest>> fetchUserRequests({
    String? requesterIdentity,
  }) async {
    return requests;
  }

  @override
  Future<SpecialAttendanceRequest> deletePendingRequest(
    SpecialAttendanceRequest request,
  ) async {
    deletedRequests.add(request);
    requests.removeWhere((item) => item.uniqueKey == request.uniqueKey);
    return request;
  }
}

SpecialAttendanceRequest _request({
  required SpecialAttendanceType type,
  required SpecialAttendanceReviewStatus status,
  required DateTime selectedDate,
  required DateTime createdAt,
  required String attendanceTime,
  String? keterangan,
  String? rejectReason,
  String attachmentImagePath = '/tmp/bukti.jpg',
  String? attachmentUrl,
}) {
  return SpecialAttendanceRequest(
    requesterIdentity: '123456',
    requesterName: 'Test User',
    type: type,
    selectedDate: selectedDate,
    attendanceTime: attendanceTime,
    attachmentImagePath: attachmentImagePath,
    attachmentUrl: attachmentUrl,
    keterangan: keterangan,
    reviewStatus: status,
    rejectReason: rejectReason,
    createdAt: createdAt,
    updatedAt: createdAt,
  );
}
