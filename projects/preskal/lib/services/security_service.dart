import 'dart:async';
import 'dart:io';
import 'package:geocoding/geocoding.dart';
import 'package:geolocator/geolocator.dart';
import 'package:flutter/services.dart';
import 'package:google_mlkit_face_detection/google_mlkit_face_detection.dart';
import 'package:ntp/ntp.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../utils/constants.dart';

class SecurityService {
  // Singleton pattern
  static final SecurityService _instance = SecurityService._internal();
  static const MethodChannel _deviceTimePolicyChannel = MethodChannel(
    'com.bwskalv.preskalv/device_time_policy',
  );

  factory SecurityService({AutoTimePolicyReader? autoTimePolicyReader}) {
    if (autoTimePolicyReader == null) {
      return _instance;
    }

    return SecurityService._internal(
      autoTimePolicyReader: autoTimePolicyReader,
    );
  }

  SecurityService._internal({AutoTimePolicyReader? autoTimePolicyReader})
    : _autoTimePolicyReader =
          autoTimePolicyReader ?? _defaultAutoTimePolicyReader,
      _faceDetector = FaceDetector(
        options: FaceDetectorOptions(
          enableContours: false,
          enableClassification: false,
          enableTracking: true,
          minFaceSize: kFaceMinWidthRatio,
          performanceMode: FaceDetectorMode.fast,
        ),
      );

  final AutoTimePolicyReader _autoTimePolicyReader;
  final FaceDetector _faceDetector;

  static Future<AutoTimePolicyStatus> _defaultAutoTimePolicyReader() async {
    if (!Platform.isAndroid) {
      return const AutoTimePolicyStatus.unsupported();
    }

    try {
      final bool? isEnabled = await _deviceTimePolicyChannel.invokeMethod<bool>(
        'isAutoDateTimeEnabled',
      );

      if (isEnabled == true) {
        return const AutoTimePolicyStatus.enabled();
      }

      if (isEnabled == false) {
        return const AutoTimePolicyStatus.disabled();
      }
    } catch (_) {
      // Unsupported/non-Android-like behavior stays non-blocking here.
    }

    return const AutoTimePolicyStatus.unsupported();
  }

  /// Get trusted time via NTP, fallback to system time if it fails.
  Future<({DateTime time, bool ntpVerified})> getTrustedNow() async {
    try {
      final DateTime ntpTime = await NTP.now().timeout(
        const Duration(seconds: kNtpTimeoutSeconds),
      );
      return (time: ntpTime, ntpVerified: true);
    } catch (e) {
      // Fallback to system time
      return (time: DateTime.now(), ntpVerified: false);
    }
  }

  Future<void> persistTrustedTimeCheckpoint({
    required DateTime trustedTime,
    DateTime? deviceNow,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    final normalizedTrusted = trustedTime.toUtc();
    final normalizedDevice = (deviceNow ?? DateTime.now()).toUtc();

    await prefs.setString(
      kPrefLastTrustedTimeUtc,
      normalizedTrusted.toIso8601String(),
    );
    await prefs.setString(
      kPrefLastTrustedDeviceTimeUtc,
      normalizedDevice.toIso8601String(),
    );
    await prefs.setString(
      kPrefLastSeenDeviceTimeUtc,
      normalizedDevice.toIso8601String(),
    );
  }

  Future<void> clearTrustedTimeCheckpoint() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(kPrefLastTrustedTimeUtc);
    await prefs.remove(kPrefLastTrustedDeviceTimeUtc);
    await prefs.remove(kPrefLastSeenDeviceTimeUtc);
  }

