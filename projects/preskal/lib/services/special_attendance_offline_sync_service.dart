import 'dart:convert';
import 'dart:io';

import 'package:shared_preferences/shared_preferences.dart';

import '../models/special_attendance_request.dart';
import '../utils/constants.dart';
import 'offline_sync_service.dart';
import 'special_attendance_request_service.dart';
import 'upload_service.dart';

class SpecialAttendanceOfflineSyncService {
  SpecialAttendanceOfflineSyncService({
    SpecialAttendanceRequestService? requestService,
    Future<bool> Function(String path)? fileExists,
  }) : _requestService = requestService ?? SpecialAttendanceRequestService(),
       _fileExists = fileExists ?? _defaultFileExists;

  final SpecialAttendanceRequestService _requestService;
  final Future<bool> Function(String path) _fileExists;

  static Future<bool> _defaultFileExists(String path) {
    return File(path).exists();
  }

  Future<List<SpecialAttendanceRequest>> getQueue() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(kPrefPendingSpecialAttendanceQueue);
    if (raw == null || raw.isEmpty) return [];

    final decoded = jsonDecode(raw) as List<dynamic>;
    return decoded
        .whereType<Map>()
        .map((e) => Map<String, dynamic>.from(e))
        .map(SpecialAttendanceRequest.fromJson)
        .toList();
  }

  Future<int> getPendingCount() async {
    final queue = await getQueue();
    return queue.length;
  }

  Future<void> enqueue(SpecialAttendanceRequest request) async {
    final queue = await getQueue();

    // Prevent identical duplicates
    final bool exists = queue.any((r) => r.uniqueKey == request.uniqueKey);
    if (!exists) {
      queue.add(request);
      await _saveQueue(queue);
    } else {
      // Replace existing with newer request (e.g., if it now has an attachmentUrl)
      final index = queue.indexWhere((r) => r.uniqueKey == request.uniqueKey);
      if (index >= 0) {
        queue[index] = request;
        await _saveQueue(queue);
      }
    }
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
    queue.sort((a, b) => a.createdAt.compareTo(b.createdAt));

    final remaining = <SpecialAttendanceRequest>[];
    var processed = 0;
    var success = 0;
    var failed = 0;
    var missingData = 0;

    for (final item in queue) {
      processed += 1;

      // Ensure attachment exists. If it doesn't have an attachmentUrl yet, 
      // we need the local file path to upload it.
      if (item.attachmentUrl == null && 
          !await _fileExists(item.attachmentImagePath)) {
        failed += 1;
        missingData += 1;
        remaining.add(item);
        continue;
      }

      SpecialAttendanceRequest currentRequest = item;

      try {
        if (currentRequest.attachmentUrl == null) {
          // Send to webhook first
          final uploadResult = await _requestService.submitRequest(
            currentRequest,
          );

          if (!uploadResult.success) {
            if (uploadResult.outcome == UploadOutcome.retryableNetworkFailure) {
              failed += 1;
              remaining.add(currentRequest);
              continue;
            } else {
              // Non retryable failure, drop it
              failed += 1;
              continue;
            }
          }

          currentRequest = currentRequest.copyWith(
            attachmentUrl: uploadResult.attachmentUrl,
          );
        }

        // Persist to Supabase
        await _requestService.persistSubmittedRequest(currentRequest);
        success += 1;
      } catch (e) {
        if (e is SpecialAttendanceServiceException && e.code == 'duplicate-request') {
          // It's already in the database, drop it from the queue safely.
          success += 1; // Mark as "processed successfully" so it leaves the queue.
        } else {
          // Any other exception means we failed to persist or submit, retry later.
          failed += 1;
          remaining.add(currentRequest);
        }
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

  Future<void> _saveQueue(List<SpecialAttendanceRequest> queue) async {
    final prefs = await SharedPreferences.getInstance();
    final payload = queue.map((e) => e.toJson()).toList();
    await prefs.setString(
      kPrefPendingSpecialAttendanceQueue,
      jsonEncode(payload),
    );
  }
}
