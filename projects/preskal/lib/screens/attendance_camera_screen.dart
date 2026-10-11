import 'dart:async';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:camera/camera.dart';
import 'package:google_mlkit_face_detection/google_mlkit_face_detection.dart';
import 'package:geolocator/geolocator.dart';
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/user_work_location.dart';
import '../services/face_validation_settings_service.dart';
import '../services/security_service.dart';
import '../services/profile_service.dart';
import '../services/connection_status_service.dart';
import '../utils/watermark_helper.dart';
import '../models/attendance_payload.dart';
import '../utils/constants.dart';
import 'package:native_exif/native_exif.dart';

class AttendanceCameraScreen extends StatefulWidget {
  final String attendanceType; // 'masuk' or 'pulang' or 'monitoring'

  const AttendanceCameraScreen({super.key, required this.attendanceType});

  @override
  State<AttendanceCameraScreen> createState() => _AttendanceCameraScreenState();
}

class _AttendanceCameraScreenState extends State<AttendanceCameraScreen> {
  CameraController? _controller;
  final SecurityService _securityService = SecurityService();
  final FaceValidationSettingsService _faceValidationSettingsService =
      FaceValidationSettingsService();
  final ProfileService _profileService = ProfileService();
  final ConnectionStatusService _connectionStatusService = ConnectionStatusService();

  bool _isCameraInitialized = false;
  bool _isProcessingFrame = false;
  bool _isTakingPicture = false;

  // Security/Readiness State
  CaptureReadiness? _readiness;
  Position? _currentPosition;
  String _address = "Fetching location...";
  DateTime? _trustedTime;
  bool _ntpVerified = false;
  bool _trustedCheckpointAvailable = false;
  bool _timeAnomalyDetected = false;
  String? _timeAnomalyReason;
  FaceDetectionResult _faceDetection = const FaceDetectionResult.noFace();
  FaceDetectionResult? _lastQualifiedFace;
  int _stableFaceFrames = 0;
  int _minimumFaceQualityScore = kFaceMinimumQualityScore;
  String _profileName = '-';
  String _identityLabel = '-';
  String _workLocation = '-';
  String _snvt = '-';
  String _profileJabatan = '-';
  String _profileStatusPegawai = '-';
  bool _isTesterUser = false;
  String _userRole = 'pegawai';
  double? _workLat;
  double? _workLng;
  int _workRadiusMeters = 100;
  double? _distanceToWorkMeters;
  List<UserWorkLocation> _allowedWorkLocations = const [];

  // Connection State
  bool _isOnline = false;

  Timer? _locationTimer;

  bool get _faceDetected => _faceDetection.facePresent;

  bool get _faceStable => _stableFaceFrames >= kRequiredStableFaceFrames;

  @override
  void initState() {
    super.initState();
    _initializeCamera();
    _startSecurityChecks();
    _loadProfileOverlay();
    _loadUserSecurityPolicy();
    _loadFaceValidationSettings();
  }

  Future<void> _loadProfileOverlay() async {
    final profile = await _profileService.loadProfile();
    if (!mounted) return;
    setState(() {
      _profileName = profile.name.trim().isEmpty ? '-' : profile.name.trim();
      final identityValue = profile.identityNumber.trim().isEmpty
          ? '-'
          : profile.identityNumber.trim();
      _identityLabel = '${profile.identityType.toUpperCase()}: $identityValue';
      _workLocation = profile.workLocation.trim().isEmpty
          ? '-'
          : profile.workLocation.trim();
      _snvt = profile.snvt.trim().isEmpty ? '-' : profile.snvt.trim();
      _profileJabatan = profile.jabatan.trim().isEmpty
          ? '-'
          : profile.jabatan.trim();
      _profileStatusPegawai = profile.statusPegawai.trim().isEmpty
          ? '-'
          : profile.statusPegawai.trim();
    });
  }