  Future<TimeIntegrityStatus> evaluateTimeIntegrity({
    required bool ntpVerified,
    DateTime? trustedTime,
    DateTime? deviceNow,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    final currentDeviceTime = (deviceNow ?? DateTime.now()).toUtc();
    final autoTimePolicyStatus = await _autoTimePolicyReader();
    final lastTrustedTime = _parseStoredDateTime(
      prefs.getString(kPrefLastTrustedTimeUtc),
    );
    final lastSeenDeviceTime = _parseStoredDateTime(
      prefs.getString(kPrefLastSeenDeviceTimeUtc),
    );
    final tolerance = const Duration(seconds: kTimeRollbackToleranceSeconds);

    if (autoTimePolicyStatus.isDisabled) {
      return TimeIntegrityStatus(
        hasAnomaly: true,
        failureType: TimeIntegrityFailureType.autoTimeDisabled,
        failureReason:
            'Pengaturan tanggal & waktu otomatis wajib aktif sebelum melanjutkan.',
        lastTrustedTimeUtc: lastTrustedTime,
        lastSeenDeviceTimeUtc: lastSeenDeviceTime,
      );
    }

    if (lastSeenDeviceTime != null &&
        currentDeviceTime.isBefore(lastSeenDeviceTime.subtract(tolerance))) {
      return TimeIntegrityStatus(
        hasAnomaly: true,
        failureType: TimeIntegrityFailureType.rollbackDetected,
        failureReason: kTimeAnomalyMessage,
        lastTrustedTimeUtc: lastTrustedTime,
        lastSeenDeviceTimeUtc: lastSeenDeviceTime,
      );
    }

    if (lastTrustedTime != null &&
        currentDeviceTime.isBefore(lastTrustedTime.subtract(tolerance))) {
      return TimeIntegrityStatus(
        hasAnomaly: true,
        failureType: TimeIntegrityFailureType.rollbackDetected,
        failureReason: kTimeAnomalyMessage,
        lastTrustedTimeUtc: lastTrustedTime,
        lastSeenDeviceTimeUtc: lastSeenDeviceTime,
      );
    }

    if (ntpVerified && trustedTime != null) {
      await persistTrustedTimeCheckpoint(
        trustedTime: trustedTime,
        deviceNow: currentDeviceTime,
      );
      return TimeIntegrityStatus(
        hasAnomaly: false,
        lastTrustedTimeUtc: trustedTime.toUtc(),
        lastSeenDeviceTimeUtc: currentDeviceTime,
      );
    }

    if (lastSeenDeviceTime == null ||
        currentDeviceTime.isAfter(lastSeenDeviceTime)) {
      await prefs.setString(
        kPrefLastSeenDeviceTimeUtc,
        currentDeviceTime.toIso8601String(),
      );
    }

    return TimeIntegrityStatus(
      hasAnomaly: false,
      lastTrustedTimeUtc: lastTrustedTime,
      lastSeenDeviceTimeUtc: currentDeviceTime,
    );
  }

  DateTime? _parseStoredDateTime(String? raw) {
    if (raw == null || raw.isEmpty) return null;
    return DateTime.tryParse(raw)?.toUtc();
  }

  /// Get current location, detect if mocked, and resolve address.
  Future<({Position position, String address, bool isMocked})>
  getLockedLocation() async {
    bool serviceEnabled;
    LocationPermission permission;

    serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      return Future.error('Location services are disabled.');
    }

    permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
      if (permission == LocationPermission.denied) {
        return Future.error('Location permissions are denied');
      }
    }

    if (permission == LocationPermission.deniedForever) {
      return Future.error(
        'Location permissions are permanently denied, we cannot request permissions.',
      );
    }

    final Position position = await Geolocator.getCurrentPosition(
      locationSettings: const LocationSettings(
        accuracy: LocationAccuracy.high,
        distanceFilter: 0,
      ),
    );

    String address = "Unknown Address";
    try {
      final List<Placemark> placemarks = await placemarkFromCoordinates(
        position.latitude,
        position.longitude,
      );
      if (placemarks.isNotEmpty) {
        final Placemark place = placemarks.first;
        address =
            "${place.street}, ${place.subLocality}, ${place.locality}, ${place.postalCode}, ${place.country}";
      }
    } catch (e) {
      address =
          "Address unavailable (${position.latitude}, ${position.longitude})";
    }

