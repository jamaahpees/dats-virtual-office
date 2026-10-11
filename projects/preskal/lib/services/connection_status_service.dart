import 'package:aplikasiabsensi/services/security_service.dart';
import 'upload_service.dart';

enum AppConnectionTier { online, degraded, offline }

class AppConnectionStatus {
  const AppConnectionStatus({
    required this.tier,
    required this.ntpVerified,
    required this.backendReachable,
  });

  final AppConnectionTier tier;
  final bool ntpVerified;
  final bool backendReachable;

  String get label {
    switch (tier) {
      case AppConnectionTier.online:
        return 'Online';
      case AppConnectionTier.degraded:
        return 'Degraded (NTP only)';
      case AppConnectionTier.offline:
        return 'Offline';
    }
  }

  String get description {
    switch (tier) {
      case AppConnectionTier.online:
        return 'Koneksi stabil untuk verifikasi waktu dan upload data.';
      case AppConnectionTier.degraded:
        return 'Koneksi hanya cukup untuk verifikasi waktu NTP. Upload bisa tertunda dan disinkronkan kemudian.';
      case AppConnectionTier.offline:
        return 'Koneksi data tidak tersedia. Sistem mengandalkan checkpoint waktu terakhir.';
    }
  }
}

class ConnectionStatusService {
  ConnectionStatusService({
    SecurityService? securityService,
    UploadService? uploadService,
    Future<({DateTime time, bool ntpVerified})> Function()? trustedNowLoader,
  }) : _securityService = securityService ?? SecurityService(),
       _uploadService = uploadService ?? UploadService(),
       _trustedNowLoader = trustedNowLoader;

  final SecurityService _securityService;
  final UploadService _uploadService;
  final Future<({DateTime time, bool ntpVerified})> Function()?
  _trustedNowLoader;

  Future<AppConnectionStatus> getCurrentStatus({
    required int pendingSyncCount,
  }) async {
    final timeData =
        await (_trustedNowLoader?.call() ?? _securityService.getTrustedNow());
    
    // Check if device can actually reach the backend API (Webhook/Supabase)
    final backendReachable = await _uploadService.canReachUploadBackend();

    if (!timeData.ntpVerified && !backendReachable) {
      return const AppConnectionStatus(
        tier: AppConnectionTier.offline,
        ntpVerified: false,
        backendReachable: false,
      );
    }

    if (!backendReachable) {
      return const AppConnectionStatus(
        tier: AppConnectionTier.degraded,
        ntpVerified: true,
        backendReachable: false,
      );
    }

    if (!timeData.ntpVerified) {
      return const AppConnectionStatus(
        tier: AppConnectionTier.degraded,
        ntpVerified: false,
        backendReachable: true,
      );
    }

    return const AppConnectionStatus(
      tier: AppConnectionTier.online,
      ntpVerified: true,
      backendReachable: true,
    );
  }
}
