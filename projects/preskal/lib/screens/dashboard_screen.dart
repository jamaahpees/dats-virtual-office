import 'dart:convert';
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:intl/intl.dart';
import '../utils/constants.dart';
import 'admin_employee_monitoring_screen.dart';
import '../services/upload_service.dart';
import '../services/notification_service.dart';
import '../services/auth_service.dart';
import '../services/connection_status_service.dart';
import '../services/profile_service.dart';
import '../services/offline_sync_service.dart';
import '../models/attendance_payload.dart';
import '../models/special_attendance_request.dart';
import '../services/special_attendance_offline_sync_service.dart';
import '../services/notification_center_service.dart';
import '../services/realtime_notification_service.dart';
import '../services/announcement_service.dart';
import '../services/monitoring_scheduler.dart';
import '../models/announcement.dart';
import 'notification_center_screen.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

String? validatePulangMidnightCutoff({
  required String requestedType,
  required DateTime now,
  required DateTime? lastTime,
  required String lastType,
  required bool isTesterUser,
}) {
  if (isTesterUser || requestedType != 'pulang' || lastTime == null) {
    return null;
  }

  if (lastType != 'masuk') {
    return null;
  }

  final isNextDayBeforeSeparator =
      !DateUtils.isSameDay(lastTime, now) &&
      now.hour < kAttendanceSeparatorHour;

  if (!isNextDayBeforeSeparator) {
    return null;
  }

  return 'Batas absen pulang hari sebelumnya maksimal jam 00:00. Mulai 00:01 sudah masuk hari berikutnya.';
}

String? validateEarliestCheckIn({
  required String requestedType,
  required DateTime now,
  required bool isTesterUser,
}) {
  if (isTesterUser || requestedType != 'masuk') {
    return null;
  }

  if (now.hour >= kEarliestCheckInHour) {
    return null;
  }

  return 'Absen masuk paling cepat diizinkan mulai jam ${kEarliestCheckInHour.toString().padLeft(2, '0')}:00.';
}

bool shouldWarnEarlyPulang({
  required String requestedType,
  required DateTime now,
  required bool isTesterUser,
}) {
  return !isTesterUser &&
      requestedType == 'pulang' &&
      now.hour < kWorkdayEndHour;
}