    return (position: position, address: address, isMocked: position.isMocked);
  }

  /// Process InputImage and return detailed face readiness metrics.
  Future<FaceDetectionResult> assessFace(
    InputImage inputImage, {
    int minimumQualityScore = kFaceMinimumQualityScore,
  }) async {
    try {
      final resolvedMinimumQualityScore = normalizeFaceMinimumQualityScore(
        minimumQualityScore,
      );
      final List<Face> faces = await _faceDetector.processImage(inputImage);
      if (faces.isEmpty) {
        return FaceDetectionResult.noFace(
          minimumQualityScore: resolvedMinimumQualityScore,
        );
      }

      if (faces.length > 1) {
        return FaceDetectionResult(
          faceCount: faces.length,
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
          minimumQualityScore: resolvedMinimumQualityScore,
          failureReason:
              'Pastikan hanya satu wajah berada di dalam bingkai kamera.',
        );
      }

      final face = faces.first;
      final Size? frameSize = inputImage.metadata?.size;
      final double frameWidth = frameSize?.width ?? 0;
      final double frameHeight = frameSize?.height ?? 0;
      final bool canMeasureBounds = frameWidth > 0 && frameHeight > 0;

      final double? widthRatio = canMeasureBounds
          ? face.boundingBox.width / frameWidth
          : null;
      final double? heightRatio = canMeasureBounds
          ? face.boundingBox.height / frameHeight
          : null;
      final double? centerXRatio = canMeasureBounds
          ? face.boundingBox.center.dx / frameWidth
          : null;
      final double? centerYRatio = canMeasureBounds
          ? face.boundingBox.center.dy / frameHeight
          : null;
      final double yawDegrees = face.headEulerAngleY?.abs() ?? 0;
      final double pitchDegrees = face.headEulerAngleX?.abs() ?? 0;
      final double rollDegrees = face.headEulerAngleZ?.abs() ?? 0;

      final bool isFaceLargeEnough =
          !canMeasureBounds ||
          ((widthRatio ?? 0) >= kFaceMinWidthRatio &&
              (heightRatio ?? 0) >= kFaceMinHeightRatio);
      final bool isCenteredEnough =
          !canMeasureBounds ||
          (((centerXRatio ?? 0.5) - 0.5).abs() <= kFaceCenterToleranceRatio &&
              ((centerYRatio ?? 0.5) - 0.5).abs() <=
                  kFaceCenterToleranceRatio);
      final bool isFacingForwardEnough =
          yawDegrees <= kFaceMaxYawDegrees &&
          pitchDegrees <= kFaceMaxPitchDegrees &&
          rollDegrees <= kFaceMaxRollDegrees;
      final double sizeQuality = !canMeasureBounds
          ? 1
          : ((((widthRatio ?? 0) / kFaceMinWidthRatio).clamp(0.0, 1.0) as num) +
                  (((heightRatio ?? 0) / kFaceMinHeightRatio).clamp(0.0, 1.0)
                      as num)) /
              2;
      final double centerQuality = !canMeasureBounds
          ? 1
          : ((((1 -
                                  (((centerXRatio ?? 0.5) - 0.5).abs() /
                                      kFaceCenterToleranceRatio))
                              .clamp(0.0, 1.0)
                          as num) +
                      ((1 -
                                      (((centerYRatio ?? 0.5) - 0.5).abs() /
                                          kFaceCenterToleranceRatio))
                                  .clamp(0.0, 1.0)
                              as num)) /
                  2)
              .toDouble();
      final double poseQuality = ((((1 - (yawDegrees / kFaceMaxYawDegrees))
                              .clamp(0.0, 1.0)
                          as num) +
                      ((1 - (pitchDegrees / kFaceMaxPitchDegrees))
                              .clamp(0.0, 1.0)
                          as num) +
                      ((1 - (rollDegrees / kFaceMaxRollDegrees))
                              .clamp(0.0, 1.0)
                          as num)) /
                  3)
              .toDouble();
      final int qualityScore = (20 +
              20 +
              (sizeQuality * 25) +
              (centerQuality * 20) +
              (poseQuality * 15))
          .round()
          .clamp(0, 100);
      final bool isQualityEnough =
          qualityScore >= resolvedMinimumQualityScore;

      String? failureReason;
      if (!isQualityEnough) {
        failureReason =
            'Kualitas wajah $qualityScore%, minimal $resolvedMinimumQualityScore%. Dekatkan wajah sedikit lagi dan posisikan tetap rapi di tengah kamera.';
      }

      return FaceDetectionResult(
        faceCount: 1,
        facePresent: true,
        isSingleFace: true,
        isFaceLargeEnough: isFaceLargeEnough,
        isCenteredEnough: isCenteredEnough,
        isFacingForwardEnough: isFacingForwardEnough,
        trackingId: face.trackingId,
        widthRatio: widthRatio,
        heightRatio: heightRatio,
        centerXRatio: centerXRatio,
        centerYRatio: centerYRatio,
        yawDegrees: yawDegrees,
        pitchDegrees: pitchDegrees,
        rollDegrees: rollDegrees,
        minimumQualityScore: resolvedMinimumQualityScore,
        qualityScore: qualityScore,
        failureReason: failureReason,
      );
    } catch (e) {
      return FaceDetectionResult.error(
        minimumQualityScore: normalizeFaceMinimumQualityScore(minimumQualityScore),
      );
    }
  }

  /// Backward-compatible helper for callers that only need presence.
  Future<bool> detectFace(InputImage inputImage) async {
    final assessment = await assessFace(inputImage);
    return assessment.facePresent;
  }

  /// Dispose resources
  void dispose() {
    _faceDetector.close();
  }
}

