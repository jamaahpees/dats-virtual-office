import 'dart:convert';
import 'dart:io';

import 'package:aplikasiabsensi/models/attendance_payload.dart';
import 'package:aplikasiabsensi/services/offline_sync_service.dart';
import 'package:aplikasiabsensi/services/upload_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('OfflineSyncService.syncPending', () {
    test('replays exact queued identifiers in FIFO order', () async {
      final tempDir = await Directory.systemTemp.createTemp(
        'offline_sync_service_test',
      );
      addTearDown(() => tempDir.delete(recursive: true));

      final newerFile = File(
        '${tempDir.path}${Platform.pathSeparator}newer.jpg',
      );
      final olderFile = File(
        '${tempDir.path}${Platform.pathSeparator}older.jpg',
      );
      await newerFile.writeAsBytes(<int>[1, 2, 3]);
      await olderFile.writeAsBytes(<int>[4, 5, 6]);

      final olderPayload = _buildPayload(
        trustedTimestamp: DateTime.parse('2026-04-07T08:15:30Z'),
        attendanceDate: '2026-04-07',
        attendanceTime: '15:15:30',
        attendanceType: 'monitoring',
        identityNumber: 'OLD-001',
        imagePath: olderFile.path,
      );
      final newerPayload = _buildPayload(
        trustedTimestamp: DateTime.parse('2026-04-07T09:15:30Z'),
        attendanceDate: '2026-04-07',
        attendanceTime: '16:15:30',
        attendanceType: 'pulang',
        identityNumber: 'NEW-002',
        imagePath: newerFile.path,
      );

      SharedPreferences.setMockInitialValues({
        kPrefPendingAttendanceQueue: _encodeQueue([newerPayload, olderPayload]),
      });

      final uploadService = _RecordingUploadService(
        const UploadResult(
          success: true,
          message: 'ok',
          outcome: UploadOutcome.success,
        ),
      );
      final service = OfflineSyncService(uploadService: uploadService);

      final result = await service.syncPending();

      expect(result.total, 2);
      expect(result.processed, 2);
      expect(result.success, 2);
      expect(result.failed, 0);
      expect(result.missingData, 0);
      expect(uploadService.recordedPayloads, hasLength(2));
      expect(
        uploadService.recordedPayloads
            .map((item) => item.identityNumber)
            .toList(),
        ['OLD-001', 'NEW-002'],
      );

      final firstUpload = uploadService.recordedPayloads.first;
      expect(firstUpload.identityNumber, olderPayload.identityNumber);
      expect(firstUpload.attendanceDate, olderPayload.attendanceDate);
      expect(firstUpload.attendanceTime, olderPayload.attendanceTime);
      expect(firstUpload.attendanceType, olderPayload.attendanceType);
      expect(firstUpload.imagePath, olderPayload.imagePath);

      final savedQueue = await service.getQueue();
      expect(savedQueue, isEmpty);
    });

    test('successful sync removes queue item', () async {
      final tempDir = await Directory.systemTemp.createTemp(
        'offline_sync_service_test',
      );
      addTearDown(() => tempDir.delete(recursive: true));

      final imageFile = File(
        '${tempDir.path}${Platform.pathSeparator}photo.jpg',
      );
      await imageFile.writeAsBytes(<int>[1, 2, 3]);

      final queuedItem = _buildPayload(imagePath: imageFile.path);
      SharedPreferences.setMockInitialValues({
        kPrefPendingAttendanceQueue: _encodeQueue([queuedItem]),
      });

      final service = OfflineSyncService(
        uploadService: _RecordingUploadService(
          const UploadResult(
            success: true,
            message: 'ok',
            outcome: UploadOutcome.success,
          ),
        ),
      );

      final result = await service.syncPending();

      expect(result.success, 1);
      expect(result.failed, 0);
      expect(await service.getQueue(), isEmpty);
    });

    test('retryable upload failure keeps queue item', () async {
      final tempDir = await Directory.systemTemp.createTemp(
        'offline_sync_service_test',
      );
      addTearDown(() => tempDir.delete(recursive: true));

      final imageFile = File(
        '${tempDir.path}${Platform.pathSeparator}photo.jpg',
      );
      await imageFile.writeAsBytes(<int>[1, 2, 3]);

      final queuedItem = _buildPayload(imagePath: imageFile.path);
      SharedPreferences.setMockInitialValues({
        kPrefPendingAttendanceQueue: _encodeQueue([queuedItem]),
      });

      final service = OfflineSyncService(
        uploadService: _RecordingUploadService(
          const UploadResult(
            success: false,
            message: 'offline',
            outcome: UploadOutcome.retryableNetworkFailure,
          ),
        ),
      );

      final result = await service.syncPending();

      expect(result.success, 0);
      expect(result.failed, 1);
      final savedQueue = await service.getQueue();
      expect(savedQueue, hasLength(1));
      expect(savedQueue.single.identityNumber, queuedItem.identityNumber);
      expect(savedQueue.single.attendanceDate, queuedItem.attendanceDate);
      expect(savedQueue.single.attendanceTime, queuedItem.attendanceTime);
      expect(savedQueue.single.attendanceType, queuedItem.attendanceType);
      expect(savedQueue.single.imagePath, queuedItem.imagePath);
    });

    test(
      'non-retryable upload failure is removed and not replayed again',
      () async {
        final tempDir = await Directory.systemTemp.createTemp(
          'offline_sync_service_test',
        );
        addTearDown(() => tempDir.delete(recursive: true));

        final imageFile = File(
          '${tempDir.path}${Platform.pathSeparator}photo.jpg',
        );
        await imageFile.writeAsBytes(<int>[1, 2, 3]);

        final queuedItem = _buildPayload(imagePath: imageFile.path);
        SharedPreferences.setMockInitialValues({
          kPrefPendingAttendanceQueue: _encodeQueue([queuedItem]),
        });

        final uploadService = _RecordingUploadService(
          const UploadResult(
            success: false,
            message: 'request rejected',
            outcome: UploadOutcome.nonRetryableFailure,
          ),
        );
        final service = OfflineSyncService(uploadService: uploadService);

        final firstResult = await service.syncPending();
        final secondResult = await service.syncPending();

        expect(firstResult.success, 0);
        expect(firstResult.failed, 1);
        expect(firstResult.missingData, 0);
        expect(uploadService.recordedPayloads, hasLength(1));
        expect(await service.getQueue(), isEmpty);
        expect(secondResult.total, 0);
        expect(secondResult.processed, 0);
        expect(uploadService.recordedPayloads, hasLength(1));
      },
    );

    test(
      'missing local file increments missingData and keeps queue item',
      () async {
        const missingPath = 'missing-photo.jpg';
        final queuedItem = _buildPayload(imagePath: missingPath);
        SharedPreferences.setMockInitialValues({
          kPrefPendingAttendanceQueue: _encodeQueue([queuedItem]),
        });

        final uploadService = _RecordingUploadService(
          const UploadResult(
            success: true,
            message: 'ok',
            outcome: UploadOutcome.success,
          ),
        );
        final service = OfflineSyncService(
          uploadService: uploadService,
          fileExists: (_) async => false,
        );

        final result = await service.syncPending();

        expect(result.success, 0);
        expect(result.failed, 1);
        expect(result.missingData, 1);
        expect(uploadService.recordedPayloads, isEmpty);
        final savedQueue = await service.getQueue();
        expect(savedQueue, hasLength(1));
        expect(savedQueue.single.imagePath, missingPath);
      },
    );
  });
}

