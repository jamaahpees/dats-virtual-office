import 'dart:async';

import 'package:aplikasiabsensi/models/app_user.dart';
import 'package:aplikasiabsensi/models/map_location_favorite.dart';
import 'package:aplikasiabsensi/screens/admin_user_management_screen.dart';
import 'package:aplikasiabsensi/screens/map_picker_screen.dart';
import 'package:aplikasiabsensi/services/admin_user_service.dart';
import 'package:aplikasiabsensi/services/face_validation_settings_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('Admin user management multi-select', () {
    testWidgets('selects multiple eligible users and shows batch action UI', (
      WidgetTester tester,
    ) async {
      await _pumpScreen(tester, [
        _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
        _buildUser(username: 'user-b', fullName: 'User B', role: 'user'),
        _buildUser(username: 'admin-a', fullName: 'Admin A', role: 'admin'),
      ]);
      await _enterBatchMode(tester);

      expect(find.byKey(const ValueKey('batch-action-bar')), findsNothing);

      await tester.tap(find.byKey(const ValueKey('user-select-user-a')));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('batch-action-bar')), findsOneWidget);
      expect(find.text('Pilih favorit lokasi'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('user-select-user-b')));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('batch-action-bar')), findsOneWidget);
      expect(
        tester
            .widget<Checkbox>(find.byKey(const ValueKey('user-select-user-a')))
            .value,
        isTrue,
      );
      expect(
        tester
            .widget<Checkbox>(find.byKey(const ValueKey('user-select-user-b')))
            .value,
        isTrue,
      );
      expect(find.text('Atur Radius'), findsNWidgets(3));
      expect(find.text('Reset Password'), findsNWidgets(3));
      expect(find.text('Hapus'), findsNWidgets(3));
    });

    testWidgets('admin rows stay visible and select all skips admins', (
      WidgetTester tester,
    ) async {
      await _pumpScreen(tester, [
        _buildUser(username: 'admin-a', fullName: 'Admin A', role: 'admin'),
        _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
        _buildUser(
          username: 'legacy-user',
          fullName: 'Legacy User',
          role: 'user',
        ),
      ]);
      await _enterBatchMode(tester);

      expect(find.text('Admin A (admin-a)'), findsOneWidget);
      expect(find.byKey(const ValueKey('user-select-admin-a')), findsNothing);

      await tester.tap(find.byKey(const ValueKey('batch-select-all')));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('batch-action-bar')), findsOneWidget);
      expect(
        tester
            .widget<Checkbox>(find.byKey(const ValueKey('user-select-user-a')))
            .value,
        isTrue,
      );
      expect(
        tester
            .widget<Checkbox>(
              find.byKey(const ValueKey('user-select-legacy-user')),
            )
            .value,
        isTrue,
      );
    });

    testWidgets('clear selection hides batch action UI again', (
      WidgetTester tester,
    ) async {
      await _pumpScreen(tester, [
        _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
        _buildUser(username: 'user-b', fullName: 'User B', role: 'user'),
      ]);
      await _enterBatchMode(tester);

      expect(find.byKey(const ValueKey('batch-action-bar')), findsNothing);

      await tester.tap(find.byKey(const ValueKey('batch-select-all')));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('batch-action-bar')), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('batch-clear-selection')));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('batch-action-bar')), findsNothing);
    });

    testWidgets('empty selection cannot open batch chooser', (
      WidgetTester tester,
    ) async {
      await _pumpScreen(tester, [
        _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
      ]);
      await _enterBatchMode(tester);

      expect(find.byKey(const ValueKey('batch-action-bar')), findsNothing);
      expect(find.byKey(const ValueKey('batch-action-entry')), findsNothing);
      expect(find.text('Pilih Favorit Batch'), findsNothing);
    });

    testWidgets('single-user Atur Radius dialog opens and saves valid input', (
      WidgetTester tester,
    ) async {
      String? updatedUsername;
      double? updatedLat;
      double? updatedLng;
      int? updatedRadius;

      final service = _FakeAdminUserService(
        [_buildUser(username: 'user-a', fullName: 'User A', role: 'user')],
        onUpdateUserRadius:
            ({
              required targetUsername,
              required workLat,
              required workLng,
              required workRadiusMeters,
            }) async {
              updatedUsername = targetUsername;
              updatedLat = workLat;
              updatedLng = workLng;
              updatedRadius = workRadiusMeters;
            },
      );

      await _pumpScreen(tester, [
        _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
      ], service: service);

      await tester.tap(find.widgetWithText(OutlinedButton, 'Atur Radius'));
      await tester.pumpAndSettle();

      expect(find.text('Atur Radius: user-a'), findsOneWidget);
      expect(find.widgetWithText(TextField, 'Latitude'), findsOneWidget);
      expect(find.widgetWithText(TextField, 'Longitude'), findsOneWidget);
      expect(find.widgetWithText(TextField, 'Radius (meter)'), findsOneWidget);
      expect(find.text('Pilih Lokasi via Peta'), findsOneWidget);

      await tester.enterText(
        find.widgetWithText(TextField, 'Latitude'),
        '3.333333',
      );
      await tester.enterText(
        find.widgetWithText(TextField, 'Longitude'),
        '117.666666',
      );
      await tester.enterText(
        find.widgetWithText(TextField, 'Radius (meter)'),
        '350',
      );

      await tester.tap(
        find.descendant(
          of: find.byType(AlertDialog),
          matching: find.widgetWithText(FilledButton, 'Simpan'),
        ),
      );
      await tester.pumpAndSettle();

      expect(service.updateUserRadiusCallCount, 1);
      expect(updatedUsername, 'user-a');
      expect(updatedLat, 3.333333);
      expect(updatedLng, 117.666666);
      expect(updatedRadius, 350);
      expect(find.text('Radius kerja berhasil diperbarui.'), findsOneWidget);
    });

    testWidgets('reset password dialog opens and submits new password', (
      WidgetTester tester,
    ) async {
      String? resetUsername;
      String? resetPassword;

      final service = _FakeAdminUserService(
        [_buildUser(username: 'user-a', fullName: 'User A', role: 'user')],
        onResetUserPassword:
            ({required targetUsername, required newPassword}) async {
              resetUsername = targetUsername;
              resetPassword = newPassword;
            },
      );

      await _pumpScreen(tester, [
        _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
      ], service: service);

      await tester.tap(find.widgetWithText(FilledButton, 'Reset Password'));
      await tester.pumpAndSettle();

      expect(find.text('Reset Password: user-a'), findsOneWidget);
      expect(find.widgetWithText(TextField, 'Password baru'), findsOneWidget);

      await tester.enterText(
        find.widgetWithText(TextField, 'Password baru'),
        'user-baru-123',
      );
      await tester.tap(
        find.descendant(
          of: find.byType(AlertDialog),
          matching: find.widgetWithText(FilledButton, 'Reset Password'),
        ),
      );
      await tester.pumpAndSettle();

      expect(service.resetUserPasswordCallCount, 1);
      expect(resetUsername, 'user-a');
      expect(resetPassword, 'user-baru-123');
      expect(
        find.text('Password user user-a berhasil direset.'),
        findsOneWidget,
      );
    });

    testWidgets('existing favorite can be chosen for current batch selection', (
      WidgetTester tester,
    ) async {
      await _pumpScreen(
        tester,
        [
          _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
          _buildUser(username: 'user-b', fullName: 'User B', role: 'user'),
        ],
        favoriteLoader: () async => [
          MapLocationFavorite.create(
            name: 'Kantor Utama',
            latitude: 3.300123,
            longitude: 117.500456,
            radiusMeters: 275,
          ),
        ],
      );
      await _enterBatchMode(tester);

      await tester.tap(find.byKey(const ValueKey('batch-select-all')));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const ValueKey('batch-action-entry')));
      await tester.pumpAndSettle();

      expect(find.text('Pilih Favorit Batch'), findsOneWidget);

      await tester.tap(find.text('Kantor Utama'));
      await tester.pumpAndSettle();

      expect(find.text('Kantor Utama'), findsWidgets);
      expect(find.text('Koordinat: 3.300123, 117.500456'), findsOneWidget);
      expect(find.text('Radius: 275 meter'), findsOneWidget);
      expect(find.text('Target terpilih: 2 user'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('batch-confirm-favorite')));
      await tester.pumpAndSettle();

      expect(find.text('Kantor Utama (275m)'), findsOneWidget);
      expect(
        find.textContaining('Favorit batch "Kantor Utama" disiapkan untuk 2 user.'),
        findsOneWidget,
      );
    });

    testWidgets('map picker result can fill batch chooser summary', (
      WidgetTester tester,
    ) async {
      MapPickerArgs? receivedArgs;

      await _pumpScreen(
        tester,
        [_buildUser(username: 'user-a', fullName: 'User A', role: 'user')],
        favoriteLoader: () async => const [],
        mapPickerLauncher: (args) async {
          receivedArgs = args;
          return MapPickerResult(
            latitude: 3.301111,
            longitude: 117.509999,
            radiusMeters: 320,
            favorite: MapLocationFavorite.create(
              name: 'Gudang Baru',
              latitude: 3.301111,
              longitude: 117.509999,
              radiusMeters: 320,
            ),
          );
        },
      );
      await _enterBatchMode(tester);

      await tester.tap(find.byKey(const ValueKey('user-select-user-a')));
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const ValueKey('batch-action-entry')));
      await tester.pumpAndSettle();

      expect(find.textContaining('Belum ada favorite lokal'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('batch-open-map-picker')));
      await tester.pumpAndSettle();

      expect(receivedArgs, isNotNull);
      expect(receivedArgs!.initialLat, 3.3);
      expect(receivedArgs!.initialLng, 117.5);
      expect(receivedArgs!.initialRadius, 200);

      expect(find.text('Gudang Baru'), findsOneWidget);
      expect(find.textContaining('3.301111, 117.509999'), findsOneWidget);
      expect(find.text('Radius: 320 meter'), findsOneWidget);
      expect(find.text('Target terpilih: 1 user'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('batch-confirm-favorite')));
      await tester.pumpAndSettle();

      expect(find.text('Gudang Baru (320m)'), findsOneWidget);
      expect(
        find.textContaining('Favorit batch "Gudang Baru" disiapkan untuk 1 user.'),
        findsOneWidget,
      );
    });

    testWidgets('batch apply keeps successes and reports partial failures', (
      WidgetTester tester,
    ) async {
      final initialUsers = [
        _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
        _buildUser(username: 'user-b', fullName: 'User B', role: 'user'),
        _buildUser(username: 'user-c', fullName: 'User C', role: 'user'),
      ];
      final refreshedUsers = [
        _buildUser(
          username: 'user-a',
          fullName: 'User A',
          role: 'user',
          workLat: 3.350001,
          workLng: 117.550001,
          workRadiusMeters: 350,
        ),
        _buildUser(
          username: 'user-b',
          fullName: 'User B',
          role: 'user',
          workLat: 3.3,
          workLng: 117.5,
          workRadiusMeters: 200,
        ),
        _buildUser(
          username: 'user-c',
          fullName: 'User C',
          role: 'user',
          workLat: 3.350001,
          workLng: 117.550001,
          workRadiusMeters: 350,
        ),
      ];
      final service = _FakeAdminUserService(
        initialUsers,
        onFetchUsers: (callCount) async =>
            callCount == 1 ? initialUsers : refreshedUsers,
        onUpdateUserRadius:
            ({
              required targetUsername,
              required workLat,
              required workLng,
              required workRadiusMeters,
            }) async {
              if (targetUsername == 'user-b') {
                throw Exception('RPC user-b gagal');
              }
            },
      );

      await _pumpScreen(
        tester,
        initialUsers,
        service: service,
        favoriteLoader: () async => [
          MapLocationFavorite.create(
            name: 'Lokasi Batch',
            latitude: 3.350001,
            longitude: 117.550001,
            radiusMeters: 350,
          ),
        ],
      );
      await _enterBatchMode(tester);

      await tester.tap(find.byKey(const ValueKey('batch-select-all')));
      await tester.pumpAndSettle();
      await _chooseExistingBatchFavorite(tester, 'Lokasi Batch');

      await tester.tap(find.byKey(const ValueKey('batch-apply-execute')));
      await tester.pumpAndSettle();

      expect(service.updateUserRadiusCallCount, 3);
      expect(
        find.byKey(const ValueKey('batch-apply-summary-dialog')),
        findsOneWidget,
      );
      expect(find.text('Total target: 3 user'), findsOneWidget);
      expect(find.text('Berhasil: 2'), findsOneWidget);
      expect(find.text('Gagal: 1'), findsOneWidget);
      expect(find.text('• user-b: RPC user-b gagal'), findsOneWidget);

      await tester.tap(find.text('Tutup'));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('batch-action-bar')), findsOneWidget);
      expect(find.text('Lokasi Batch (350m)'), findsOneWidget);
      expect(find.text('Titik kerja: 3.350001, 117.550001'), findsNWidgets(2));
      expect(find.text('Radius kerja: 350 meter'), findsNWidgets(2));
      expect(
        tester
            .widget<Checkbox>(find.byKey(const ValueKey('user-select-user-b')))
            .value,
        isTrue,
      );
    });

    testWidgets('busy guard disables duplicate batch apply tap', (
      WidgetTester tester,
    ) async {
      final completer = Completer<void>();
      final service = _FakeAdminUserService(
        [_buildUser(username: 'user-a', fullName: 'User A', role: 'user')],
        onUpdateUserRadius:
            ({
              required targetUsername,
              required workLat,
              required workLng,
              required workRadiusMeters,
            }) {
              return completer.future;
            },
      );

      await _pumpScreen(
        tester,
        [_buildUser(username: 'user-a', fullName: 'User A', role: 'user')],
        service: service,
        favoriteLoader: () async => [
          MapLocationFavorite.create(
            name: 'Lokasi Batch',
            latitude: 3.350001,
            longitude: 117.550001,
            radiusMeters: 350,
          ),
        ],
      );
      await _enterBatchMode(tester);

      await tester.tap(find.byKey(const ValueKey('user-select-user-a')));
      await tester.pumpAndSettle();
      await _chooseExistingBatchFavorite(tester, 'Lokasi Batch');

      await tester.tap(find.byKey(const ValueKey('batch-apply-execute')));
      await tester.pump();

      final applyButton = tester.widget<FilledButton>(
        find.byKey(const ValueKey('batch-apply-execute')),
      );
      expect(applyButton.onPressed, isNull);
      expect(find.byType(CircularProgressIndicator), findsOneWidget);
      expect(service.updateUserRadiusCallCount, 1);

      completer.complete();
      await tester.pumpAndSettle();

      expect(
        find.byKey(const ValueKey('batch-apply-summary-dialog')),
        findsOneWidget,
      );
      await tester.tap(find.text('Tutup'));
      await tester.pumpAndSettle();
      expect(service.updateUserRadiusCallCount, 1);
    });

    testWidgets(
      'successful batch apply refreshes list and clears stale batch state',
      (WidgetTester tester) async {
        final initialUsers = [
          _buildUser(username: 'user-a', fullName: 'User A', role: 'user'),
          _buildUser(username: 'user-b', fullName: 'User B', role: 'user'),
        ];
        final refreshedUsers = [
          _buildUser(
            username: 'user-a',
            fullName: 'User A',
            role: 'user',
            workLat: 3.360001,
            workLng: 117.560001,
            workRadiusMeters: 360,
          ),
          _buildUser(
            username: 'user-b',
            fullName: 'User B',
            role: 'user',
            workLat: 3.360001,
            workLng: 117.560001,
            workRadiusMeters: 360,
          ),
        ];
        final service = _FakeAdminUserService(
          initialUsers,
          onFetchUsers: (callCount) async =>
              callCount == 1 ? initialUsers : refreshedUsers,
        );

        await _pumpScreen(
          tester,
          initialUsers,
          service: service,
          favoriteLoader: () async => [
            MapLocationFavorite.create(
              name: 'Lokasi Baru',
              latitude: 3.360001,
              longitude: 117.560001,
              radiusMeters: 360,
            ),
          ],
        );
        await _enterBatchMode(tester);

        await tester.tap(find.byKey(const ValueKey('batch-select-all')));
        await tester.pumpAndSettle();
        await _chooseExistingBatchFavorite(tester, 'Lokasi Baru');

        await tester.tap(find.byKey(const ValueKey('batch-apply-execute')));
        await tester.pumpAndSettle();

        expect(find.text('Berhasil: 2'), findsOneWidget);
        expect(find.text('Gagal: 0'), findsOneWidget);

        await tester.tap(find.text('Tutup'));
        await tester.pumpAndSettle();

        expect(find.byKey(const ValueKey('batch-action-bar')), findsNothing);
        expect(find.byKey(const ValueKey('batch-apply-execute')), findsNothing);
        expect(find.text('Lokasi Baru (360m)'), findsNothing);
        expect(
          find.text('Titik kerja: 3.360001, 117.560001'),
          findsNWidgets(2),
        );
        expect(find.text('Radius kerja: 360 meter'), findsNWidgets(2));
      },
    );

    testWidgets('selfie validation settings dialog saves new threshold', (
      WidgetTester tester,
    ) async {
      final service = _FakeAdminUserService(
        [_buildUser(username: 'user-a', fullName: 'User A', role: 'user')],
      );
      final faceSettingsService = _FakeFaceValidationSettingsService(
        initialMinimumQualityScore: 60,
      );

      await _pumpScreen(
        tester,
        [_buildUser(username: 'user-a', fullName: 'User A', role: 'user')],
        service: service,
        faceValidationSettingsService: faceSettingsService,
      );

      await tester.tap(find.byTooltip('Validasi Selfie'));
      await tester.pumpAndSettle();

      expect(find.text('Pengaturan Validasi Selfie'), findsOneWidget);
      await tester.enterText(
        find.widgetWithText(TextField, 'Minimal kualitas wajah (%)'),
        '72',
      );
      await tester.tap(
        find.descendant(
          of: find.byType(AlertDialog),
          matching: find.widgetWithText(FilledButton, 'Simpan'),
        ),
      );
      await tester.pumpAndSettle();

      expect(service.updatedFaceMinimumQualityScore, 72);
      expect(faceSettingsService.cachedMinimumQualityScore, 72);
      expect(
        find.textContaining('Minimal validasi selfie disimpan ke 72%'),
        findsOneWidget,
      );
    });
  });
}

