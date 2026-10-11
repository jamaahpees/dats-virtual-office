import 'package:aplikasiabsensi/models/attendance_payload.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('AttendancePayload', () {
    test('fromJson stays backward compatible with old queue shape', () {
      final payload = AttendancePayload.fromJson({
        'username': 'dummy_user_01',
        'attendance_type': 'masuk',
        'timestamp': '2026-04-07T01:02:03.000Z',
        'latitude': -6.2,
        'longitude': 106.8,
        'address': 'Jakarta',
        'is_mocked': false,
        'face_detected': true,
        'ntp_verified': true,
        'image_path': '/tmp/photo.jpg',
        'profile_name': 'Dummy User',
        'identity_type': 'NIP',
        'identity_number': '1987001',
        'work_location': 'Kantor',
        'snvt': 'SNVT Test',
      });

      final localTimestamp = payload.trustedTimestamp.toLocal();
      final expectedDate =
          '${localTimestamp.year}-${localTimestamp.month.toString().padLeft(2, '0')}-${localTimestamp.day.toString().padLeft(2, '0')}';
      final expectedTime =
          '${localTimestamp.hour.toString().padLeft(2, '0')}:${localTimestamp.minute.toString().padLeft(2, '0')}:${localTimestamp.second.toString().padLeft(2, '0')}';

      expect(payload.attendanceType, 'masuk');
      expect(payload.attendanceDate, expectedDate);
      expect(payload.attendanceTime, expectedTime);
      expect(payload.identityNumber, '1987001');
      expect(payload.imagePath, '/tmp/photo.jpg');
      expect(payload.syncStatus, AttendancePayload.pendingPhotoSyncStatus);
    });

    test('toJson round-trip preserves stable snapshot fields', () {
      final payload = AttendancePayload(
        username: 'dummy_user_01',
        attendanceType: 'monitoring',
        trustedTimestamp: DateTime.parse('2026-04-07T11:22:33.000Z'),
        attendanceDate: '2026-04-07',
        attendanceTime: '11:22:33',
        latitude: -6.2,
        longitude: 106.8,
        address: 'Jakarta',
        isMocked: false,
        faceDetected: true,
        ntpVerified: true,
        imagePath: '/tmp/photo.jpg',
        profileName: 'Dummy User',
        identityType: 'NIP',
        identityNumber: '1987001',
        workLocation: 'Kantor',
        snvt: 'SNVT Test',
        syncStatus: AttendancePayload.pendingPhotoSyncStatus,
      );

      final restored = AttendancePayload.fromJson(payload.toJson());

      expect(restored.attendanceType, 'monitoring');
      expect(restored.attendanceDate, '2026-04-07');
      expect(restored.attendanceTime, '11:22:33');
      expect(restored.identityNumber, '1987001');
      expect(restored.imagePath, '/tmp/photo.jpg');
      expect(restored.syncStatus, AttendancePayload.pendingPhotoSyncStatus);
      expect(restored.toJson()['type'], 'monitoring');
    });

    test('copyWith updates new fields without dropping existing values', () {
      final payload = AttendancePayload(
        username: 'dummy_user_01',
        attendanceType: 'masuk',
        trustedTimestamp: DateTime.parse('2026-04-07T04:05:06.000Z'),
        attendanceDate: '2026-04-07',
        attendanceTime: '04:05:06',
        latitude: -6.2,
        longitude: 106.8,
        address: 'Jakarta',
        isMocked: false,
        faceDetected: true,
        ntpVerified: true,
        imagePath: '/tmp/photo.jpg',
        profileName: 'Dummy User',
        identityType: 'NIP',
        identityNumber: '1987001',
        workLocation: 'Kantor',
        snvt: 'SNVT Test',
        syncStatus: AttendancePayload.pendingPhotoSyncStatus,
      );

      final copied = payload.copyWith(
        attendanceDate: '2026-04-08',
        attendanceTime: '07:08:09',
        syncStatus: 'synced',
      );

      expect(copied.username, payload.username);
      expect(copied.attendanceType, payload.attendanceType);
      expect(copied.attendanceDate, '2026-04-08');
      expect(copied.attendanceTime, '07:08:09');
      expect(copied.syncStatus, 'synced');
      expect(copied.identityNumber, payload.identityNumber);
      expect(copied.imagePath, payload.imagePath);
    });
  });
}