  Future<void> _loadUserSecurityPolicy() async {
    final prefs = await SharedPreferences.getInstance();
    final allowedWorkLocations = await _profileService.loadOwnWorkLocations();

    // Check connection status
    final connectionStatus = await _connectionStatusService.getCurrentStatus(
      pendingSyncCount: 0,
    );

    if (!mounted) return;

    setState(() {
      _isTesterUser = prefs.getBool(kPrefIsTester) ?? false;
      _userRole = prefs.getString(kPrefUserRole) ?? 'pegawai';
      _workLat = prefs.getDouble(kPrefUserWorkLat);
      _workLng = prefs.getDouble(kPrefUserWorkLng);
      _workRadiusMeters = prefs.getInt(kPrefUserWorkRadiusMeters) ?? 100;
      _allowedWorkLocations = allowedWorkLocations.where((item) => item.isActive).toList(growable: false);
      _isOnline = connectionStatus.tier == AppConnectionTier.online;
    });

    await _updateReadiness();
  }

  Future<void> _loadFaceValidationSettings() async {
    final minimumFaceQualityScore =
        await _faceValidationSettingsService.loadResolvedMinimumQualityScore();
    if (!mounted) return;

    setState(() {
      _minimumFaceQualityScore = minimumFaceQualityScore;
    });
  }

  Future<void> _initializeCamera() async {
    final cameras = await availableCameras();
    // Use front camera for attendance
    final frontCamera = cameras.firstWhere(
      (camera) => camera.lensDirection == CameraLensDirection.front,
      orElse: () => cameras.first,
    );

    _controller = CameraController(
      frontCamera,
      ResolutionPreset.max,
      enableAudio: false,
      imageFormatGroup: Platform.isAndroid
          ? ImageFormatGroup.nv21
          : ImageFormatGroup.bgra8888,
    );

    try {
      await _controller!.initialize();
      if (!mounted) return;

      setState(() => _isCameraInitialized = true);
      _startImageStream();
    } catch (e) {
      debugPrint('Error initializing camera: $e');
    }
  }

  void _startImageStream() {
    if (_controller == null || !_controller!.value.isInitialized) return;

    _controller!.startImageStream((CameraImage image) async {
      if (_isProcessingFrame || _isTakingPicture) return;
      _isProcessingFrame = true;

        try {
          final InputImage inputImage = _inputImageFromCameraImage(image);
          final FaceDetectionResult faceDetection = await _securityService
            .assessFace(
              inputImage,
              minimumQualityScore: _minimumFaceQualityScore,
            );

        if (mounted) {
          setState(() {
            _applyFaceDetection(faceDetection);
            _updateReadiness();
          });
        }
      } catch (e) {
        debugPrint('Error detecting face: $e');
      } finally {
        _isProcessingFrame = false;
      }
    });
  }

  void _applyFaceDetection(FaceDetectionResult nextDetection) {
    _faceDetection = nextDetection;

    if (!nextDetection.passesSingleFrame) {
      _stableFaceFrames = 0;
      _lastQualifiedFace = null;
      return;
    }

    final previous = _lastQualifiedFace;
    final bool sameTracking = previous == null ||
        previous.trackingId == null ||
        nextDetection.trackingId == null ||
        previous.trackingId == nextDetection.trackingId;
    final bool centerStable = previous == null ||
        previous.centerXRatio == null ||
        previous.centerYRatio == null ||
        nextDetection.centerXRatio == null ||
        nextDetection.centerYRatio == null ||
        ((previous.centerXRatio! - nextDetection.centerXRatio!).abs() <=
                kFaceStabilityCenterDeltaRatio &&
            (previous.centerYRatio! - nextDetection.centerYRatio!).abs() <=
                kFaceStabilityCenterDeltaRatio);
    final bool sizeStable = previous == null ||
        previous.widthRatio == null ||
        previous.heightRatio == null ||
        nextDetection.widthRatio == null ||
        nextDetection.heightRatio == null ||
        ((previous.widthRatio! - nextDetection.widthRatio!).abs() <=
                kFaceStabilitySizeDeltaRatio &&
            (previous.heightRatio! - nextDetection.heightRatio!).abs() <=
                kFaceStabilitySizeDeltaRatio);

    if (sameTracking && centerStable && sizeStable) {
      _stableFaceFrames += 1;
    } else {
      _stableFaceFrames = 1;
    }

    _lastQualifiedFace = nextDetection;
  }