Future<_FakeAdminUserService> _pumpScreen(
  WidgetTester tester,
  List<AppUser> users, {
  _FakeAdminUserService? service,
  FaceValidationSettingsService? faceValidationSettingsService,
  AdminMapFavoriteLoader? favoriteLoader,
  AdminMapPickerLauncher? mapPickerLauncher,
}) async {
  await tester.binding.setSurfaceSize(const Size(1200, 1600));
  addTearDown(() => tester.binding.setSurfaceSize(null));

  final resolvedService = service ?? _FakeAdminUserService(users);

  await tester.pumpWidget(
    MaterialApp(
      home: AdminUserManagementScreen(
        service: resolvedService,
        faceValidationSettingsService: faceValidationSettingsService,
        favoriteLoader: favoriteLoader,
        mapPickerLauncher: mapPickerLauncher,
      ),
    ),
  );

  await tester.pumpAndSettle();

  return resolvedService;
}

Future<void> _enterBatchMode(WidgetTester tester) async {
  await tester.tap(find.byTooltip('Mode Batch'));
  await tester.pumpAndSettle();
}

Future<void> _chooseExistingBatchFavorite(
  WidgetTester tester,
  String favoriteName,
) async {
  await tester.tap(find.byKey(const ValueKey('batch-action-entry')));
  await tester.pumpAndSettle();
  await tester.tap(find.text(favoriteName));
  await tester.pumpAndSettle();
  await tester.tap(find.byKey(const ValueKey('batch-confirm-favorite')));
  await tester.pumpAndSettle();
}

