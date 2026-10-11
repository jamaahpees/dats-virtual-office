import 'dart:convert';

import 'package:aplikasiabsensi/models/app_user.dart';
import 'package:aplikasiabsensi/screens/login_screen.dart';
import 'package:aplikasiabsensi/services/auth_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';
import 'package:url_launcher_platform_interface/url_launcher_platform_interface.dart';

final ByteData _emptyAssetManifestBin = StandardMessageCodec().encodeMessage(
  <Object?, Object?>{},
)!;

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUpAll(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMessageHandler('flutter/assets', (message) async {
          if (message == null) return null;
          
          // Decode the UTF-8 encoded message
          final rawKey = utf8.decode(
            message.buffer.asUint8List(
              message.offsetInBytes,
              message.lengthInBytes,
            ),
          );
          
          // URL-decode the key (Flutter encodes 'logo perbaikan.png' as 'logo%20perbaikan.png')
          final key = Uri.decodeComponent(rawKey);
          
          if (key == 'logo perbaikan.png') {
            return ByteData.sublistView(_onePixelTransparentPng);
          }
          if (key == 'AssetManifest.bin') {
            return _emptyAssetManifestBin;
          }
          if (key == 'AssetManifest.json') {
            return ByteData.sublistView(Uint8List.fromList(utf8.encode('{}')));
          }
          
          return null;
        });
  });

  tearDownAll(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMessageHandler('flutter/assets', null);
  });

  testWidgets('tester credentials use bypass login path', (tester) async {
    final authService = _FakeAuthService();

    await _pumpLoginScreen(tester, authService: authService);

    await tester.enterText(
      find.widgetWithText(TextField, 'Username Pegawai'),
      kTesterUsername,
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Password'),
      kTesterPassword,
    );

    await tester.tap(find.widgetWithText(ElevatedButton, 'MASUK'));
    await tester.pumpAndSettle();

    expect(authService.loginCallCount, 0);
    expect(authService.loginTesterBypassCallCount, 1);
    expect(authService.bypassUsername, kTesterUsername);
    expect(authService.bypassPassword, kTesterPassword);
    expect(authService.clearOwnLocalHistoryCallCount, 1);
    expect(find.text('Dashboard Stub'), findsOneWidget);
  });

  testWidgets('invalid credentials show invalid snackbar', (tester) async {
    final authService = _FakeAuthService(loginResult: null);

    await _pumpLoginScreen(tester, authService: authService);

    await tester.enterText(
      find.widgetWithText(TextField, 'Username Pegawai'),
      'pegawai_a',
    );
    await tester.enterText(find.widgetWithText(TextField, 'Password'), 'salah');

    await tester.tap(find.widgetWithText(ElevatedButton, 'MASUK'));
    await tester.pumpAndSettle();

    expect(authService.loginCallCount, 1);
    expect(authService.loginTesterBypassCallCount, 0);
    expect(find.text('Username/password tidak valid.'), findsOneWidget);
  });

  testWidgets('AuthServiceException shows trusted-time/login error snackbar', (
    tester,
  ) async {
    final authService = _FakeAuthService(
      loginError: AuthServiceException(
        'Verifikasi waktu server wajib berhasil sebelum login. Pastikan jaringan/data aktif lalu coba lagi.',
      ),
    );

    await _pumpLoginScreen(tester, authService: authService);

    await tester.enterText(
      find.widgetWithText(TextField, 'Username Pegawai'),
      'pegawai_b',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Password'),
      'password',
    );

    await tester.tap(find.widgetWithText(ElevatedButton, 'MASUK'));
    await tester.pumpAndSettle();

    expect(authService.loginCallCount, 1);
    expect(authService.loginTesterBypassCallCount, 0);
    expect(
      find.text(
        'Verifikasi waktu server wajib berhasil sebelum login. Pastikan jaringan/data aktif lalu coba lagi.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('Lapor Admin button is visible', (tester) async {
    final authService = _FakeAuthService();
    final supabaseClient = _FakeSupabaseClient();

    await _pumpLoginScreenWithSupabase(
      tester,
      authService: authService,
      supabaseClient: supabaseClient,
    );

    expect(find.text('Lapor Admin'), findsOneWidget);
  });

  testWidgets('Lapor Admin dialog shows two options', (tester) async {
    final authService = _FakeAuthService();
    final supabaseClient = _FakeSupabaseClient();
    final mockUrlLauncher = _MockUrlLauncher();
    UrlLauncherPlatform.instance = mockUrlLauncher;

    await _pumpLoginScreenWithSupabase(
      tester,
      authService: authService,
      supabaseClient: supabaseClient,
    );

    await tester.tap(find.text('Lapor Admin'));
    await tester.pumpAndSettle();

    expect(find.text('Lapor via WhatsApp'), findsOneWidget);
    expect(find.text('Lapor via Sistem'), findsOneWidget);
  });

  testWidgets('WhatsApp option launches correct URL', (tester) async {
    final authService = _FakeAuthService();
    final supabaseClient = _FakeSupabaseClient();
    final mockUrlLauncher = _MockUrlLauncher();
    UrlLauncherPlatform.instance = mockUrlLauncher;

    await _pumpLoginScreenWithSupabase(
      tester,
      authService: authService,
      supabaseClient: supabaseClient,
    );

    await tester.tap(find.text('Lapor Admin'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Lapor via WhatsApp'));
    await tester.pumpAndSettle();

    expect(mockUrlLauncher.launchedUrl, isNotNull);
    expect(
      mockUrlLauncher.launchedUrl,
      contains('https://wa.me/6289613256502?text='),
    );
    expect(mockUrlLauncher.launchedUrl, contains('LAPORAN%20KENDALA'));
  });

  testWidgets('Form validation requires uraian min 10 characters', (
    tester,
  ) async {
    final authService = _FakeAuthService();
    final supabaseClient = _FakeSupabaseClient();

    await _pumpLoginScreenWithSupabase(
      tester,
      authService: authService,
      supabaseClient: supabaseClient,
    );

    await tester.tap(find.text('Lapor Admin'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Lapor via Sistem'));
    await tester.pumpAndSettle();

    // Enter short uraian (< 10 chars)
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Uraian Kendala'),
      'short',
    );

    await tester.tap(find.text('Kirim'));
    await tester.pumpAndSettle();

    expect(find.text('Uraian minimal 10 karakter'), findsOneWidget);
    expect(supabaseClient.rpcCallCount, 0);
  });

  testWidgets('Form submission calls pn_insert_laporan with correct params', (
    tester,
  ) async {
    final authService = _FakeAuthService();
    final supabaseClient = _FakeSupabaseClient(
      rpcResponse: {'laporan_id': 'LK-TEST-001', 'status': 'success'},
    );

    await _pumpLoginScreenWithSupabase(
      tester,
      authService: authService,
      supabaseClient: supabaseClient,
    );

    await tester.tap(find.text('Lapor Admin'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Lapor via Sistem'));
    await tester.pumpAndSettle();

    // Fill form
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Nama Pengirim (opsional)'),
      'Test User',
    );
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Kontak (opsional)'),
      '08123456789',
    );
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Uraian Kendala'),
      'This is a valid uraian with more than 10 characters',
    );

    await tester.tap(find.text('Kirim'));
    await tester.pumpAndSettle();

    expect(supabaseClient.rpcCallCount, 1);
    expect(supabaseClient.lastRpcName, 'pn_insert_laporan');
    expect(supabaseClient.lastRpcParams, isNotNull);
    expect(supabaseClient.lastRpcParams!['p_sender_name'], 'Test User');
    expect(supabaseClient.lastRpcParams!['p_contact_info'], '08123456789');
    expect(supabaseClient.lastRpcParams!['p_kategori'], 'Error');
    expect(
      supabaseClient.lastRpcParams!['p_uraian'],
      'This is a valid uraian with more than 10 characters',
    );
  });

  testWidgets('Form shows error on RPC failure', (tester) async {
    final authService = _FakeAuthService();
    final supabaseClient = _FakeSupabaseClient(
      rpcError: Exception('Network error'),
    );

    await _pumpLoginScreenWithSupabase(
      tester,
      authService: authService,
      supabaseClient: supabaseClient,
    );

    await tester.tap(find.text('Lapor Admin'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Lapor via Sistem'));
    await tester.pumpAndSettle();

    await tester.enterText(
      find.widgetWithText(TextFormField, 'Uraian Kendala'),
      'Valid uraian with enough characters',
    );

    await tester.tap(find.text('Kirim'));
    await tester.pumpAndSettle();

    expect(find.textContaining('Gagal mengirim laporan'), findsOneWidget);
  });
}

Future<void> _pumpLoginScreen(
  WidgetTester tester, {
  required AuthService authService,
}) async {
  final supabaseClient = _FakeSupabaseClient();
  
  await tester.pumpWidget(
    MaterialApp(
      home: LoginScreen(
        authService: authService,
        supabaseClient: supabaseClient,
      ),
      routes: {
        '/dashboard': (_) => const Scaffold(body: Text('Dashboard Stub')),
      },
    ),
  );

  await tester.pumpAndSettle();
}

Future<void> _pumpLoginScreenWithSupabase(
  WidgetTester tester, {
  required AuthService authService,
  required dynamic supabaseClient,
}) async {
  await tester.pumpWidget(
    MaterialApp(
      home: LoginScreen(
        authService: authService,
        supabaseClient: supabaseClient,
      ),
      routes: {
        '/dashboard': (_) => const Scaffold(body: Text('Dashboard Stub')),
      },
    ),
  );

  await tester.pumpAndSettle();
}

class _FakeAuthService extends AuthService {
  _FakeAuthService({this.loginResult, this.loginError});

  final AppUser? loginResult;
  final Exception? loginError;

  int loginCallCount = 0;
  int loginTesterBypassCallCount = 0;
  int clearOwnLocalHistoryCallCount = 0;

  String? bypassUsername;
  String? bypassPassword;

  @override
  Future<AppUser?> login(String username, String password) async {
    loginCallCount += 1;
    final error = loginError;
    if (error != null) {
      throw error;
    }
    return loginResult;
  }

  @override
  Future<void> loginTesterBypass({
    required String username,
    required String password,
  }) async {
    loginTesterBypassCallCount += 1;
    bypassUsername = username;
    bypassPassword = password;
  }

  @override
  Future<void> clearOwnLocalHistory() async {
    clearOwnLocalHistoryCallCount += 1;
  }
}

class _FakeSupabaseClient {
  _FakeSupabaseClient({this.rpcResponse, this.rpcError});

  final Map<String, dynamic>? rpcResponse;
  final Exception? rpcError;

  int rpcCallCount = 0;
  String? lastRpcName;
  Map<String, dynamic>? lastRpcParams;

  dynamic rpc(String functionName, {Map<String, dynamic>? params}) {
    rpcCallCount += 1;
    lastRpcName = functionName;
    lastRpcParams = params;

    if (rpcError != null) {
      throw rpcError!;
    }

    return _FakePostgrestFilterBuilder(rpcResponse ?? {});
  }
}

class _FakePostgrestFilterBuilder {
  _FakePostgrestFilterBuilder(this.response);

  final Map<String, dynamic> response;

  Future<Map<String, dynamic>> then(
    dynamic Function(Map<String, dynamic>) onValue,
  ) async {
    return onValue(response);
  }
}

class _MockUrlLauncher extends Fake
    with MockPlatformInterfaceMixin
    implements UrlLauncherPlatform {
  String? launchedUrl;

  @override
  Future<bool> canLaunch(String url) async => true;

  @override
  Future<bool> launch(
    String url, {
    required bool useSafariVC,
    required bool useWebView,
    required bool enableJavaScript,
    required bool enableDomStorage,
    required bool universalLinksOnly,
    required Map<String, String> headers,
    String? webOnlyWindowName,
  }) async {
    launchedUrl = url;
    return true;
  }

  @override
  Future<bool> launchUrl(String url, LaunchOptions options) async {
    launchedUrl = url;
    return true;
  }
}

final Uint8List _onePixelTransparentPng = Uint8List.fromList(<int>[
  0x89,
  0x50,
  0x4E,
  0x47,
  0x0D,
  0x0A,
  0x1A,
  0x0A,
  0x00,
  0x00,
  0x00,
  0x0D,
  0x49,
  0x48,
  0x44,
  0x52,
  0x00,
  0x00,
  0x00,
  0x01,
  0x00,
  0x00,
  0x00,
  0x01,
  0x08,
  0x06,
  0x00,
  0x00,
  0x00,
  0x1F,
  0x15,
  0xC4,
  0x89,
  0x00,
  0x00,
  0x00,
  0x0D,
  0x49,
  0x44,
  0x41,
  0x54,
  0x78,
  0x9C,
  0x63,
  0xF8,
  0xCF,
  0xC0,
  0x00,
  0x00,
  0x03,
  0x01,
  0x01,
  0x00,
  0x18,
  0xDD,
  0x8D,
  0xB1,
  0x00,
  0x00,
  0x00,
  0x00,
  0x49,
  0x45,
  0x4E,
  0x44,
  0xAE,
  0x42,
  0x60,
  0x82,
]);