  InputImage _inputImageFromCameraImage(CameraImage image) {
    final sensorOrientation = _controller!.description.sensorOrientation;
    final InputImageRotation rotation =
        InputImageRotationValue.fromRawValue(sensorOrientation) ??
        InputImageRotation.rotation0deg;
    final InputImageFormat format =
        InputImageFormatValue.fromRawValue(image.format.raw) ??
        InputImageFormat.nv21;

    final plane = image.planes.first;

    return InputImage.fromBytes(
      bytes: plane.bytes,
      metadata: InputImageMetadata(
        size: Size(image.width.toDouble(), image.height.toDouble()),
        rotation: rotation,
        format: format,
        bytesPerRow: plane.bytesPerRow,
      ),
    );
  }

  Future<void> _startSecurityChecks() async {
    // Initial check
    await _performSecurityCheck();

    // Periodically update location/time
    _locationTimer = Timer.periodic(const Duration(seconds: 10), (timer) {
      _performSecurityCheck();
    });
  }

  Future<void> _performSecurityCheck() async {
    try {
      final locData = await _securityService.getLockedLocation();
      final timeData = await _securityService.getTrustedNow();
      final timeIntegrity = await _securityService.evaluateTimeIntegrity(
        ntpVerified: timeData.ntpVerified,
        trustedTime: timeData.time,
      );
      final effectiveTrustedTimeAvailable =
          timeData.ntpVerified || timeIntegrity.hasTrustedCheckpoint;

      if (mounted) {
        setState(() {
          _currentPosition = locData.position;
          _address = locData.address;
          _trustedTime = timeData.time;
          _ntpVerified = timeData.ntpVerified;
          _trustedCheckpointAvailable = effectiveTrustedTimeAvailable;
          _timeAnomalyDetected = timeIntegrity.hasAnomaly;
          _timeAnomalyReason = timeIntegrity.failureReason;
          _updateReadiness();
        });
      }
    } catch (e) {
      debugPrint('Security check error: $e');
    }
  }

  Future<void> _updateReadiness() async {
    bool withinRadius = true;
    String? radiusFailureReason;
    double? nearestDistance;

    final isAdmin = _userRole.toLowerCase() == 'admin';
    if (!_isTesterUser && !isAdmin) {
      // Use multi-location data when available (fresh or cached), fallback to single cached location
      final useMultiLocations = _allowedWorkLocations.isNotEmpty;

      if (_currentPosition != null && useMultiLocations) {
        // Use multi-location data (fresh from server or cached for offline)
        withinRadius = false;
        for (final location in _allowedWorkLocations) {
          final distance = Geolocator.distanceBetween(
            _currentPosition!.latitude,
            _currentPosition!.longitude,
            location.latitude,
            location.longitude,
          );
          if (nearestDistance == null || distance < nearestDistance) {
            nearestDistance = distance;
          }
          if (distance <= location.radiusMeters) {
            withinRadius = true;
            _workLocation = location.effectiveWorkLabel;
            _distanceToWorkMeters = distance;
            break;
          }
        }

        if (!withinRadius) {
          _distanceToWorkMeters = nearestDistance;
          withinRadius = false;
          radiusFailureReason =
              nearestDistance == null
              ? 'Di luar semua lokasi kerja yang diizinkan.'
              : 'Di luar semua lokasi kerja yang diizinkan. Titik terdekat ${nearestDistance.toStringAsFixed(1)} m.';
        }
      } else if (_workLat == null || _workLng == null || _workRadiusMeters <= 0) {
        withinRadius = false;
        radiusFailureReason =
            'Radius kerja belum diatur admin. Hubungi admin untuk pengaturan titik kerja.';
      } else if (_currentPosition != null) {
        // No multi-locations available: Use single cached location
        final distance = Geolocator.distanceBetween(
          _currentPosition!.latitude,
          _currentPosition!.longitude,
          _workLat!,
          _workLng!,
        );
        _distanceToWorkMeters = distance;
        if (distance > _workRadiusMeters) {
          withinRadius = false;
          radiusFailureReason =
              'Di luar radius kerja (${distance.toStringAsFixed(1)} m > $_workRadiusMeters m).';
        }
      }
    }

    final readiness = await CaptureReadiness.check(
      faceResult: _faceDetection,
      faceStable: _faceStable,
      position: _currentPosition,
      ntpVerified: _trustedCheckpointAvailable,
      timeSafe: !_timeAnomalyDetected,
      timeFailureReason: _timeAnomalyReason,
      withinRadius: withinRadius,
      radiusFailureReason: radiusFailureReason,
    );
    if (mounted) {
      setState(() => _readiness = readiness);
    }
  }

