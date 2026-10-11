import 'package:aplikasiabsensi/services/connection_status_service.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('online when ntp verified and no pending sync', () async {
    final service = ConnectionStatusService(
      trustedNowLoader: () async =>
          (time: DateTime.utc(2026, 4, 3, 10), ntpVerified: true),
    );

    final result = await service.getCurrentStatus(pendingSyncCount: 0);

    expect(result.tier, AppConnectionTier.online);
    expect(result.label, 'Online');
  });

  test('degraded when ntp verified but pending sync exists', () async {
    final service = ConnectionStatusService(
      trustedNowLoader: () async =>
          (time: DateTime.utc(2026, 4, 3, 10), ntpVerified: true),
    );

    final result = await service.getCurrentStatus(pendingSyncCount: 2);

    expect(result.tier, AppConnectionTier.degraded);
    expect(result.label, 'Degraded (NTP only)');
  });

  test('offline when ntp is not verified', () async {
    final service = ConnectionStatusService(
      trustedNowLoader: () async =>
          (time: DateTime.utc(2026, 4, 3, 10), ntpVerified: false),
    );

    final result = await service.getCurrentStatus(pendingSyncCount: 0);

    expect(result.tier, AppConnectionTier.offline);
    expect(result.label, 'Offline');
  });
}