AppUser _buildUser({
  required String username,
  required String fullName,
  required String role,
  double workLat = 3.3,
  double workLng = 117.5,
  int workRadiusMeters = 200,
  String workLocation = '',
  String jabatan = '',
  String statusPegawai = '',
}) {
  return AppUser(
    id: username,
    username: username,
    fullName: fullName,
    role: role,
    nikNip: '123',
    isActive: true,
    workLat: workLat,
    workLng: workLng,
    workRadiusMeters: workRadiusMeters,
    workLocation: workLocation,
    jabatan: jabatan,
    statusPegawai: statusPegawai,
  );
}

class _FakeAdminUserService extends AdminUserService {
  _FakeAdminUserService(
    this.users, {
    this.onFetchUsers,
    this.onUpdateUserRadius,
    this.onResetUserPassword,
  });

  final List<AppUser> users;
  final Future<List<AppUser>> Function(int callCount)? onFetchUsers;
  final Future<void> Function({
    required String targetUsername,
    required double workLat,
    required double workLng,
    required int workRadiusMeters,
  })?
  onUpdateUserRadius;
  final Future<void> Function({
    required String targetUsername,
    required String newPassword,
  })?
  onResetUserPassword;
  int fetchUsersCallCount = 0;
  int updateUserRadiusCallCount = 0;
  int resetUserPasswordCallCount = 0;
  int? updatedFaceMinimumQualityScore;