  Future<void> _captureAndProcess() async {
    if (_readiness == null || !_readiness!.isReady || _isTakingPicture) return;

    setState(() => _isTakingPicture = true);

    try {
      // 1. Stop Image Stream
      if (_controller!.value.isStreamingImages) {
        await _controller!.stopImageStream();
      }

      // 2. Take Picture
      final XFile photo = await _controller!.takePicture();
      final bytes = await photo.readAsBytes();

      // 3. Composite Watermark
      final DateTime captureTime = _trustedTime ?? DateTime.now();
      final DateTime captureTimeLocal = captureTime.toLocal();
      final attendanceDate =
          '${captureTimeLocal.year}-${captureTimeLocal.month.toString().padLeft(2, '0')}-${captureTimeLocal.day.toString().padLeft(2, '0')}';
      final attendanceTime =
          '${captureTimeLocal.hour.toString().padLeft(2, '0')}:${captureTimeLocal.minute.toString().padLeft(2, '0')}:${captureTimeLocal.second.toString().padLeft(2, '0')}';
      final profile = await _profileService.loadProfile();

      final watermarkedBytes = await WatermarkHelper.addWatermark(
        imageBytes: bytes,
        address: _address,
        timestamp: captureTime,
        attendanceType: widget.attendanceType,
        profileName: profile.name,
        identityType: profile.identityType,
        identityNumber: profile.identityNumber,
        workLocation: profile.workLocation,
        snvt: profile.snvt,
        jabatan: profile.jabatan,
        statusPegawai: profile.statusPegawai,
      );

      // Save watermarked image to persistent app storage for offline sync
      final appDir = await getApplicationDocumentsDirectory();
      final queueDir = Directory('${appDir.path}/attendance_queue');
      if (!await queueDir.exists()) {
        await queueDir.create(recursive: true);
      }
      final watermarkedFile = File(
        '${queueDir.path}/watermarked_${DateTime.now().millisecondsSinceEpoch}.jpg',
      );
      await watermarkedFile.writeAsBytes(watermarkedBytes);

      // Embed GPS coordinates into JPEG EXIF metadata
      final gpsLat = _currentPosition?.latitude;
      final gpsLng = _currentPosition?.longitude;
      if (gpsLat != null && gpsLng != null) {
        try {
          final exif = await Exif.fromPath(watermarkedFile.path);
          await exif.writeAttributes({
            'GPSLatitude': gpsLat,
            'GPSLongitude': gpsLng,
          });
          await exif.close();
        } catch (_) {
          // Abaikan — foto tetap valid tanpa EXIF GPS
        }
      }

      // 4. Return Data (or Navigate back with payload)
      if (mounted) {
        final prefs = await SharedPreferences.getInstance();
        final username = prefs.getString(kPrefUsername) ?? 'unknown';

        final payload = AttendancePayload(
          username: username,
          attendanceType: widget.attendanceType,
          latitude: _currentPosition?.latitude ?? 0.0,
          longitude: _currentPosition?.longitude ?? 0.0,
          address: _address,
          trustedTimestamp: captureTime,
          attendanceDate: attendanceDate,
          attendanceTime: attendanceTime,
          isMocked: _currentPosition?.isMocked ?? false,
          ntpVerified: _ntpVerified,
          faceDetected: _faceDetection.facePresent,
          imagePath: watermarkedFile.path,
          profileName: profile.name,
          identityType: profile.identityType,
          identityNumber: profile.identityNumber,
          workLocation: profile.workLocation,
          snvt: profile.snvt,
          syncStatus: AttendancePayload.pendingPhotoSyncStatus,
        );
        if (mounted) {
          Navigator.pop(context, payload);
        }
      }
    } catch (e) {
      debugPrint('Capture error: $e');
      // Restart stream on error
      if (mounted) {
        _startImageStream();
      }
    } finally {
      if (mounted) {
        setState(() => _isTakingPicture = false);
      }
    }
  }

