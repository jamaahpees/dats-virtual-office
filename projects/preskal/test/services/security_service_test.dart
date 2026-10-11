import 'package:aplikasiabsensi/services/security_service.dart';
import 'package:aplikasiabsensi/utils/constants.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  late SecurityService securityService;

  Future<AutoTimePolicyStatus> autoTimeEnabled() async =>
      const AutoTimePolicyStatus.enabled();

  Future<AutoTimePolicyStatus> autoTimeDisabled() async =>
      const AutoTimePolicyStatus.disabled();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
    securityService = SecurityService(autoTimePolicyReader: autoTimeEnabled);
  });

  test('stores trusted checkpoint when verified time is available', () async {
    final trusted = DateTime.utc(2026, 4, 3, 10, 0, 0);
    final deviceNow = DateTime.utc(2026, 4, 3, 10, 0, 5);

    final result = await securityService.evaluateTimeIntegrity(
      ntpVerified: true,
      trustedTime: trusted,
      deviceNow: deviceNow,
    );

    final prefs = await SharedPreferences.getInstance();
    expect(result.hasAnomaly, isFalse);
    expect(prefs.getString(kPrefLastTrustedTimeUtc), trusted.toIso8601String());
    expect(
      prefs.getString(kPrefLastSeenDeviceTimeUtc),
      deviceNow.toIso8601String(),
    );
  });

  test('detects rollback before persisting replacement checkpoint', () async {
    final originalTrusted = DateTime.utc(2026, 4, 3, 10, 0, 0);
    final originalDevice = DateTime.utc(2026, 4, 3, 10, 5, 0);
    await securityService.persistTrustedTimeCheckpoint(
      trustedTime: originalTrusted,
      deviceNow: originalDevice,
    );

    final replacementTrusted = DateTime.utc(2026, 4, 3, 10, 6, 0);
    final rollbackDevice = DateTime.utc(2026, 4, 3, 9, 58, 0);

    final result = await securityService.evaluateTimeIntegrity(
      ntpVerified: true,
      trustedTime: replacementTrusted,
      deviceNow: rollbackDevice,
    );

    final prefs = await SharedPreferences.getInstance();
    expect(result.hasAnomaly, isTrue);
    expect(result.failureType, TimeIntegrityFailureType.rollbackDetected);
    expect(result.failureReason, kTimeAnomalyMessage);
    expect(
      prefs.getString(kPrefLastTrustedTimeUtc),
      originalTrusted.toIso8601String(),
    );
    expect(
      prefs.getString(kPrefLastSeenDeviceTimeUtc),
      originalDevice.toIso8601String(),
    );
  });

  test('forward time with ntpVerified true remains valid', () async {
    final trusted = DateTime.utc(2026, 4, 3, 10, 0, 0);
    await securityService.persistTrustedTimeCheckpoint(
      trustedTime: trusted,
      deviceNow: DateTime.utc(2026, 4, 3, 10, 2, 0),
    );

    final updatedTrusted = DateTime.utc(2026, 4, 3, 10, 3, 0);
    final updatedDevice = DateTime.utc(2026, 4, 3, 10, 3, 30);

    final result = await securityService.evaluateTimeIntegrity(
      ntpVerified: true,
      trustedTime: updatedTrusted,
      deviceNow: updatedDevice,
    );

    final prefs = await SharedPreferences.getInstance();
    expect(result.hasAnomaly, isFalse);
    expect(result.failureType, TimeIntegrityFailureType.none);
    expect(result.lastTrustedTimeUtc, updatedTrusted);
    expect(
      prefs.getString(kPrefLastTrustedTimeUtc),
      updatedTrusted.toIso8601String(),
    );
    expect(
      prefs.getString(kPrefLastSeenDeviceTimeUtc),
      updatedDevice.toIso8601String(),
    );
  });

  test(
    'auto time disabled blocks integrity check and prevents persistence',
    () async {
      final blockingService = SecurityService(
        autoTimePolicyReader: autoTimeDisabled,
      );
      final trusted = DateTime.utc(2026, 4, 3, 10, 0, 0);
      final deviceNow = DateTime.utc(2026, 4, 3, 10, 0, 5);

      final result = await blockingService.evaluateTimeIntegrity(
        ntpVerified: true,
        trustedTime: trusted,
        deviceNow: deviceNow,
      );

      final prefs = await SharedPreferences.getInstance();
      expect(result.hasAnomaly, isTrue);
      expect(result.hasPolicyFailure, isTrue);
      expect(result.failureType, TimeIntegrityFailureType.autoTimeDisabled);
      expect(result.failureReason, contains('otomatis wajib aktif'));
      expect(prefs.getString(kPrefLastTrustedTimeUtc), isNull);
      expect(prefs.getString(kPrefLastSeenDeviceTimeUtc), isNull);
    },
  );

  test('capture readiness requires NTP verification', () async {
    final readiness = await CaptureReadiness.check(
      faceResult: const FaceDetectionResult.ready(),
      faceStable: true,
      position: null,
      ntpVerified: false,
      timeSafe: true,
      withinRadius: true,
    );

    expect(readiness.isReady, isFalse);
    expect(
      readiness.failureReason,
      contains('Waktu server belum terverifikasi'),
    );
  });

  test('capture readiness blocks multiple faces in frame', () async {
    final readiness = await CaptureReadiness.check(
      faceResult: const FaceDetectionResult(
        faceCount: 2,
        facePresent: true,
        isSingleFace: false,
        isFaceLargeEnough: false,
        isCenteredEnough: false,
        isFacingForwardEnough: false,
        trackingId: null,
        widthRatio: null,
        heightRatio: null,
        centerXRatio: null,
        centerYRatio: null,
        yawDegrees: null,
        pitchDegrees: null,
        rollDegrees: null,
        failureReason: 'Pastikan hanya satu wajah berada di dalam bingkai kamera.',
      ),
      faceStable: false,
      position: null,
      ntpVerified: true,
      timeSafe: true,
      withinRadius: true,
    );

    expect(readiness.isReady, isFalse);
    expect(readiness.failureReason, contains('hanya satu wajah'));
  });

  test('capture readiness no longer blocks unstable face when quality is sufficient', () async {
    final readiness = await CaptureReadiness.check(
      faceResult: const FaceDetectionResult.ready(
        trackingId: 7,
        widthRatio: 0.28,
        heightRatio: 0.38,
        centerXRatio: 0.5,
        centerYRatio: 0.5,
      ),
      faceStable: false,
      position: null,
      ntpVerified: true,
      timeSafe: true,
      withinRadius: true,
    );

    expect(readiness.isReady, isFalse);
    expect(readiness.failureReason, contains('Location data missing'));
    expect(readiness.failureReason, isNot(contains('Tahan wajah tetap stabil')));
  });

  test('capture readiness surfaces low face quality when threshold is higher', () async {
    final readiness = await CaptureReadiness.check(
      faceResult: const FaceDetectionResult.ready(
        trackingId: 7,
        widthRatio: 0.28,
        heightRatio: 0.38,
        centerXRatio: 0.5,
        centerYRatio: 0.5,
        qualityScore: 65,
        minimumQualityScore: 70,
      ),
      faceStable: true,
      position: null,
      ntpVerified: true,
      timeSafe: true,
      withinRadius: true,
    );

    expect(readiness.isReady, isFalse);
    expect(readiness.failureReason, contains('Kualitas wajah belum memenuhi'));
  });
}