  @override
  Future<List<AppUser>> fetchUsers() async {
    fetchUsersCallCount += 1;
    final handler = onFetchUsers;
    if (handler != null) {
      return handler(fetchUsersCallCount);
    }
    return users;
  }

  @override
  Future<AppUser> updateUserRadius({
    required String targetUsername,
    required double workLat,
    required double workLng,
    required int workRadiusMeters,
  }) async {
    updateUserRadiusCallCount += 1;
    final handler = onUpdateUserRadius;
    if (handler != null) {
      await handler(
        targetUsername: targetUsername,
        workLat: workLat,
        workLng: workLng,
        workRadiusMeters: workRadiusMeters,
      );
    }

    final currentUser = users.firstWhere(
      (user) => user.username == targetUsername,
      orElse: () => _buildUser(
        username: targetUsername,
        fullName: targetUsername,
        role: 'user',
        workLat: workLat,
        workLng: workLng,
        workRadiusMeters: workRadiusMeters,
      ),
    );

    return AppUser(
      id: currentUser.id,
      username: currentUser.username,
      fullName: currentUser.fullName,
      role: currentUser.role,
      nikNip: currentUser.nikNip,
      isActive: currentUser.isActive,
      workLat: workLat,
      workLng: workLng,
      workRadiusMeters: workRadiusMeters,
      workLocation: currentUser.workLocation,
      jabatan: currentUser.jabatan,
      statusPegawai: currentUser.statusPegawai,
    );
  }

  @override
  Future<AppUser> resetUserPassword({
    required String targetUsername,
    required String newPassword,
  }) async {
    resetUserPasswordCallCount += 1;
    final handler = onResetUserPassword;
    if (handler != null) {
      await handler(targetUsername: targetUsername, newPassword: newPassword);
    }

    return users.firstWhere(
      (user) => user.username == targetUsername,
      orElse: () => _buildUser(
        username: targetUsername,
        fullName: targetUsername,
        role: 'user',
      ),
    );
  }

  @override
  Future<int> updateFaceMinimumQualityScore({
    required int minimumQualityScore,
  }) async {
    updatedFaceMinimumQualityScore = minimumQualityScore;
    return minimumQualityScore;
  }
}

class _FakeFaceValidationSettingsService extends FaceValidationSettingsService {
  _FakeFaceValidationSettingsService({required this.initialMinimumQualityScore});

  final int initialMinimumQualityScore;
  int? cachedMinimumQualityScore;

  @override
  Future<int> loadResolvedMinimumQualityScore() async {
    return cachedMinimumQualityScore ?? initialMinimumQualityScore;
  }

  @override
  Future<void> cacheMinimumQualityScore(int value) async {
    cachedMinimumQualityScore = value;
  }
}