String _encodeQueue(List<AttendancePayload> queue) {
  return jsonEncode(queue.map((item) => item.toJson()).toList());
}

AttendancePayload _buildPayload({
  DateTime? trustedTimestamp,
  String attendanceDate = '2026-04-07',
  String attendanceTime = '15:15:30',
  String attendanceType = 'monitoring',
  String identityNumber = '123456',
  String? imagePath,
}) {
  return AttendancePayload(
    username: 'test_user',
    attendanceType: attendanceType,
    trustedTimestamp:
        trustedTimestamp ?? DateTime.parse('2026-04-07T08:15:30Z'),
    attendanceDate: attendanceDate,
    attendanceTime: attendanceTime,
    latitude: -6.2,
    longitude: 106.816666,
    address: 'Jl. Contoh No. 1',
    isMocked: false,
    faceDetected: true,
    ntpVerified: true,
    imagePath: imagePath,
    profileName: 'Test User',
    identityType: 'NIP',
    identityNumber: identityNumber,
    workLocation: 'Kantor Test',
    snvt: 'OPSDA Kalimantan V',
    syncStatus: AttendancePayload.pendingPhotoSyncStatus,
  );
}

class _RecordingUploadService extends UploadService {
  _RecordingUploadService(this.result);

  final UploadResult result;
  final List<AttendancePayload> recordedPayloads = <AttendancePayload>[];

  @override
  Future<UploadResult> uploadAttendance(AttendancePayload payload) async {
    recordedPayloads.add(payload);
    return result;
  }
}