String? validateAttendanceTimeWindow({
  required String requestedType,
  required DateTime now,
  required bool isTesterUser,
  bool allowEarlyPulang = false,
}) {
  if (isTesterUser || requestedType == 'monitoring') {
    return null;
  }

  final hour = now.hour;
  final isAfterSeparator = hour >= kAttendanceSeparatorHour;

  if (requestedType == 'masuk' && isAfterSeparator) {
    return 'Sekarang sudah masuk jam pulang. Silakan pilih Absen Pulang.';
  }

  if (requestedType == 'pulang' && !isAfterSeparator && !allowEarlyPulang) {
    return 'Sekarang masih jam datang. Silakan pilih Absen Datang.';
  }

  return null;
}

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({
    super.key,
    ConnectionStatusService? connectionStatusService,
    UploadService? uploadService,
    OfflineSyncService? offlineSyncService,
    bool skipRealtimeNotifications = false,
    DateTime Function()? nowProvider,
    Future<Map<Permission, PermissionStatus>> Function()? permissionRequester,
  }) : _connectionStatusService = connectionStatusService,
        _uploadService = uploadService,
        _offlineSyncService = offlineSyncService,
        _skipRealtimeNotifications = skipRealtimeNotifications,
        _nowProvider = nowProvider,
        _permissionRequester = permissionRequester;

  final ConnectionStatusService? _connectionStatusService;
  final UploadService? _uploadService;
  final OfflineSyncService? _offlineSyncService;
  final bool _skipRealtimeNotifications;
  final DateTime Function()? _nowProvider;
  final Future<Map<Permission, PermissionStatus>> Function()?
  _permissionRequester;

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  String _username = 'Pegawai';
  DateTime? _lastActionTime;
  String? _lastActionType;
  String _statusMessage = 'Belum Absen';
  late final UploadService _uploadService;
  final NotificationService _notificationService = NotificationService();
  final AuthService _authService = AuthService();
  late final ConnectionStatusService _connectionStatusService;
  final ProfileService _profileService = ProfileService();
  late final OfflineSyncService _offlineSyncService;
  late final SpecialAttendanceOfflineSyncService _specialOfflineSyncService;
  bool _profileComplete = false;

  DateTime _now() => widget._nowProvider?.call() ?? DateTime.now();
  bool _isTesterUser = false;
  String _userRole = 'pegawai';
  int _pendingSyncCount = 0;
  Timer? _autoSyncTimer;
  bool _isSyncingPending = false;
  AppConnectionStatus? _connectionStatus;
  int _unreadNotificationsCount = 0;
  bool _specialPermAnyEnabled = true;
  Timer? _popupBannerTimer;
  List<Announcement> _popupBannerQueue = const [];

  @override
  void initState() {
    super.initState();
    _uploadService = widget._uploadService ?? UploadService();
    _connectionStatusService =
        widget._connectionStatusService ?? ConnectionStatusService();
    _offlineSyncService = widget._offlineSyncService ?? OfflineSyncService();
    _specialOfflineSyncService = SpecialAttendanceOfflineSyncService();
    _loadInitialState();
    _startAutoSync();
  }

  @override
  void dispose() {
    _autoSyncTimer?.cancel();
    _popupBannerTimer?.cancel();
    super.dispose();
  }

  void _startAutoSync() {
    _autoSyncTimer?.cancel();
    _autoSyncTimer = Timer.periodic(const Duration(seconds: 30), (_) async {
      if (!mounted) return;
      await _refreshConnectionStatus();
      if (_pendingSyncCount == 0) return;
      await _syncPendingAttendances(showResult: false);
    });
  }

  Future<void> _loadInitialState() async {
    final prefs = await SharedPreferences.getInstance();
    final lastTimeStr = prefs.getString(kPrefLastActionTime);
    final permIzin = prefs.getBool(kPrefSpecialPermIzin) ?? true;
    final permSakit = prefs.getBool(kPrefSpecialPermSakit) ?? true;
    final permCuti = prefs.getBool(kPrefSpecialPermCuti) ?? true;

    setState(() {
      _username =
          prefs.getString(kPrefProfileName) ??
          prefs.getString(kPrefUserFullName) ??
          prefs.getString(kPrefUsername) ??
          'Pegawai';
      _isTesterUser = prefs.getBool(kPrefIsTester) ?? false;
      _userRole =
          prefs.getString(kPrefUserRole) ??
          (_isTesterUser ? 'admin' : 'pegawai');
      _specialPermAnyEnabled = permIzin || permSakit || permCuti;
      if (lastTimeStr != null) {
        _lastActionTime = DateTime.parse(lastTimeStr);
        _updateStatus();
      }
    });

    await _refreshProfileStatus();
    await _refreshPendingSyncCount();
    await _refreshConnectionStatus();
    // Upload local data FIRST before pulling from server.
    // Ensures user's offline attendance reaches server before
    // we overwrite local state with potentially stale server data.
    await _syncPendingAttendances(showResult: false);
    await _syncAttendanceStatusFromServer();
    _checkReminder();
    if (!widget._skipRealtimeNotifications) {
      await _initializeRealtimeNotifications();
    }
    // Fire-and-forget: load popup banners tanpa blokir UI.
    _loadPopupBanners();
  }

  /// Load popup announcements, filter yang sudah ditampilkan hari ini,
  /// tampilkan sebagai banner non-blocking (auto-close 15 detik).
  Future<void> _loadPopupBanners() async {
    try {
      final popups = await AnnouncementService().getPopupAnnouncements();
      if (!mounted || popups.isEmpty) return;

      // Filter: skip yang sudah ditampilkan hari ini.
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(kPrefLastShownPopupAnnouncementIds);
      Set<String> shownIds = {};
      if (raw != null && raw.isNotEmpty) {
        try {
          final decoded = jsonDecode(raw) as Map<String, dynamic>;
          final today = _now();
          String two(int n) => n.toString().padLeft(2, '0');
          final todayKey = '${today.year}-${two(today.month)}-${two(today.day)}';
          if (decoded['date'] == todayKey) {
            shownIds = ((decoded['ids'] as List<dynamic>?) ?? [])
                .map((e) => e.toString())
                .toSet();
          }
        } catch (_) {}
      }

      final pending = popups
          .where((a) => !shownIds.contains(a.id))
          .toList(growable: false);
      if (pending.isEmpty || !mounted) return;

      setState(() => _popupBannerQueue = pending);

      // Simpan semua ID sebagai "ditampilkan hari ini" agar tidak muncul lagi.
      for (final a in pending) {
        shownIds.add(a.id);
      }
      final today = _now();
      String two(int n) => n.toString().padLeft(2, '0');
      final todayKey = '${today.year}-${two(today.month)}-${two(today.day)}';
      await prefs.setString(
        kPrefLastShownPopupAnnouncementIds,
        jsonEncode({'date': todayKey, 'ids': shownIds.toList()}),
      );

      // Timer auto-close banner setelah 15 detik.
      _popupBannerTimer?.cancel();
      _popupBannerTimer = Timer(Duration(seconds: kPopupAutoCloseSeconds), () {
        if (mounted) {
          setState(() => _popupBannerQueue = []);
          _popupBannerTimer?.cancel();
          _popupBannerTimer = null;
        }
      });
    } catch (_) {
      // Gagal (offline / error) → tidak ganggu user.
    }
  }

  String _stripHtml(String input) => input.replaceAll(RegExp(r'<[^>]*>'), '');

  Future<void> _initializeRealtimeNotifications() async {
    if (widget._skipRealtimeNotifications) return;
    await RealtimeNotificationService().init();
    await _refreshUnreadNotificationsCount();
  }

  Future<void> _refreshUnreadNotificationsCount() async {
    final notifications = await NotificationCenterService().getNotifications();
    final unreadCount = notifications.where((n) => !n.isRead).length;
    if (!mounted) return;
    setState(() {
      _unreadNotificationsCount = unreadCount;
    });
  }

  Future<void> _refreshProfileStatus() async {
    final profile = await _profileService.loadProfile();
    final validation = _profileService.validate(profile);
    if (!mounted) return;
    setState(() => _profileComplete = validation == null);
  }

  Future<void> _refreshPendingSyncCount() async {
    final count = await _offlineSyncService.getPendingCount();
    final specialCount = await _specialOfflineSyncService.getPendingCount();
    if (!mounted) return;
    setState(() => _pendingSyncCount = count + specialCount);
  }

  Future<void> _refreshConnectionStatus() async {
    final status = await _connectionStatusService.getCurrentStatus(
      pendingSyncCount: _pendingSyncCount,
    );
    if (!mounted) return;
    setState(() => _connectionStatus = status);
  }

  Future<void> _refreshData() async {
    await _loadInitialState();
  }

  Future<void> _syncAttendanceStatusFromServer() async {
    if (_isTesterUser) return;

    try {
      final prefs = await SharedPreferences.getInstance();
      final username = prefs.getString(kPrefUsername);
      final password = prefs.getString(kPrefUserPassword);
      final adminToken = prefs.getString(kPrefAdminSessionToken);

      if (username == null || username.isEmpty) return;
      if (password == null && adminToken == null) return;

      final client = Supabase.instance.client;
      final Map<String, dynamic> params;

      if (adminToken != null) {
        // Admin uses session token - no need for this check
        return;
      } else {
        params = {
          'p_username': username,
          'p_password': password,
        };
      }

      final response = await client.rpc(
        'pn_get_own_attendance_status',
        params: params,
      );

      if (response != null) {
        // 1. Sync Work Location & Radius (New)
        // Check for coordinates and radius in the response
        final workLat = (response['work_lat'] as num?)?.toDouble();
        final workLng = (response['work_lng'] as num?)?.toDouble();
        final workRadius = (response['work_radius_meters'] as num?)?.toInt();
        final workLocation = response['work_location']?.toString();

        if (workLat != null) await prefs.setDouble(kPrefUserWorkLat, workLat);
        if (workLng != null) await prefs.setDouble(kPrefUserWorkLng, workLng);
        if (workRadius != null) await prefs.setInt(kPrefUserWorkRadiusMeters, workRadius);
        if (workLocation != null) await prefs.setString(kPrefProfileWorkLocation, workLocation);

        // 2. Sync Attendance Status
        if (response['has_attendance'] == true) {
          final typeTerakhir = response['type_terakhir']?.toString();
          final tanggalRaw = response['tanggal']?.toString();

          String? jam;
          if (typeTerakhir == 'masuk') {
            jam = response['jam_masuk']?.toString();
          } else if (typeTerakhir == 'pulang') {
            jam = response['jam_pulang']?.toString();
          }

          if (typeTerakhir != null && tanggalRaw != null && jam != null) {
            final dtStr = '${tanggalRaw}T$jam';
            final actionTime = DateTime.tryParse(dtStr);
            if (actionTime != null) {
              setState(() {
                _lastActionTime = actionTime;
                _lastActionType = typeTerakhir;
                _updateStatus();
              });
              await prefs.setString(kPrefLastActionTime, dtStr);
              await prefs.setString(kPrefLastActionType, typeTerakhir);
            }
          }
        } else {
          // Reset status if no attendance today on server
          setState(() {
            _lastActionTime = null;
            _lastActionType = null;
            _updateStatus();
          });
          await prefs.remove(kPrefLastActionTime);
          await prefs.remove(kPrefLastActionType);
        }
      }
    } catch (_) {
      // Ignore if failed - use local data
    }
  }

  void _updateStatus() {
    if (_lastActionTime == null) {
      _statusMessage = 'Belum Absen';
      return;
    }
    final now = _now();
    final diff = now.difference(_lastActionTime!);
    if (diff.inHours >= 8) {
      _statusMessage = 'Sesi Kerja Selesai';
    } else {
      _statusMessage = 'Sudah Masuk';
    }
  }

  Future<void> _checkReminder() async {
    final isEnabled = await NotificationCenterService()
        .isMonitoringReminderEnabled();
    if (!isEnabled) return;

    final prefs = await SharedPreferences.getInstance();
    final now = _now();
    final intervalMinutes = kMonitoringIntervalHours * 60;
    final rawLastActionType = (prefs.getString(kPrefLastActionType) ?? '')
        .trim()
        .toLowerCase();
    final rawLastActionTime = prefs.getString(kPrefLastActionTime);
    final rawLastMonitoringTime = prefs.getString(kPrefLastMonitoringTime);
    final rawLastReminderTime = prefs.getString(
      kPrefLastMonitoringReminderTime,
    );

    final lastActionTime = rawLastActionTime == null
        ? _lastActionTime
        : DateTime.tryParse(rawLastActionTime);
    final lastMonitoringTime = rawLastMonitoringTime == null
        ? null
        : DateTime.tryParse(rawLastMonitoringTime);
    final lastReminderTime = rawLastReminderTime == null
        ? null
        : DateTime.tryParse(rawLastReminderTime);

    if (!_isTesterUser && now.hour >= kAttendanceSeparatorHour) {
      return;
    }

    if (lastActionTime != null &&
        _isSameDate(lastActionTime, now) &&
        rawLastActionType == 'pulang') {
      return;
    }

    DateTime? reminderBase;
    if (lastMonitoringTime != null && _isSameDate(lastMonitoringTime, now)) {
      reminderBase = lastMonitoringTime;
    } else if (lastActionTime != null &&
        _isSameDate(lastActionTime, now) &&
        rawLastActionType == 'masuk') {
      reminderBase = lastActionTime;
    }

    if (reminderBase == null) return;

    final elapsedMinutes = now.difference(reminderBase).inMinutes;
    if (elapsedMinutes < intervalMinutes) return;

    final currentWindow = elapsedMinutes ~/ intervalMinutes;
    if (lastReminderTime != null && lastReminderTime.isAfter(reminderBase)) {
      final lastWindow =
          lastReminderTime.difference(reminderBase).inMinutes ~/
          intervalMinutes;
      if (lastWindow >= currentWindow) {
        return;
      }
    }

    await _notificationService.showReminderNotification();
    await prefs.setString(
      kPrefLastMonitoringReminderTime,
      now.toIso8601String(),
    );
  }

  Future<void> _handleLogout() async {
    await _authService.logout();
    if (!mounted) return;
    Navigator.pushReplacementNamed(context, '/login');
  }

  Future<void> _bukaKamera(String jenisAbsen) async {
    final lower = jenisAbsen.toLowerCase();
    final requestedTypeRaw = lower.contains('monitoring')
        ? 'monitoring'
        : (lower.contains('pulang') ? 'pulang' : 'masuk');
    final now = _now();
    final requestedType = _mapBySeparatorHour(requestedTypeRaw, now);

    final earliestCheckInError = validateEarliestCheckIn(
      requestedType: requestedTypeRaw,
      now: now,
      isTesterUser: _isTesterUser,
    );
    if (earliestCheckInError != null) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(earliestCheckInError)));
      return;
    }

    if (requestedTypeRaw == 'masuk' &&
        requestedType != requestedTypeRaw &&
        mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Di atas jam 12, Absen Masuk otomatis dikategorikan Absen Pulang.',
          ),
        ),
      );
    }

    final needsEarlyPulangWarning = shouldWarnEarlyPulang(
      requestedType: requestedTypeRaw,
      now: now,
      isTesterUser: _isTesterUser,
    );
    bool allowEarlyPulang = false;
    if (needsEarlyPulangWarning) {
      allowEarlyPulang = await _showEarlyPulangWarning(now);
      if (!allowEarlyPulang) {
        return;
      }
    }

    final selectionError = await _validateAttendanceSelection(
      requestedType,
      allowEarlyPulang: allowEarlyPulang,
    );
    if (selectionError != null) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(selectionError)));
      return;
    }

    // Gate: monitoring slot validation sebelum masuk kamera.
    if (requestedTypeRaw == 'monitoring' && !_isTesterUser) {
      final gateResult = await _validateMonitoringSlot(now);
      if (!gateResult.allowed) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(gateResult.message ?? 'Slot tidak tersedia.')),
        );
        return;
      }
    }

    // Request permissions before opening camera to prevent init glitches
    final statuses = await (widget._permissionRequester?.call() ??
        [Permission.camera, Permission.location].request());

    if (statuses[Permission.camera]!.isDenied ||
        statuses[Permission.location]!.isDenied) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Izin Kamera dan Lokasi wajib untuk absen.'),
        ),
      );
      return;
    }

    if (statuses[Permission.camera]!.isPermanentlyDenied ||
        statuses[Permission.location]!.isPermanentlyDenied) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Izin ditolak permanen. Silakan buka setting aplikasi (App Info) untuk mengizinkan.',
          ),
        ),
      );
      openAppSettings();
      return;
    }

    if (!mounted) return;
    final result = await Navigator.pushNamed(
      context,
      '/camera',
      arguments: {
        'jenisAbsen': requestedType == 'pulang'
            ? 'Absen Pulang'
            : (requestedType == 'monitoring'
                  ? 'Absen Monitoring'
                  : 'Absen Masuk'),
      },
    );

    if (result != null && result is AttendancePayload) {
      _prosesUpload(result);
    }
  }

  /// Baca event monitoring HARI INI dari cache lokal (SharedPreferences),
  /// rangkum ke slot Mon1..Mon4 pakai MonitoringScheduler.
  Future<Map<int, DateTime>> _loadTodaysMonSlots() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(kPrefAttendanceHistory);
    if (raw == null || raw.isEmpty) return <int, DateTime>{};

    final today = _now();
    final todaysMonTimes = <DateTime>[];
    try {
      final decoded = jsonDecode(raw) as List<dynamic>;
      for (final item in decoded) {
        if (item is! Map<String, dynamic>) continue;
        final type = (item['attendance_type'] ?? '').toString().toLowerCase();
        if (type != 'monitoring') continue;
        final ts = item['timestamp']?.toString();
        if (ts == null) continue;
        final dt = DateTime.tryParse(ts);
        if (dt == null) continue;
        if (dt.year == today.year && dt.month == today.month && dt.day == today.day) {
          todaysMonTimes.add(dt);
        }
      }
    } catch (_) {
      return <int, DateTime>{};
    }
    todaysMonTimes.sort();
    return MonitoringScheduler.summarizeSlots(todaysMonTimes);
  }

  /// Gate pre-camera: reject kalau window tidak aktif / slot aktif terisi.
  Future<MonitoringGateResult> _validateMonitoringSlot(DateTime now) async {
    final summary = await _loadTodaysMonSlots();
    return MonitoringScheduler.validateBeforeCapture(now: now, todaysSummary: summary);
  }

  Future<bool> _showEarlyPulangWarning(DateTime now) async {
    if (!mounted) return false;
    final cutoffLabel = '${kWorkdayEndHour.toString().padLeft(2, '0')}:00';
    final result = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Konfirmasi Absen Pulang Lebih Awal'),
        content: Text(
          'Anda memilih Absen Pulang sebelum jam kerja berakhir pada pukul $cutoffLabel. Mohon pastikan pilihan ini sudah benar. Jika yang Anda maksud adalah Absen Monitoring, silakan pilih Batal dan periksa kembali jenis absensi yang dipilih. Jika Anda melanjutkan Absen Pulang saat ini, jam kerja Anda dapat berkurang dan berpengaruh pada pemotongan gaji. Apakah Anda yakin ingin melanjutkan?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Batal'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red),
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Ya, Lanjutkan'),
          ),
        ],
      ),
    );

    return result ?? false;
  }

  Future<String?> _validateAttendanceSelection(
    String requestedType, {
    bool allowEarlyPulang = false,
  }) async {
    final now = _now();
    if (requestedType == 'monitoring') return null;

    final prefs = await SharedPreferences.getInstance();
    final lastType = (prefs.getString(kPrefLastActionType) ?? '').toLowerCase();
    final lastTimeRaw = prefs.getString(kPrefLastActionTime);
    final lastTime = lastTimeRaw != null
        ? DateTime.tryParse(lastTimeRaw)
        : _lastActionTime;

    final midnightCutoffError = validatePulangMidnightCutoff(
      requestedType: requestedType,
      now: now,
      lastTime: lastTime,
      lastType: lastType,
      isTesterUser: _isTesterUser,
    );
    if (midnightCutoffError != null) {
      return midnightCutoffError;
    }

    if (lastTime != null && _isSameDate(lastTime, now)) {
      if (lastType == 'masuk' && requestedType == 'masuk') {
        return 'Anda sudah Absen Datang hari ini. Silakan pilih Absen Pulang.';
      }
      if (lastType == 'pulang') {
        return 'Absen pulang hari ini sudah tercatat. Silakan absen datang di hari berikutnya.';
      }
    }

    final timeWindowError = validateAttendanceTimeWindow(
      requestedType: requestedType,
      now: now,
      isTesterUser: _isTesterUser,
      allowEarlyPulang: allowEarlyPulang,
    );
    if (timeWindowError != null) {
      return timeWindowError;
    }

    return null;
  }

  String _mapBySeparatorHour(String requestedType, DateTime now) {
    if (requestedType == 'monitoring') {
      return requestedType;
    }
    if (_isTesterUser) {
      return requestedType;
    }
    if (requestedType == 'masuk' && now.hour >= kAttendanceSeparatorHour) {
      return 'pulang';
    }
    return requestedType;
  }

  bool _isSameDate(DateTime a, DateTime b) {
    return a.year == b.year && a.month == b.month && a.day == b.day;
  }

  Future<void> _openProfileSettings() async {
    final result = await Navigator.pushNamed(context, '/profile-settings');
    if (result == null) return;
    await _refreshProfileStatus();
  }

  Future<void> _prosesUpload(AttendancePayload payload) async {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (context) => const AlertDialog(
        content: Row(
          children: [
            CircularProgressIndicator(),
            SizedBox(width: 24),
            Expanded(child: Text('Dalam proses, silakan menunggu...')),
          ],
        ),
      ),
    );

    final result = await _uploadService.uploadAttendance(payload);

    if (!mounted) return;
    Navigator.pop(context);

    if (result.success) {
      await _storeAttendanceLocalState(payload);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Presensi berhasil diunggah!')),
      );
      await _refreshPendingSyncCount();
      await _refreshConnectionStatus();
      return;
    }

    if (result.outcome == UploadOutcome.retryableNetworkFailure) {
      final pendingPayload = payload.copyWith(
        syncStatus: AttendancePayload.pendingPhotoSyncStatus,
      );
      await _offlineSyncService.enqueue(pendingPayload);
      await _storeAttendanceLocalState(pendingPayload);
      await _refreshPendingSyncCount();
      await _refreshConnectionStatus();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Server tidak terhubung. Absen disimpan offline dan menunggu sinkron ($_pendingSyncCount data).',
          ),
        ),
      );
      return;
    }

    await _refreshPendingSyncCount();
    await _refreshConnectionStatus();
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text('Upload gagal: ${result.message}')));
  }

  Future<void> _storeAttendanceLocalState(AttendancePayload payload) async {
    final now = payload.trustedTimestamp;
    final prefs = await SharedPreferences.getInstance();
    if (payload.attendanceType == 'monitoring') {
      await prefs.setString(kPrefLastMonitoringTime, now.toIso8601String());
      await prefs.remove(kPrefLastMonitoringReminderTime);
    } else {
      await prefs.setString(kPrefLastActionTime, now.toIso8601String());
      await prefs.setString(kPrefLastActionType, payload.attendanceType);
      if (payload.attendanceType == 'masuk') {
        await prefs.remove(kPrefLastMonitoringTime);
        await prefs.remove(kPrefLastMonitoringReminderTime);
      }
      if (payload.attendanceType == 'pulang') {
        await prefs.remove(kPrefLastMonitoringReminderTime);
      }
    }
    await _saveAttendanceHistory(payload);

    if (!mounted) return;
    setState(() {
      _lastActionTime = now;
      _updateStatus();
    });
  }

  Future<void> _performFullResync() async {
    if (_isSyncingPending) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Sinkron sedang berjalan...')),
        );
      }
      return;
    }

    _isSyncingPending = true;
    try {
      // Push local pending data to server
      await _syncPendingAttendances(showResult: false);

      // Pull fresh work locations and attendance status from server
      await _syncAttendanceStatusFromServer();

      // Fetch and cache work locations
      final profileService = ProfileService();
      await profileService.fetchAndCacheWorkLocations();

      // Refresh all local state
      await _refreshPendingSyncCount();
      await _refreshConnectionStatus();
      await _loadInitialState();

      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Resync berhasil. Data server dan lokal telah disegarkan.'),
            backgroundColor: Colors.green,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Resync gagal: ${e.toString()}'),
            backgroundColor: Colors.red,
          ),
        );
      }
    } finally {
      _isSyncingPending = false;
    }
  }

  Future<void> _syncPendingAttendances({required bool showResult}) async {
    if (_isSyncingPending) {
      if (showResult && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Sinkron sedang berjalan...')),
        );
      }
      return;
    }

    _isSyncingPending = true;
    SyncResult result;
    SyncResult specialResult;
    try {
      result = await _offlineSyncService.syncPending();
      specialResult = await _specialOfflineSyncService.syncPending();
      await _refreshPendingSyncCount();
      await _refreshConnectionStatus();
    } finally {
      _isSyncingPending = false;
    }

    if (!showResult || !mounted) return;

    final total = result.total + specialResult.total;
    final failed = result.failed + specialResult.failed;
    final success = result.success + specialResult.success;
    final processed = result.processed + specialResult.processed;
    final missingData = result.missingData + specialResult.missingData;

    if (total == 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Tidak ada data yang perlu disinkronkan.'),
        ),
      );
      return;
    }

    if (failed == 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Batch sinkron selesai. $success/$processed data tersimpan di server.',
          ),
        ),
      );
      return;
    }

    final missingInfo = missingData > 0
        ? ' Terdeteksi $missingData data tidak lengkap/hilang.'
        : '';

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          'Batch sinkron selesai: $success tersimpan, $failed belum masuk.$missingInfo Mohon Sinkron Ulang setelah semua data siap.',
        ),
      ),
    );
  }

  Future<void> _saveAttendanceHistory(AttendancePayload payload) async {
    final prefs = await SharedPreferences.getInstance();
    final historyRaw = prefs.getString(kPrefAttendanceHistory);

    List<dynamic> history = [];
    if (historyRaw != null && historyRaw.isNotEmpty) {
      history = jsonDecode(historyRaw) as List<dynamic>;
    }

    history.add({
      'attendance_type': payload.attendanceType,
      'timestamp': payload.trustedTimestamp.toIso8601String(),
      'address': payload.address,
      'latitude': payload.latitude,
      'longitude': payload.longitude,
      'name': payload.profileName,
      'identity_type': payload.identityType,
      'identity_number': payload.identityNumber,
      'work_location': payload.workLocation,
      'snvt': payload.snvt,
    });

    if (history.length > 100) {
      history = history.sublist(history.length - 100);
    }

    await prefs.setString(kPrefAttendanceHistory, jsonEncode(history));
  }

  // ──────────────────────────────────────────────────────────────────
  // HELPER: time-based greeting
  // ──────────────────────────────────────────────────────────────────
  String _getGreeting() {
    final hour = _now().hour;
    if (hour < 11) return 'Selamat Pagi';
    if (hour < 15) return 'Selamat Siang';
    if (hour < 18) return 'Selamat Sore';
    return 'Selamat Malam';
  }

  String _getStatusLabel() {
    if (_statusMessage == 'Belum Absen') return 'Belum Absen';
    if (_statusMessage == 'Sesi Kerja Selesai') return 'Sesi Selesai';
    return 'Sudah Masuk';
  }

  // ──────────────────────────────────────────────────────────────────
  // BUILD
  // ──────────────────────────────────────────────────────────────────
  @override
  Widget build(BuildContext context) {
    final isAdmin = _userRole.toLowerCase() == 'admin';
    final firstName = _username.split(' ').first;

    return Scaffold(
      backgroundColor: const Color(0xFFF5F6FA),
      body: SafeArea(
        child: Column(
          children: [
            // ── HEADER ──
            _buildHeader(),
            // ── SCROLLABLE BODY ──
            Expanded(
              child: RefreshIndicator(
                onRefresh: _refreshData,
                displacement: 20,
                color: const Color(0xFF2563EB),
                child: SingleChildScrollView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      // ── HERO GREETING CARD ──
                      _buildHeroCard(firstName),
                      const SizedBox(height: 14),
                      // ── POPUP ANNOUNCEMENT BANNER (non-blocking) ──
                      if (_popupBannerQueue.isNotEmpty)
                        _buildPopupBanner(),
                      // ── STATUS ROW (3 badges) ──
                      _buildStatusRow(),
                      const SizedBox(height: 10),
                      // ── PENDING SYNC BANNER ──
                      if (_pendingSyncCount > 0) ...[
                        _buildPendingSyncBanner(),
                        const SizedBox(height: 10),
                      ],
                      // ── PROFILE INCOMPLETE WARNING ──
                      if (!_profileComplete) ...[
                        _buildProfileWarning(),
                        const SizedBox(height: 10),
                      ],
                      // ── MENU SECTIONS ──
                      if (!isAdmin) _buildUserMenuSection(),
                      if (isAdmin) _buildAdminMenuSection(),
                      const SizedBox(height: 20),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  HEADER
  // ══════════════════════════════════════════════════════════════════
  Widget _buildHeader() {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.04),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Row(
        children: [
          // App logo
          Container(
            width: 38,
            height: 38,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(12),
              gradient: const LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [Color(0xFF2563EB), Color(0xFF1D4ED8)],
              ),
              boxShadow: [
                BoxShadow(
                  color: const Color(0xFF2563EB).withValues(alpha: 0.35),
                  blurRadius: 8,
                  offset: const Offset(0, 2),
                ),
              ],
            ),
            child: const Icon(
              Icons.shield_outlined,
              color: Colors.white,
              size: 20,
            ),
          ),
          const SizedBox(width: 10),
          // App name
          const Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'PresKal',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF111827),
                    letterSpacing: -0.3,
                  ),
                ),
                Text(
                  'Sistem Presensi Digital',
                  style: TextStyle(
                    fontSize: 11,
                    color: Color(0xFF9CA3AF),
                    height: 1.2,
                  ),
                ),
              ],
            ),
          ),
          // Notification bell
          _buildHeaderButton(
            icon: Icons.notifications_outlined,
            badge: _unreadNotificationsCount,
            onTap: () async {
              await Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (context) => const NotificationCenterScreen(),
                ),
              );
              _refreshUnreadNotificationsCount();
            },
          ),
          const SizedBox(width: 4),
          // Settings
          _buildHeaderButton(
            icon: Icons.settings_outlined,
            onTap: _openProfileSettings,
          ),
          const SizedBox(width: 4),
          // Resync
          _buildHeaderButton(
            icon: Icons.sync,
            badge: _pendingSyncCount > 0 ? _pendingSyncCount : 0,
            onTap: _performFullResync,
            hoverColor: const Color(0xFFE0F2FE),
            iconHoverColor: const Color(0xFF0284C7),
          ),
          const SizedBox(width: 4),
          // Logout
          _buildHeaderButton(
            icon: Icons.logout_rounded,
            onTap: _handleLogout,
            hoverColor: const Color(0xFFFEF2F2),
            iconHoverColor: const Color(0xFFDC2626),
          ),
        ],
      ),
    );
  }

  Widget _buildHeaderButton({
    required IconData icon,
    int badge = 0,
    required VoidCallback onTap,
    Color? hoverColor,
    Color? iconHoverColor,
  }) {
    return Stack(
      children: [
        Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: onTap,
            borderRadius: BorderRadius.circular(12),
            splashColor: (hoverColor ?? const Color(0xFFF3F4F6)).withValues(
              alpha: 0.8,
            ),
            child: Container(
              width: 38,
              height: 38,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(icon, size: 21, color: const Color(0xFF6B7280)),
            ),
          ),
        ),
        if (badge > 0)
          Positioned(
            right: 5,
            top: 5,
            child: Container(
              padding: const EdgeInsets.all(1),
              constraints: const BoxConstraints(minWidth: 16, minHeight: 16),
              decoration: BoxDecoration(
                color: const Color(0xFFEF4444),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: Colors.white, width: 1.5),
              ),
              child: Text(
                badge > 9 ? '9+' : '$badge',
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 9,
                  fontWeight: FontWeight.w800,
                ),
                textAlign: TextAlign.center,
              ),
            ),
          ),
      ],
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  HERO GREETING CARD
  // ══════════════════════════════════════════════════════════════════
  Widget _buildHeroCard(String firstName) {
    final lastTimeFormatted = _lastActionTime != null
        ? DateFormat('HH:mm').format(_lastActionTime!)
        : '--:--';
    final statusLabel = _getStatusLabel();
    final isActive = statusLabel == 'Sudah Masuk';
    final isDone = statusLabel == 'Sesi Selesai';

    final Color dotColor;
    if (isActive) {
      dotColor = const Color(0xFF10B981);
    } else if (isDone) {
      dotColor = const Color(0xFF3B82F6);
    } else {
      dotColor = const Color(0xFFF59E0B);
    }

    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF2563EB), Color(0xFF1D4ED8), Color(0xFF1E40AF)],
        ),
        boxShadow: [
          BoxShadow(
            color: const Color(0xFF2563EB).withValues(alpha: 0.30),
            blurRadius: 20,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: Stack(
        children: [
          // Decorative circles
          Positioned(
            top: -30,
            right: -20,
            child: Container(
              width: 100,
              height: 100,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: Colors.white.withValues(alpha: 0.06),
              ),
            ),
          ),
          Positioned(
            bottom: -25,
            left: -15,
            child: Container(
              width: 70,
              height: 70,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: Colors.white.withValues(alpha: 0.05),
              ),
            ),
          ),
          // Content
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${_getGreeting()},',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w500,
                    color: Colors.white.withValues(alpha: 0.70),
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  firstName,
                  style: const TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    color: Colors.white,
                    letterSpacing: -0.5,
                  ),
                ),
                const SizedBox(height: 16),
                Container(
                  height: 1,
                  color: Colors.white.withValues(alpha: 0.12),
                ),
                const SizedBox(height: 14),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    // Status
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Status Hari Ini',
                          style: TextStyle(
                            fontSize: 11,
                            color: Colors.white.withValues(alpha: 0.60),
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Row(
                          children: [
                            // Animated pulse dot
                            TweenAnimationBuilder<double>(
                              tween: Tween(begin: 0.5, end: 1.0),
                              duration: const Duration(milliseconds: 1200),
                              builder: (context, value, child) {
                                return Container(
                                  width: 8,
                                  height: 8,
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    color: dotColor.withValues(alpha: value),
                                    boxShadow: [
                                      BoxShadow(
                                        color: dotColor.withValues(
                                          alpha: 0.5 * value,
                                        ),
                                        blurRadius: 6,
                                      ),
                                    ],
                                  ),
                                );
                              },
                            ),
                            const SizedBox(width: 8),
                            Text(
                              statusLabel,
                              style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: Colors.white,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                    // Last attendance time
                    if (_lastActionTime != null)
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Text(
                            'Terakhir Absen',
                            style: TextStyle(
                              fontSize: 11,
                              color: Colors.white.withValues(alpha: 0.60),
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            lastTimeFormatted,
                            style: const TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.w800,
                              color: Colors.white,
                              letterSpacing: 1,
                            ),
                          ),
                        ],
                      ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  POPUP ANNOUNCEMENT BANNER (non-blocking)
  // ══════════════════════════════════════════════════════════════════
  Widget _buildPopupBanner() {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFEFF6FF),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFF2563EB).withAlpha(50)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              const Icon(Icons.campaign_rounded, color: Color(0xFF2563EB), size: 18),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'Pengumuman',
                  style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: Color(0xFF2563EB)),
                ),
              ),
              GestureDetector(
                onTap: () {
                  _popupBannerTimer?.cancel();
                  setState(() => _popupBannerQueue = []);
                },
                child: const Icon(Icons.close, size: 16, color: Color(0xFF6B7280)),
              ),
            ],
          ),
          const SizedBox(height: 6),
          ..._popupBannerQueue.map((a) => Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Text(
              '• ${a.title}: ${_stripHtml(a.content)}',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 12, color: Color(0xFF374151)),
            ),
          )),
        ],
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  STATUS ROW  (Connection · Profile · Sync)
  // ══════════════════════════════════════════════════════════════════
  Widget _buildStatusRow() {
    final status =
        _connectionStatus ??
        const AppConnectionStatus(
          tier: AppConnectionTier.offline,
          ntpVerified: false,
          backendReachable: false,
        );

    // Connection badge
    Color connColor;
    IconData connIcon;
    String connLabel;
    switch (status.tier) {
      case AppConnectionTier.online:
        connColor = const Color(0xFF059669);
        connIcon = Icons.wifi;
        connLabel = 'Online';
        break;
      case AppConnectionTier.degraded:
        connColor = const Color(0xFFD97706);
        connIcon = Icons.wifi_off;
        connLabel = 'Terbatas';
        break;
      case AppConnectionTier.offline:
        connColor = const Color(0xFFDC2626);
        connIcon = Icons.cloud_off;
        connLabel = 'Offline';
        break;
    }

    return Row(
      children: [
        // Connection
        Expanded(
          child: _buildStatusBadgeCard(
            label: 'Koneksi',
            badgeIcon: connIcon,
            badgeText: connLabel,
            badgeColor: connColor,
          ),
        ),
        const SizedBox(width: 8),
        // Profile
        Expanded(
          child: _buildStatusBadgeCard(
            label: 'Profil',
            badgeIcon: Icons.person_outline,
            badgeText: _profileComplete ? 'Lengkap' : 'Belum',
            badgeColor: _profileComplete
                ? const Color(0xFF059669)
                : const Color(0xFFDC2626),
          ),
        ),
        const SizedBox(width: 8),
        // Sync
        Expanded(
          child: GestureDetector(
            onTap: () => _syncPendingAttendances(showResult: true),
            child: _buildStatusBadgeCard(
              label: 'Sinkron',
              badgeIcon: _pendingSyncCount > 0
                  ? Icons.warning_amber_rounded
                  : Icons.check_circle_outline,
              badgeText: _pendingSyncCount > 0
                  ? '$_pendingSyncCount data'
                  : 'Sinkron',
              badgeColor: _pendingSyncCount > 0
                  ? const Color(0xFFD97706)
                  : const Color(0xFF059669),
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildStatusBadgeCard({
    required String label,
    required IconData badgeIcon,
    required String badgeText,
    required Color badgeColor,
  }) {
    final bgColor = badgeColor.withValues(alpha: 0.08);
    final borderColor = badgeColor.withValues(alpha: 0.25);

    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFE5E7EB), width: 0.5),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.03),
            blurRadius: 6,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label.toUpperCase(),
            style: const TextStyle(
              fontSize: 9,
              fontWeight: FontWeight.w700,
              color: Color(0xFF9CA3AF),
              letterSpacing: 1.2,
            ),
          ),
          const SizedBox(height: 6),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            decoration: BoxDecoration(
              color: bgColor,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: borderColor),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(badgeIcon, size: 14, color: badgeColor),
                const SizedBox(width: 4),
                Flexible(
                  child: Text(
                    badgeText,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      color: badgeColor,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  PENDING SYNC BANNER
  // ══════════════════════════════════════════════════════════════════
  Widget _buildPendingSyncBanner() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: const Color(0xFFFFFBEB),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFFDE68A)),
      ),
      child: Row(
        children: [
          Container(
            width: 34,
            height: 34,
            decoration: BoxDecoration(
              color: const Color(0xFFFEF3C7),
              borderRadius: BorderRadius.circular(10),
            ),
            child: const Icon(Icons.sync, size: 18, color: Color(0xFFD97706)),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '$_pendingSyncCount data menunggu sinkron',
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: Color(0xFF92400E),
                  ),
                ),
                const SizedBox(height: 2),
                const Text(
                  'Akan otomatis dikirim saat koneksi tersedia',
                  style: TextStyle(fontSize: 11, color: Color(0xFFD97706)),
                ),
              ],
            ),
          ),
          Material(
            color: const Color(0xFFFEF3C7),
            borderRadius: BorderRadius.circular(8),
            child: InkWell(
              onTap: () => _syncPendingAttendances(showResult: true),
              borderRadius: BorderRadius.circular(8),
              child: const Padding(
                padding: EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                child: Text(
                  'Sinkron',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFFB45309),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  PROFILE WARNING
  // ══════════════════════════════════════════════════════════════════
  Widget _buildProfileWarning() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: const Color(0xFFFEF2F2),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFFECACA)),
      ),
      child: Row(
        children: [
          Container(
            width: 8,
            height: 8,
            decoration: const BoxDecoration(
              shape: BoxShape.circle,
              color: Color(0xFFEF4444),
            ),
          ),
          const SizedBox(width: 10),
          const Expanded(
            child: Text.rich(
              TextSpan(
                children: [
                  TextSpan(
                    text: 'Profil belum lengkap. ',
                    style: TextStyle(fontWeight: FontWeight.w700),
                  ),
                  TextSpan(
                    text: 'Isi Setting Profile sebelum melakukan absen.',
                  ),
                ],
              ),
              style: TextStyle(fontSize: 13, color: Color(0xFFB91C1C)),
            ),
          ),
        ],
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  SECTION LABEL
  // ══════════════════════════════════════════════════════════════════
  Widget _buildSectionLabel(String text) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10, top: 4),
      child: Text(
        text.toUpperCase(),
        style: const TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w700,
          color: Color(0xFF9CA3AF),
          letterSpacing: 1.8,
        ),
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  GRADIENT ACTION BUTTON (Modern)
  // ══════════════════════════════════════════════════════════════════
  Widget _buildGradientActionButton({
    required String title,
    String? subtitle,
    required IconData icon,
    required List<Color> gradientColors,
    String? badgeText,
    required VoidCallback onTap,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Material(
        borderRadius: BorderRadius.circular(16),
        color: Colors.transparent,
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(16),
          child: Ink(
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              gradient: LinearGradient(
                begin: Alignment.centerLeft,
                end: Alignment.centerRight,
                colors: gradientColors,
              ),
              boxShadow: [
                BoxShadow(
                  color: gradientColors.first.withValues(alpha: 0.30),
                  blurRadius: 12,
                  offset: const Offset(0, 4),
                ),
              ],
            ),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
              child: Row(
                children: [
                  // Icon container
                  Container(
                    width: 46,
                    height: 46,
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.18),
                      borderRadius: BorderRadius.circular(13),
                    ),
                    child: Icon(icon, size: 24, color: Colors.white),
                  ),
                  const SizedBox(width: 14),
                  // Title + subtitle
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          title,
                          style: const TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w800,
                            color: Colors.white,
                            letterSpacing: -0.2,
                          ),
                        ),
                        if (subtitle != null) ...[
                          const SizedBox(height: 2),
                          Text(
                            subtitle,
                            style: TextStyle(
                              fontSize: 12,
                              color: Colors.white.withValues(alpha: 0.70),
                              fontWeight: FontWeight.w400,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                  // Badge
                  if (badgeText != null) ...[
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 3,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: 0.22),
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Text(
                        badgeText,
                        style: const TextStyle(
                          fontSize: 10,
                          fontWeight: FontWeight.w800,
                          color: Colors.white,
                        ),
                      ),
                    ),
                    const SizedBox(width: 6),
                  ],
                  // Chevron
                  Container(
                    width: 28,
                    height: 28,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: Colors.white.withValues(alpha: 0.15),
                    ),
                    child: Icon(
                      Icons.chevron_right_rounded,
                      size: 18,
                      color: Colors.white.withValues(alpha: 0.80),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  USER MENU SECTION
  // ══════════════════════════════════════════════════════════════════
  Widget _buildUserMenuSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildSectionLabel('Informasi'),
        _buildGradientActionButton(
          title: 'Informasi',
          subtitle: 'Pengumuman dan informasi aplikasi',
          icon: Icons.info_outline_rounded,
          gradientColors: const [Color(0xFF6366F1), Color(0xFF4F46E5)],
          onTap: () => Navigator.pushNamed(context, '/announcements'),
        ),

        _buildSectionLabel('Menu Presensi'),
        _buildGradientActionButton(
          title: 'Absen Masuk',
          subtitle: 'Rekam kehadiran awal kerja',
          icon: Icons.login_rounded,
          gradientColors: const [Color(0xFF10B981), Color(0xFF059669)],
          onTap: () => _bukaKamera('Absen Masuk'),
        ),
        _buildGradientActionButton(
          title: 'Absen Pulang',
          subtitle: 'Rekam kehadiran akhir kerja',
          icon: Icons.logout_rounded,
          gradientColors: const [Color(0xFFF97316), Color(0xFFEA580C)],
          onTap: () => _bukaKamera('Absen Pulang'),
        ),
        _buildGradientActionButton(
          title: 'Absen Monitoring',
          subtitle: 'Monitoring lokasi setiap 2 jam',
          icon: Icons.my_location_rounded,
          gradientColors: const [Color(0xFF14B8A6), Color(0xFF0D9488)],
          badgeText: '2 JAM',
          onTap: () => _bukaKamera('Absen Monitoring'),
        ),

        if (_specialPermAnyEnabled) ...[
          const SizedBox(height: 6),
          _buildSectionLabel('Pengajuan Khusus'),
          _buildGradientActionButton(
            title: 'Ajukan Izin / Sakit / Cuti',
            subtitle: 'Upload lampiran dan pilih tanggal',
            icon: Icons.description_outlined,
            gradientColors: const [Color(0xFF0EA5E9), Color(0xFF0284C7)],
            onTap: () => Navigator.pushNamed(
              context,
              SpecialAttendanceContract.userSubmissionRoute,
            ),
          ),
          _buildGradientActionButton(
            title: 'Status Pengajuan Saya',
            subtitle: 'Lihat riwayat dan hasil review',
            icon: Icons.assignment_outlined,
            gradientColors: const [Color(0xFF06B6D4), Color(0xFF0891B2)],
            onTap: () => Navigator.pushNamed(
              context,
              SpecialAttendanceContract.userStatusRoute,
            ),
          ),
        ],

        const SizedBox(height: 6),
        _buildSectionLabel('Lainnya'),
        _buildGradientActionButton(
          title: 'Riwayat Monitoring',
          subtitle: 'Rekap semua data monitoring',
          icon: Icons.bar_chart_rounded,
          gradientColors: const [Color(0xFF3B82F6), Color(0xFF2563EB)],
          onTap: () => Navigator.pushNamed(context, '/monitoring'),
        ),
        _buildGradientActionButton(
          title: 'Aturan Disiplin Pegawai',
          subtitle: 'Infografis aturan disiplin pegawai',
          icon: Icons.gavel_rounded,
          gradientColors: const [Color(0xFFE11D48), Color(0xFFBE123C)],
          onTap: () async {
            final Uri url = Uri.parse(
              'https://drive.google.com/file/d/1qDdY2-0F5qqI0B5zlggypYz9_y31TKIJ/view?usp=sharing',
            );
            if (!await launchUrl(url, mode: LaunchMode.externalApplication)) {
              if (mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Gagal membuka tautan')),
                );
              }
            }
          },
        ),
        _buildGradientActionButton(
          title: 'Lapor Aplikasi',
          subtitle: 'Laporkan gangguan atau permasalahan',
          icon: Icons.support_agent_rounded,
          gradientColors: const [Color(0xFF8B5CF6), Color(0xFF6D28D9)],
          onTap: () async {
            const phoneNumber = '6289613256502';
            const message = '''*LAPORAN KENDALA APLIKASI*
---------------------------------------
*Kategori:* Error / Permasalahan
*Uraian Kendala:* Izin menyampaikan, ada kendala pada ................................

_(Mohon tambahkan lampiran foto/screenshot jika perlu)_''';

            final Uri url = Uri.parse(
              'https://wa.me/$phoneNumber?text=${Uri.encodeComponent(message)}',
            );

            if (!await launchUrl(url, mode: LaunchMode.externalApplication)) {
              if (mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Gagal membuka WhatsApp')),
                );
              }
            }
          },
        ),
      ],
    );
  }

  // ══════════════════════════════════════════════════════════════════
  //  ADMIN MENU SECTION
  // ══════════════════════════════════════════════════════════════════
  Widget _buildAdminMenuSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildSectionLabel('Panel Admin'),
        _buildGradientActionButton(
          title: 'Manajemen User',
          subtitle: 'Tambah, edit, reset password pegawai',
          icon: Icons.admin_panel_settings_rounded,
          gradientColors: const [Color(0xFF475569), Color(0xFF334155)],
          onTap: () => Navigator.pushNamed(context, '/admin-users'),
        ),
        _buildGradientActionButton(
          title: 'Lihat Semua Pegawai',
          subtitle: 'Pantau status dan lokasi kerja',
          icon: Icons.groups_2_outlined,
          gradientColors: const [Color(0xFF64748B), Color(0xFF475569)],
          onTap: () =>
              Navigator.pushNamed(context, kAdminEmployeeMonitoringRoute),
        ),
        _buildGradientActionButton(
          title: 'Review Pengajuan Khusus',
          subtitle: 'Setujui atau tolak izin, sakit, cuti',
          icon: Icons.fact_check_outlined,
          gradientColors: const [Color(0xFF1D4ED8), Color(0xFF1E3A8A)],
          onTap: () => Navigator.pushNamed(
            context,
            SpecialAttendanceContract.adminReviewRoute,
          ),
        ),
        _buildGradientActionButton(
          title: 'Manajemen Pengumuman',
          subtitle: 'Buat, edit, hapus pengumuman aplikasi',
          icon: Icons.campaign_outlined,
          gradientColors: const [Color(0xFF8B5CF6), Color(0x007c3aed)],
          onTap: () => Navigator.pushNamed(context, '/admin-announcements'),
        ),
        _buildGradientActionButton(
          title: 'Review Laporan Kendala',
          subtitle: 'Lihat dan tangani laporan dari user',
          icon: Icons.report_outlined,
          gradientColors: const [Color(0xFFDC2626), Color(0xFFB91C1C)],
          onTap: () => Navigator.pushNamed(context, '/admin-laporan'),
        ),
      ],
    );
  }
}
