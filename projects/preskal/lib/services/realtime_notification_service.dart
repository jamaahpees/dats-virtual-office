import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/special_attendance_request.dart';
import '../utils/constants.dart';
import 'notification_center_service.dart';
import 'notification_service.dart';

class RealtimeNotificationService {
  static final RealtimeNotificationService _instance = RealtimeNotificationService._internal();
  factory RealtimeNotificationService() => _instance;
  RealtimeNotificationService._internal();

  RealtimeChannel? _channel;

  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    final userNik = prefs.getString(kPrefProfileIdentityNumber)?.trim() ?? '';
    final username = prefs.getString(kPrefUsername)?.trim() ?? '';
    final requesterIdentity = userNik.isNotEmpty ? userNik : username;

    if (requesterIdentity.isEmpty) return;
    
    // Unsubscribe existing just in case
    _channel?.unsubscribe();

    _channel = Supabase.instance.client.channel('public:${SpecialAttendanceContract.tableName}');
    _channel!.onPostgresChanges(
      event: PostgresChangeEvent.update,
      schema: 'public',
      table: SpecialAttendanceContract.tableName,
      filter: PostgresChangeFilter(
        type: PostgresChangeFilterType.eq, 
        column: 'requester_identity', 
        value: requesterIdentity
      ),
      callback: (PostgresChangePayload payload) async {
        final newRow = payload.newRecord;
        final oldRow = payload.oldRecord;

        final oldStatus = oldRow['review_status'];
        final newStatus = newRow['review_status'];

        if (oldStatus != newStatus && (newStatus == 'approved' || newStatus == 'rejected')) {
          final type = newRow['type'];
          // Ambil salah satu tanggal yang tersedia, pakai substr u/ memotong ISO 8601 kalau ada
          final rawDate = (newRow['selected_date'] ?? newRow['attendance_date'] ?? '').toString();
          final date = rawDate.length >= 10 ? rawDate.substring(0, 10) : rawDate;
          
          await _handleApprovalStatusChange(newStatus, type, date);
        }
      },
    ).subscribe();
  }

  Future<void> _handleApprovalStatusChange(String status, String type, String date) async {
    final notificationCenter = NotificationCenterService();
    final isEnabled = await notificationCenter.isApprovalNotificationEnabled();
    if (!isEnabled) return;

    final title = 'Pembaruan Pengajuan ${type.toUpperCase()}';
    String body = 'Pengajuan $type Anda untuk tanggal $date telah ';
    body += status == 'approved' ? 'DISETUJUI.' : 'DITOLAK.';

    // Save to local notification center
    final notification = LocalNotificationItem(
      id: DateTime.now().millisecondsSinceEpoch.toString(),
      title: title,
      body: body,
      timestamp: DateTime.now(),
    );
    await notificationCenter.saveNotification(notification);

    // Show local push notification
    await NotificationService().showCustomNotification(
      DateTime.now().millisecondsSinceEpoch % 100000,
      title,
      body,
      channelId: 'approval_channel',
      channelName: 'Persetujuan Izin',
      channelDescription: 'Notifikasi persetujuan pengajuan khusus',
    );
  }

  void dispose() {
    _channel?.unsubscribe();
  }
}
