import 'package:aplikasiabsensi/screens/admin_laporan_review_screen.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('AdminLaporanReviewScreen', () {
    setUp(() {
      SharedPreferences.setMockInitialValues({
        kPrefUserRole: 'admin',
        kPrefAdminSessionToken: 'test-admin-token-123',
        kPrefUsername: 'admin_user',
      });
    });

    testWidgets('loads and displays list of laporan', (tester) async {
      final client = _FakeSupabaseClient(
        laporanList: [
          {
            'id': '00000000-0000-0000-0000-000000000001',
            'laporan_id': 'LK-20260802-001',
            'wa_number': '081234567890',
            'contact_info': 'email@test.com',
            'sender_name': 'Test User',
            'kategori': 'Error',
            'uraian': 'Aplikasi tidak bisa dibuka setelah update',
            'media_url': '',
            'status': 'pending',
            'admin_notes': '',
            'created_at': '2026-08-02T10:00:00Z',
            'updated_at': '2026-08-02T10:00:00Z',
            'resolved_at': null,
          },
          {
            'id': '00000000-0000-0000-0000-000000000002',
            'laporan_id': 'LK-20260802-002',
            'wa_number': '081234567891',
            'contact_info': '',
            'sender_name': 'User Kedua',
            'kategori': 'Saran',
            'uraian': 'Mohon ditambahkan fitur dark mode',
            'media_url': 'https://example.com/screenshot.jpg',
            'status': 'in_progress',
            'admin_notes': 'Sedang dikerjakan tim development',
            'created_at': '2026-08-02T11:00:00Z',
            'updated_at': '2026-08-02T12:00:00Z',
            'resolved_at': null,
          },
        ],
      );

      await tester.pumpWidget(
        MaterialApp(
          home: AdminLaporanReviewScreen(client: client),
        ),
      );

      // Wait for data to load
      await tester.pumpAndSettle();

      // Verify laporan list is displayed
      expect(find.text('LK-20260802-001'), findsOneWidget);
      expect(find.text('LK-20260802-002'), findsOneWidget);
      expect(find.text('Test User'), findsOneWidget);
      expect(find.text('User Kedua'), findsOneWidget);
      expect(find.text('Pending'), findsWidgets); // FilterChip + status label
      expect(find.text('In Progress'), findsWidgets);

      // Verify RPC was called with correct params
      expect(client.lastRpcFunction, 'pn_list_laporan_admin');
      expect(client.lastRpcParams?['p_admin_session_token'], 'test-admin-token-123');
      expect(client.lastRpcParams?['p_status'], isNull); // "Semua" filter = null
    });

    testWidgets('status filter works correctly', (tester) async {
      final client = _FakeSupabaseClient(
        laporanList: [
          {
            'id': '00000000-0000-0000-0000-000000000001',
            'laporan_id': 'LK-20260802-001',
            'wa_number': '081234567890',
            'contact_info': '',
            'sender_name': 'Test User',
            'kategori': 'Error',
            'uraian': 'Test uraian minimal sepuluh karakter',
            'media_url': '',
            'status': 'resolved',
            'admin_notes': '',
            'created_at': '2026-08-02T10:00:00Z',
            'updated_at': '2026-08-02T10:00:00Z',
            'resolved_at': '2026-08-02T15:00:00Z',
          },
        ],
      );

      await tester.pumpWidget(
        MaterialApp(
          home: AdminLaporanReviewScreen(client: client),
        ),
      );

      await tester.pumpAndSettle();

      // Initial call should have null status (Semua)
      expect(client.rpcCallCount, 1);
      expect(client.lastRpcParams?['p_status'], isNull);

      // Tap "resolved" filter chip
      await tester.tap(find.text('Resolved'));
      await tester.pumpAndSettle();

      // Verify RPC called with status filter
      expect(client.rpcCallCount, 2);
      expect(client.lastRpcParams?['p_status'], 'resolved');
    });

    testWidgets('update status action works correctly', (tester) async {
      final client = _FakeSupabaseClient(
        laporanList: [
          {
            'id': '00000000-0000-0000-0000-000000000001',
            'laporan_id': 'LK-20260802-001',
            'wa_number': '081234567890',
            'contact_info': 'test@example.com',
            'sender_name': 'Test User',
            'kategori': 'Error',
            'uraian': 'Test uraian untuk update status',
            'media_url': '',
            'status': 'pending',
            'admin_notes': '',
            'created_at': '2026-08-02T10:00:00Z',
            'updated_at': '2026-08-02T10:00:00Z',
            'resolved_at': null,
          },
        ],
        updateResponse: {
          'success': true,
          'laporan_id': 'LK-20260802-001',
          'status': 'in_progress',
          'updated_by': 'admin_user',
        },
      );

      await tester.pumpWidget(
        MaterialApp(
          home: AdminLaporanReviewScreen(client: client),
        ),
      );

      await tester.pumpAndSettle();

      // Tap on laporan card to open detail dialog
      await tester.tap(find.text('LK-20260802-001'));
      await tester.pumpAndSettle();

      // Verify detail dialog is shown
      expect(find.text('Detail Laporan LK-20260802-001'), findsOneWidget);
      expect(find.text('Test User'), findsAtLeastNWidgets(1));

      // Tap "Update Status" button
      await tester.tap(find.text('Update Status'));
      await tester.pumpAndSettle();

      // Verify update status dialog is shown
      expect(find.text('Update Status: LK-20260802-001'), findsOneWidget);

      // Change status to "in_progress"
      await tester.tap(find.text('Pending').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('In Progress').last);
      await tester.pumpAndSettle();

      // Enter admin notes
      await tester.enterText(
        find.byType(TextField).last,
        'Sedang ditangani oleh tim teknis',
      );
      await tester.pumpAndSettle();

      // Tap "Simpan" button
      await tester.tap(find.text('Simpan'));
      await tester.pumpAndSettle();

      // Verify update RPC was called
      expect(client.lastUpdateRpcFunction, 'pn_update_laporan_status');
      expect(
        client.lastUpdateRpcParams?['p_admin_session_token'],
        'test-admin-token-123',
      );
      expect(client.lastUpdateRpcParams?['p_laporan_id'], 'LK-20260802-001');
      expect(client.lastUpdateRpcParams?['p_status'], 'in_progress');
      expect(
        client.lastUpdateRpcParams?['p_admin_notes'],
        'Sedang ditangani oleh tim teknis',
      );

      // Verify success snackbar is shown
      expect(
        find.text('Status laporan LK-20260802-001 berhasil diperbarui.'),
        findsOneWidget,
      );

      // Verify list was refreshed (2 calls: initial + refresh after update)
      expect(client.rpcCallCount, 2);
    });

    testWidgets('shows empty state when no laporan', (tester) async {
      final client = _FakeSupabaseClient(laporanList: []);

      await tester.pumpWidget(
        MaterialApp(
          home: AdminLaporanReviewScreen(client: client),
        ),
      );

      await tester.pumpAndSettle();

      // Verify empty state is shown
      expect(find.text('Tidak ada laporan'), findsOneWidget);
      expect(
        find.text('Belum ada laporan kendala yang masuk'),
        findsOneWidget,
      );
      expect(find.byIcon(Icons.inbox_outlined), findsOneWidget);
    });

    testWidgets('redirects non-admin users', (tester) async {
      SharedPreferences.setMockInitialValues({
        kPrefUserRole: 'user', // Not admin
        kPrefUsername: 'regular_user',
      });

      final client = _FakeSupabaseClient(laporanList: []);

      await tester.pumpWidget(
        MaterialApp(
          initialRoute: '/',
          routes: {
            '/': (_) => const Scaffold(body: Text('Home Stub')),
            '/admin-laporan': (_) => AdminLaporanReviewScreen(client: client),
          },
        ),
      );

      // Navigate to admin screen
      final navigator = Navigator.of(tester.element(find.text('Home Stub')));
      navigator.pushNamed('/admin-laporan');
      await tester.pumpAndSettle();

      // Verify access denied snackbar is shown
      expect(
        find.text('Akses ditolak. Hanya admin yang dapat mengakses halaman ini.'),
        findsOneWidget,
      );
    });
  });
}

class _FakeSupabaseClient {
  _FakeSupabaseClient({
    this.laporanList = const [],
    this.updateResponse,
  });

  final List<Map<String, dynamic>> laporanList;
  final Map<String, dynamic>? updateResponse;

  int rpcCallCount = 0;
  String? lastRpcFunction;
  Map<String, dynamic>? lastRpcParams;

  String? lastUpdateRpcFunction;
  Map<String, dynamic>? lastUpdateRpcParams;

  Future<dynamic> rpc(String functionName, {Map<String, dynamic>? params}) async {
    if (functionName == 'pn_list_laporan_admin') {
      rpcCallCount++;
      lastRpcFunction = functionName;
      lastRpcParams = params;
      return laporanList;
    }

    if (functionName == 'pn_update_laporan_status') {
      lastUpdateRpcFunction = functionName;
      lastUpdateRpcParams = params;
      return updateResponse ??
          {
            'success': true,
            'laporan_id': params?['p_laporan_id'] ?? '',
            'status': params?['p_status'] ?? '',
            'updated_by': 'admin_user',
          };
    }

    return null;
  }
}
