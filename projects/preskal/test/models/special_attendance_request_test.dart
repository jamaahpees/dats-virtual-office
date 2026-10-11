import 'dart:io';

import 'package:aplikasiabsensi/models/special_attendance_request.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('SpecialAttendanceRequest contract', () {
    test(
      'freezes submit, review, status, route, rpc, and version metadata',
      () {
        final request = SpecialAttendanceRequest(
          requesterIdentity: '1987654321',
          type: SpecialAttendanceType.izin,
          selectedDate: DateTime(2026, 4, 21),
          attendanceTime: '08:15:30',
          keterangan: 'Perlu izin keluarga',
          attachmentImagePath: '/app/special/izin-2026-04-21.jpg',
          createdAt: DateTime(2026, 4, 7, 8, 15, 30),
          updatedAt: DateTime(2026, 4, 7, 8, 15, 30),
        );

        expect(request.reviewStatus, SpecialAttendanceReviewStatus.pending);
        expect(request.attendanceDate, '2026-04-21');
        expect(request.uniqueKey, '1987654321:izin:2026-04-21');

        final json = request.toJson();
        expect(json['type'], 'izin');
        expect(json['selected_date'], '2026-04-21T00:00:00.000');
        expect(json['attendance_date'], '2026-04-21');
        expect(json['attendance_time'], '08:15:30');
        expect(json['keterangan'], 'Perlu izin keluarga');
        expect(
          json['attachment_image_path'],
          '/app/special/izin-2026-04-21.jpg',
        );
        expect(json['review_status'], 'pending');
        expect(json['reject_reason'], isNull);
        expect(json['created_at'], '2026-04-07T08:15:30.000');
        expect(json['updated_at'], '2026-04-07T08:15:30.000');

        expect(
          SpecialAttendanceContract.reviewSourceOfTruth,
          'supabase_special_attendance_requests',
        );
        expect(
          SpecialAttendanceContract.uniqueKeyDefinition,
          '(requester_identity, type, selected_date)',
        );
        expect(
          SpecialAttendanceContract.userSubmissionRoute,
          '/special-attendance-request',
        );
        expect(
          SpecialAttendanceContract.userStatusRoute,
          '/special-attendance-status',
        );
        expect(
          SpecialAttendanceContract.adminReviewRoute,
          '/admin-special-attendance-review',
        );
        expect(
          SpecialAttendanceContract.userListRpc,
          'pn_list_special_attendance_requests',
        );
        expect(
          SpecialAttendanceContract.adminListRpc,
          'pn_admin_list_special_attendance_requests',
        );
        expect(
          SpecialAttendanceContract.adminReviewRpc,
          'pn_admin_review_special_attendance_request',
        );

        final pubspec = File('pubspec.yaml').readAsStringSync();
        expect(pubspec, contains('version: 1.1.2+17'));
      },
    );

    test(
      'round trips Supabase-backed review records and defaults review status to pending',
      () {
        final fromJson = SpecialAttendanceRequest.fromJson({
          'requester_identity': '99887766',
          'type': 'cuti',
          'selected_date': '2026-04-28T00:00:00.000',
          'attendance_time': '09:45:00',
          'keterangan': '  ',
          'attachment_image_path': '/app/special/cuti-2026-04-28.jpg',
          'created_at': '2026-04-07T09:45:00.000',
          'updated_at': '2026-04-07T10:00:00.000',
        });

        expect(fromJson.type, SpecialAttendanceType.cuti);
        expect(fromJson.keterangan, isNull);
        expect(fromJson.reviewStatus, SpecialAttendanceReviewStatus.pending);
        expect(fromJson.attendanceDate, '2026-04-28');
        expect(fromJson.rejectReason, isNull);
      },
    );

    test('enforces reject reason rules', () {
      final rejectedRequest = SpecialAttendanceRequest(
        requesterIdentity: '99887766',
        type: SpecialAttendanceType.sakit,
        selectedDate: DateTime(2026, 4, 29),
        attendanceTime: '10:00:00',
        attachmentImagePath: '/app/special/sakit-2026-04-29.jpg',
        reviewStatus: SpecialAttendanceReviewStatus.rejected,
        rejectReason: '  Lampiran tidak valid  ',
        createdAt: DateTime(2026, 4, 7, 10, 0, 0),
        updatedAt: DateTime(2026, 4, 7, 10, 0, 0),
      );

      expect(rejectedRequest.rejectReason, 'Lampiran tidak valid');

      final approvedRequest = SpecialAttendanceRequest(
        requesterIdentity: '99887766',
        type: SpecialAttendanceType.izin,
        selectedDate: DateTime(2026, 4, 30),
        attendanceTime: '11:00:00',
        attachmentImagePath: '/app/special/izin-2026-04-30.jpg',
        reviewStatus: SpecialAttendanceReviewStatus.approved,
        rejectReason: 'should be discarded',
        createdAt: DateTime(2026, 4, 7, 11, 0, 0),
        updatedAt: DateTime(2026, 4, 7, 11, 0, 0),
      );

      expect(approvedRequest.rejectReason, isNull);

      expect(
        () => SpecialAttendanceRequest(
          requesterIdentity: '99887766',
          type: SpecialAttendanceType.sakit,
          selectedDate: DateTime(2026, 4, 29),
          attendanceTime: '10:00:00',
          attachmentImagePath: '/app/special/sakit-2026-04-29.jpg',
          reviewStatus: SpecialAttendanceReviewStatus.rejected,
          createdAt: DateTime(2026, 4, 7, 10, 0, 0),
          updatedAt: DateTime(2026, 4, 7, 10, 0, 0),
        ),
        throwsArgumentError,
      );
    });

    test('builds duplicate keys and validates active-month windows', () {
      expect(
        SpecialAttendanceDuplicateKey.build(
          requesterIdentity: ' 99887766 ',
          type: SpecialAttendanceType.cuti,
          selectedDate: DateTime(2026, 4, 3, 23, 59),
        ),
        '99887766:cuti:2026-04-03',
      );
      expect(
        SpecialAttendanceRules.isSelectedDateWithinMonth(
          selectedDate: DateTime(2026, 4, 1),
          activeMonth: DateTime(2026, 4, 22),
        ),
        isTrue,
      );
      expect(
        SpecialAttendanceRules.isSelectedDateWithinMonth(
          selectedDate: DateTime(2026, 5, 1),
          activeMonth: DateTime(2026, 4, 22),
        ),
        isFalse,
      );
    });
  });
}
