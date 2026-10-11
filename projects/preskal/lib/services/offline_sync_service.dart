import 'dart:convert';
import 'dart:io';

import 'package:geocoding/geocoding.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/attendance_payload.dart';
import '../utils/constants.dart';
import 'upload_service.dart';

class SyncResult {
  final int total;
  final int processed;
  final int success;
  final int failed;
  final int missingData;

  const SyncResult({
    required this.total,
    required this.processed,
    required this.success,
    required this.failed,
    required this.missingData,
  });
}

class OfflineSyncService {
  OfflineSyncService({
    UploadService? uploadService,
    Future<bool> Function(String path)? fileExists,
  }) : _uploadService = uploadService ?? UploadService(),
       _fileExists = fileExists ?? _defaultFileExists;

  final UploadService _uploadService;
  final Future<bool> Function(String path) _fileExists;

  static Future<bool> _defaultFileExists(String path) {
    return File(path).exists();
  }

  Future<List<AttendancePayload>> getQueue() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(kPrefPendingAttendanceQueue);
    if (raw == null || raw.isEmpty) return [];

    final decoded = jsonDecode(raw) as List<dynamic>;
    return decoded
        .whereType<Map>()
        .map((e) => Map<String, dynamic>.from(e))
        .map(AttendancePayload.fromJson)
        .toList();
  }

  Future<int> getPendingCount() async {
    final queue = await getQueue();
    return queue.length;
  }

  Future<void> enqueue(AttendancePayload payload) async {
    final queue = await getQueue();
    queue.add(payload);
    await _saveQueue(queue);
  }

  Future<SyncResult> syncPending() async {
    final queue = await getQueue();
    if (queue.isEmpty) {
      return const SyncResult(
        total: 0,
        processed: 0,
        success: 0,
        failed: 0,
        missingData: 0,
      );
    }

    // FIFO: oldest data synced first.
    queue.sort((a, b) => a.trustedTimestamp.compareTo(b.trustedTimestamp));

    final remaining = <AttendancePayload>[];
    var processed = 0;
    var success = 0;
    var failed = 0;
    var missingData = 0;

    for (final item in queue) {
      processed += 1;

      // Guard dihapus: semua item di queue adalah pending by definition.
      // Sebelumnya syncStatus guard menyebabkan item stuck selamanya
      // jika nilainya tidak persis 'pending_photo_sync'.

      final imagePath = item.imagePath;
      if (imagePath == null || !await _fileExists(imagePath)) {
        // File foto hilang / sudah terhapus — tidak bisa di-sync lagi.
        // Drop dari queue agar tidak stuck selamanya.
        failed += 1;
        missingData += 1;
        continue;
      }

      AttendancePayload payloadToUpload = item;
      if (!_hasResolvedAddress(item.address)) {
        final resolvedAddress = await _resolveAddressFromCoordinates(
          latitude: item.latitude,
          longitude: item.longitude,
        );
        payloadToUpload = item.copyWith(address: resolvedAddress);
      }

      final result = await _uploadService.uploadAttendance(payloadToUpload);
      if (result.success) {
        success += 1;
      } else if (result.isRetryable) {
        failed += 1;
        remaining.add(item);
      } else {
        // Non-retryable error — drop dari queue agar tidak stuck.
        failed += 1;
      }
    }

    await _saveQueue(remaining);
    return SyncResult(
      total: queue.length,
      processed: processed,
      success: success,
      failed: failed,
      missingData: missingData,
    );
  }

  Future<void> _saveQueue(List<AttendancePayload> queue) async {
    final prefs = await SharedPreferences.getInstance();
    final payload = queue.map((e) => e.toJson()).toList();
    await prefs.setString(kPrefPendingAttendanceQueue, jsonEncode(payload));
  }

  bool _hasResolvedAddress(String value) {
    final text = value.trim();
    if (text.isEmpty || text == '-') return false;
    if (text.toLowerCase() == 'unknown address') return false;
    if (text.toLowerCase().startsWith('address unavailable')) return false;
    return true;
  }

  Future<String> _resolveAddressFromCoordinates({
    required double latitude,
    required double longitude,
  }) async {
    final coordinateText =
        'Koordinat: ${latitude.toStringAsFixed(6)}, ${longitude.toStringAsFixed(6)}';

    try {
      final placemarks = await placemarkFromCoordinates(latitude, longitude);
      if (placemarks.isEmpty) return coordinateText;

      final place = placemarks.first;
      final jalan = _firstNonEmpty([
        _joinStreet(place.subThoroughfare, place.thoroughfare),
        place.street,
      ]);
      final desaKelurahan = _firstNonEmpty([place.subLocality]);
      final kecamatan = _firstNonEmpty([place.locality]);
      final kabupatenKota = _firstNonEmpty([place.subAdministrativeArea]);
      final provinsi = _firstNonEmpty([place.administrativeArea]);

      final parts = <String>[
        if (jalan != null) 'Jalan $jalan',
        if (desaKelurahan != null) 'Desa/Kelurahan $desaKelurahan',
        if (kecamatan != null) 'Kecamatan $kecamatan',
        if (kabupatenKota != null) 'Kabupaten/Kota $kabupatenKota',
        if (provinsi != null) 'Provinsi $provinsi',
      ];

      if (parts.isEmpty) return coordinateText;
      return '${parts.join(', ')} ($coordinateText)';
    } catch (_) {
      return coordinateText;
    }
  }

  String? _firstNonEmpty(List<String?> values) {
    for (final value in values) {
      if (value != null && value.trim().isNotEmpty) {
        return value.trim();
      }
    }
    return null;
  }

  String? _joinStreet(String? subThoroughfare, String? thoroughfare) {
    final parts = [subThoroughfare, thoroughfare]
        .where((e) => e != null && e.trim().isNotEmpty)
        .map((e) => e!.trim())
        .toList();
    if (parts.isEmpty) return null;
    return parts.join(' ');
  }
}