class FaceDetectionResult {
  const FaceDetectionResult({
    required this.faceCount,
    required this.facePresent,
    required this.isSingleFace,
    required this.isFaceLargeEnough,
    required this.isCenteredEnough,
    required this.isFacingForwardEnough,
    required this.trackingId,
    required this.widthRatio,
    required this.heightRatio,
    required this.centerXRatio,
    required this.centerYRatio,
    required this.yawDegrees,
    required this.pitchDegrees,
    required this.rollDegrees,
    this.minimumQualityScore = kFaceMinimumQualityScore,
    this.qualityScore = 0,
    this.failureReason,
  });

  const FaceDetectionResult.noFace({
    this.minimumQualityScore = kFaceMinimumQualityScore,
  })
    : faceCount = 0,
      facePresent = false,
      isSingleFace = false,
      isFaceLargeEnough = false,
      isCenteredEnough = false,
      isFacingForwardEnough = false,
      trackingId = null,
      widthRatio = null,
      heightRatio = null,
      centerXRatio = null,
      centerYRatio = null,
      yawDegrees = null,
      pitchDegrees = null,
      rollDegrees = null,
      qualityScore = 0,
      failureReason = 'Wajah belum terdeteksi. Arahkan kamera ke wajah Anda.';

  const FaceDetectionResult.error({
    this.minimumQualityScore = kFaceMinimumQualityScore,
  })
    : faceCount = 0,
      facePresent = false,
      isSingleFace = false,
      isFaceLargeEnough = false,
      isCenteredEnough = false,
      isFacingForwardEnough = false,
      trackingId = null,
      widthRatio = null,
      heightRatio = null,
      centerXRatio = null,
      centerYRatio = null,
      yawDegrees = null,
      pitchDegrees = null,
      rollDegrees = null,
      qualityScore = 0,
      failureReason =
          'Deteksi wajah sedang memproses ulang. Arahkan wajah ke kamera.';

  const FaceDetectionResult.ready({
    this.trackingId,
    this.widthRatio,
    this.heightRatio,
    this.centerXRatio,
    this.centerYRatio,
    this.yawDegrees,
    this.pitchDegrees,
    this.rollDegrees,
    this.minimumQualityScore = kFaceMinimumQualityScore,
    this.qualityScore = 100,
  }) : faceCount = 1,
        facePresent = true,
        isSingleFace = true,
        isFaceLargeEnough = true,
       isCenteredEnough = true,
       isFacingForwardEnough = true,
       failureReason = null;

  final int faceCount;
  final bool facePresent;
  final bool isSingleFace;
  final bool isFaceLargeEnough;
  final bool isCenteredEnough;
  final bool isFacingForwardEnough;
  final int? trackingId;
  final double? widthRatio;
  final double? heightRatio;
  final double? centerXRatio;
  final double? centerYRatio;
  final double? yawDegrees;
  final double? pitchDegrees;
  final double? rollDegrees;
  final int minimumQualityScore;
  final int qualityScore;
  final String? failureReason;

  bool get isQualityEnough => qualityScore >= minimumQualityScore;

  bool get passesSingleFrame =>
      facePresent && isSingleFace && isQualityEnough;

  bool get passesCaptureThreshold =>
      facePresent && isSingleFace && isQualityEnough;
}

