import 'package:aplikasiabsensi/models/attendance_payload.dart';
import 'package:aplikasiabsensi/screens/dashboard_screen.dart';
import 'package:aplikasiabsensi/services/connection_status_service.dart';
import 'package:aplikasiabsensi/services/offline_sync_service.dart';
import 'package:aplikasiabsensi/services/upload_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('DashboardScreen offline upload flow', () {
    testWidgets('retryable failure enqueues pending photo sync item', (
      tester,
    ) async {
      await tester.binding.setSurfaceSize(const Size(1200, 1600));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      SharedPreferences.setMockInitialValues(_initialPrefs());
      final offlineSyncService = FakeOfflineSyncService();

      await tester.pumpWidget(
        _buildApp(
          uploadService: FakeUploadService(
            const UploadResult(
              success: false,
              message: 'Network error. Please check your internet connection.',
              outcome: UploadOutcome.retryableNetworkFailure,
            ),
          ),
          offlineSyncService: offlineSyncService,
        ),
      );

      await tester.pumpAndSettle();
      await tester.tap(find.text('📍 ABSEN MONITORING (2 JAM)'));
      await tester.pumpAndSettle();

      expect(offlineSyncService.enqueuedPayloads, hasLength(1));
      expect(
        offlineSyncService.enqueuedPayloads.single.syncStatus,
        AttendancePayload.pendingPhotoSyncStatus,
      );
      expect(find.text('Data belum sinkron: 1'), findsOneWidget);
      expect(
        find.textContaining(
          'Server tidak terhubung. Absen disimpan offline dan menunggu sinkron (1 data).',
        ),
        findsOneWidget,
      );
    });

    testWidgets('non-retryable failure does not change pending queue count', (
      tester,
    ) async {
      await tester.binding.setSurfaceSize(const Size(1200, 1600));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      SharedPreferences.setMockInitialValues(_initialPrefs());
      final offlineSyncService = FakeOfflineSyncService();

      await tester.pumpWidget(
        _buildApp(
          uploadService: FakeUploadService(
            const UploadResult(
              success: false,
              message: 'Permintaan ditolak server.',
              outcome: UploadOutcome.nonRetryableFailure,
            ),
          ),
          offlineSyncService: offlineSyncService,
        ),
      );

      await tester.pumpAndSettle();
      await tester.tap(find.text('📍 ABSEN MONITORING (2 JAM)'));
      await tester.pumpAndSettle();

      expect(offlineSyncService.enqueuedPayloads, isEmpty);
      expect(find.text('Semua data sudah sinkron'), findsOneWidget);
      expect(find.text('Data belum sinkron: 1'), findsNothing);
      expect(
        find.textContaining('Upload gagal: Permintaan ditolak server.'),
        findsOneWidget,
      );
    });
  });
}

Widget _buildApp({
  required UploadService uploadService,
  required OfflineSyncService offlineSyncService,
}) {
  final payload = _buildPayload();
  final now = DateTime.parse('2026-04-07T08:15:30Z');

  return MaterialApp(
    home: DashboardScreen(
      connectionStatusService: ConnectionStatusService(
        trustedNowLoader: () async => (time: now, ntpVerified: true),
      ),
      uploadService: uploadService,
      offlineSyncService: offlineSyncService,
    ),
    onGenerateRoute: (settings) {
      if (settings.name == '/camera') {
        return MaterialPageRoute<void>(
          builder: (_) => _AutoPopRoute(result: payload),
        );
      }
      if (settings.name == '/profile-settings') {
        return MaterialPageRoute<void>(
          builder: (_) => const Scaffold(body: Text('Fake Profile Settings')),
        );
      }
      return null;
    },
  );
}

Map<String, Object> _initialPrefs() {
  return {
    kPrefUsername: 'test_user',
    kPrefUserRole: 'user',
    kPrefProfileName: 'Test User',
    kPrefProfileEmployeeType: 'ASN',
    kPrefProfileIdentityType: 'NIP/NIK',
    kPrefProfileIdentityNumber: '123456',
    kPrefProfileWorkLocation: 'Kantor Test',
    kPrefProfileSnvt: 'OPSDA Kalimantan V',
  };
}

AttendancePayload _buildPayload() {
  return AttendancePayload(
    username: 'test_user',
    attendanceType: 'monitoring',
    trustedTimestamp: DateTime.parse('2026-04-07T08:15:30Z'),
    attendanceDate: '2026-04-07',
    attendanceTime: '15:15:30',
    latitude: -6.2,
    longitude: 106.816666,
    address: 'Jl. Contoh No. 1',
    isMocked: false,
    faceDetected: true,
    ntpVerified: true,
    imagePath: 'test-image.jpg',
    profileName: 'Test User',
    identityType: 'NIP',
    identityNumber: '123456',
    workLocation: 'Kantor Test',
    snvt: 'OPSDA Kalimantan V',
  );
}

class _AutoPopRoute extends StatefulWidget {
  const _AutoPopRoute({required this.result});

  final AttendancePayload result;

  @override
  State<_AutoPopRoute> createState() => _AutoPopRouteState();
}

class _AutoPopRouteState extends State<_AutoPopRoute> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        Navigator.of(context).pop(widget.result);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return const Scaffold(body: SizedBox.shrink());
  }
}

class FakeUploadService extends UploadService {
  FakeUploadService(this.result);

  final UploadResult result;

  @override
  Future<UploadResult> uploadAttendance(AttendancePayload payload) async {
    return result;
  }
}

class FakeOfflineSyncService extends OfflineSyncService {
  final List<AttendancePayload> enqueuedPayloads = <AttendancePayload>[];

  @override
  Future<void> enqueue(AttendancePayload payload) async {
    enqueuedPayloads.add(payload);
  }

  @override
  Future<int> getPendingCount() async {
    return enqueuedPayloads.length;
  }

  @override
  Future<SyncResult> syncPending() async {
    return SyncResult(
      total: enqueuedPayloads.length,
      processed: 0,
      success: 0,
      failed: enqueuedPayloads.length,
      missingData: 0,
    );
  }
}