  @override
  void dispose() {
    _locationTimer?.cancel();
    _controller?.dispose();
    super.dispose();
  }

  Widget _buildFullCameraPreview() {
    final previewSize = _controller?.value.previewSize;
    if (previewSize == null) {
      return Positioned.fill(child: CameraPreview(_controller!));
    }

    final orientation = MediaQuery.of(context).orientation;
    final previewWidth = orientation == Orientation.portrait
        ? previewSize.height
        : previewSize.width;
    final previewHeight = orientation == Orientation.portrait
        ? previewSize.width
        : previewSize.height;

    return Positioned.fill(
      child: ClipRect(
        child: FittedBox(
          fit: BoxFit.cover,
          alignment: Alignment.center,
          child: SizedBox(
            width: previewWidth,
            height: previewHeight,
            child: CameraPreview(_controller!),
          ),
        ),
      ),
    );
  }

  Widget _buildPreCaptureOverlay() {
    final now = _trustedTime ?? DateTime.now();
    final timeText =
        '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';
    final isPulang = widget.attendanceType == 'pulang';
    final isMonitoring = widget.attendanceType == 'monitoring';
    final typeText = isMonitoring
        ? 'Monitoring'
        : (isPulang ? 'Pulang' : 'Masuk');
    final typeColor = isMonitoring
        ? Colors.teal.shade700
        : (isPulang ? Colors.blue.shade700 : Colors.green.shade700);

    return Positioned(
      left: 16,
      right: 16,
      bottom: 140,
      child: IgnorePointer(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 8,
                  ),
                  decoration: BoxDecoration(
                    color: typeColor,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    typeText,
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.bold,
                      fontSize: 20,
                    ),
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 8,
                  ),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    timeText,
                    style: TextStyle(
                      color: typeColor,
                      fontWeight: FontWeight.bold,
                      fontSize: 28,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.black54,
                borderRadius: BorderRadius.circular(10),
                border: Border(left: BorderSide(color: typeColor, width: 5)),
              ),
              child: DefaultTextStyle(
                style: const TextStyle(color: Colors.white, fontSize: 13),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      _address,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Nama: $_profileName',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    Text(
                      '$_identityLabel | SNVT: $_snvt',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    Text(
                      'Jabatan: $_profileJabatan',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    Text(
                      'Status Pegawai: $_profileStatusPegawai',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    Text(
                      'Lokasi Kerja: $_workLocation',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    Text(
                      'Radius: ${_workRadiusMeters}m | Jarak: ${_distanceToWorkMeters?.toStringAsFixed(1) ?? '-'}m',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    if (!_isOnline)
                      Text(
                        'Mode Offline - Menggunakan data tersimpan',
                        style: const TextStyle(
                          color: Colors.orange,
                          fontSize: 11,
                          fontStyle: FontStyle.italic,
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Color _faceGuideColor() {
    if (_readiness?.isReady ?? false) {
      return Colors.greenAccent;
    }

    if (_faceDetection.passesSingleFrame) {
      return Colors.orangeAccent;
    }

    if (_faceDetection.facePresent) {
      return Colors.amberAccent;
    }

    return Colors.white70;
  }

  String _buildFaceStatusText() {
    if (_readiness?.isReady ?? false) {
      return 'Wajah siap, ambil foto sekarang';
    }

    if (!_faceDetection.facePresent) {
      return 'Wajah belum terdeteksi';
    }

    if (!_faceDetection.isSingleFace) {
      return 'Pastikan hanya satu wajah di kamera';
    }

    if (!_faceDetection.isQualityEnough) {
      return 'Kualitas ${_faceDetection.qualityScore}% · minimal $_minimumFaceQualityScore%';
    }

    return 'Kualitas ${_faceDetection.qualityScore}% · siap ambil foto';
  }

  Widget _buildFaceGuideOverlay() {
    final mq = MediaQuery.of(context);
    final guideColor = _faceGuideColor();
    final guideWidth = mq.size.width * 0.62;
    final guideHeight = guideWidth * 1.2;

    return Positioned.fill(
      child: IgnorePointer(
        child: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                margin: const EdgeInsets.only(bottom: 14),
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                decoration: BoxDecoration(
                  color: Colors.black54,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: const Text(
                  'Pastikan 1 wajah terlihat jelas dan kualitas memenuhi batas minimal',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              Container(
                width: guideWidth,
                height: guideHeight,
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(guideWidth),
                  border: Border.all(color: guideColor, width: 3),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (!_isCameraInitialized || _controller == null) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }

    final mq = MediaQuery.of(context);
    final buttonSize = (mq.size.width * 0.2).clamp(76.0, 96.0);
    final statusFontSize = (mq.size.width * 0.03).clamp(11.0, 13.0);
    final bottomSpacing = mq.padding.bottom + 18;

    return Scaffold(
      appBar: AppBar(
        title: Text(
          'Absensi ${widget.attendanceType == 'monitoring' ? 'Monitoring' : (widget.attendanceType == 'masuk' ? 'Masuk' : 'Pulang')}',
        ),
      ),
      body: Stack(
        children: [
          _buildFullCameraPreview(),
          _buildFaceGuideOverlay(),
          _buildPreCaptureOverlay(),

          // Capture Button and Error Message
          Positioned(
            bottom: bottomSpacing,
            left: 0,
            right: 0,
            child: Column(
              children: [
                if (_readiness != null && !_readiness!.isReady)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 20),
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        vertical: 8,
                        horizontal: 16,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.redAccent.withValues(alpha: 0.8),
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Text(
                        _readiness!.failureReason ?? "Verification failed",
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                  ),
                const SizedBox(height: 20),
                Container(
                  padding: const EdgeInsets.symmetric(
                    vertical: 6,
                    horizontal: 12,
                  ),
                  decoration: BoxDecoration(
                    color: Colors.black54,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        _faceDetected ? Icons.face : Icons.face_retouching_off,
                        color: _faceDetected
                            ? Colors.greenAccent
                            : Colors.redAccent,
                        size: 16,
                      ),
                      const SizedBox(width: 8),
                       Text(
                         _buildFaceStatusText(),
                         style: TextStyle(
                           color: Colors.white,
                           fontSize: statusFontSize,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                GestureDetector(
                  onTap: (_readiness?.isReady ?? false) && !_isTakingPicture
                      ? _captureAndProcess
                      : null,
                  child: Container(
                    height: buttonSize,
                    width: buttonSize,
                    padding: const EdgeInsets.all(4),
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      border: Border.all(color: Colors.white, width: 4),
                    ),
                    child: Container(
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: (_readiness?.isReady ?? false)
                            ? Colors.blue
                            : Colors.grey,
                      ),
                      child: _isTakingPicture
                          ? const Padding(
                              padding: EdgeInsets.all(15),
                              child: CircularProgressIndicator(
                                color: Colors.white,
                                strokeWidth: 2,
                              ),
                            )
                          : Icon(
                              Icons.camera_alt,
                              color: Colors.white,
                              size: buttonSize * 0.45,
                            ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