/// A class to check capture readiness and surface failure reasons.
class CaptureReadiness {
  final bool locationValid;
  final bool notMocked;
  final bool timeVerified;
  final bool timeSafe;
  final bool facePresent;
  final bool withinRadius;
  final String? failureReason;

  CaptureReadiness({
    required this.locationValid,
    required this.notMocked,
    required this.timeVerified,
    required this.timeSafe,
    required this.facePresent,
    required this.withinRadius,
    this.failureReason,
  });

  bool get isReady =>
      locationValid &&
      notMocked &&
      timeVerified &&
      timeSafe &&
      facePresent &&
      withinRadius;

  static Future<CaptureReadiness> check({
    required FaceDetectionResult faceResult,
    required bool faceStable,
    Position? position,
    bool? ntpVerified,
    bool timeSafe = true,
    String? timeFailureReason,
    bool withinRadius = true,
    String? radiusFailureReason,
  }) async {
    List<String> failures = [];

    if (position == null) {
      failures.add("Location data missing");
    } else if (position.isMocked) {
      failures.add("Mocked location detected");
    }

      if (!faceResult.facePresent) {
        failures.add(faceResult.failureReason ?? 'Wajah belum terdeteksi');
      } else if (!faceResult.isSingleFace) {
        failures.add('Pastikan hanya satu wajah terlihat di kamera.');
      } else if (!faceResult.isFaceLargeEnough) {
        failures.add('Dekatkan wajah hingga terlihat penuh di kamera.');
      } else if (!faceResult.isQualityEnough) {
        failures.add(
          faceResult.failureReason ??
              'Kualitas wajah belum memenuhi batas minimal.',
        );
      }

    if (!withinRadius) {
      failures.add(radiusFailureReason ?? 'Di luar radius kerja');
    }

    if (!(ntpVerified ?? false)) {
      failures.add(
        'Waktu server belum terverifikasi. Pastikan jaringan/data aktif agar waktu NTP berhasil didapat sebelum absen.',
      );
    }

    if (!timeSafe) {
      failures.add(timeFailureReason ?? kTimeAnomalyMessage);
    }

    // NTP failure is a flag but might not be a hard block per policy requirements
    // unless specified. The prompt says "trusted time was obtained (or gracefully flagged per policy)".
    // I'll include it in readiness if we want strict NTP, but "isReady" logic above
    // follows "location is valid and not mocked, and face is present".

    return CaptureReadiness(
      locationValid: position != null,
      notMocked: position != null && !position.isMocked,
      timeVerified: ntpVerified ?? false,
      timeSafe: timeSafe,
      facePresent: faceResult.passesCaptureThreshold,
      withinRadius: withinRadius,
      failureReason: failures.isEmpty ? null : failures.join(", "),
    );
  }
}

typedef AutoTimePolicyReader = Future<AutoTimePolicyStatus> Function();

class TimeIntegrityStatus {
  const TimeIntegrityStatus({
    required this.hasAnomaly,
    this.failureType = TimeIntegrityFailureType.none,
    this.failureReason,
    this.lastTrustedTimeUtc,
    this.lastSeenDeviceTimeUtc,
  });

  final bool hasAnomaly;
  final TimeIntegrityFailureType failureType;
  final String? failureReason;
  final DateTime? lastTrustedTimeUtc;
  final DateTime? lastSeenDeviceTimeUtc;

  bool get hasTrustedCheckpoint => lastTrustedTimeUtc != null;
  bool get hasPolicyFailure =>
      failureType == TimeIntegrityFailureType.autoTimeDisabled;
}

class AutoTimePolicyStatus {
  const AutoTimePolicyStatus._(this.state);

  const AutoTimePolicyStatus.enabled() : this._(AutoTimePolicyState.enabled);
  const AutoTimePolicyStatus.disabled() : this._(AutoTimePolicyState.disabled);
  const AutoTimePolicyStatus.unsupported()
    : this._(AutoTimePolicyState.unsupported);

  final AutoTimePolicyState state;

  bool get isDisabled => state == AutoTimePolicyState.disabled;
}

enum AutoTimePolicyState { enabled, disabled, unsupported }

enum TimeIntegrityFailureType { none, rollbackDetected, autoTimeDisabled }
