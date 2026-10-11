import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';

class LocalNotificationItem {
  final String id;
  final String title;
  final String body;
  final DateTime timestamp;
  final bool isRead;

  LocalNotificationItem({
    required this.id,
    required this.title,
    required this.body,
    required this.timestamp,
    this.isRead = false,
  });

  Map<String, dynamic> toJson() => {
    'id': id,
    'title': title,
    'body': body,
    'timestamp': timestamp.toIso8601String(),
    'isRead': isRead,
  };

  factory LocalNotificationItem.fromJson(Map<String, dynamic> json) {
    return LocalNotificationItem(
      id: json['id'] as String,
      title: json['title'] as String,
      body: json['body'] as String,
      timestamp: DateTime.parse(json['timestamp'] as String),
      isRead: json['isRead'] as bool? ?? false,
    );
  }

  LocalNotificationItem copyWith({bool? isRead}) {
    return LocalNotificationItem(
      id: id,
      title: title,
      body: body,
      timestamp: timestamp,
      isRead: isRead ?? this.isRead,
    );
  }
}

class NotificationCenterService {
  static const String _kPrefNotificationsList = 'local_notifications_list';
  static const String kPrefEnableMonitoringReminders = 'enable_monitoring_reminders';
  static const String kPrefEnableDailyReminders = 'enable_daily_reminders';
  static const String kPrefEnableApprovalNotifications = 'enable_approval_notifications';

  Future<List<LocalNotificationItem>> getNotifications() async {
    final prefs = await SharedPreferences.getInstance();
    final jsonStr = prefs.getString(_kPrefNotificationsList);
    if (jsonStr == null || jsonStr.isEmpty) return [];

    try {
      final List<dynamic> jsonList = jsonDecode(jsonStr);
      return jsonList.map((e) => LocalNotificationItem.fromJson(e as Map<String, dynamic>)).toList();
    } catch (e) {
      return [];
    }
  }

  Future<void> saveNotification(LocalNotificationItem notification) async {
    final prefs = await SharedPreferences.getInstance();
    final notifications = await getNotifications();
    notifications.insert(0, notification); // Insert at beginning

    // Keep only last 100 notifications to prevent storage bloat
    if (notifications.length > 100) {
      notifications.removeRange(100, notifications.length);
    }

    final jsonList = notifications.map((e) => e.toJson()).toList();
    await prefs.setString(_kPrefNotificationsList, jsonEncode(jsonList));
  }

  Future<void> markAsRead(String id) async {
    final prefs = await SharedPreferences.getInstance();
    final notifications = await getNotifications();
    final updatedList = notifications.map((n) {
      if (n.id == id) {
        return n.copyWith(isRead: true);
      }
      return n;
    }).toList();

    final jsonList = updatedList.map((e) => e.toJson()).toList();
    await prefs.setString(_kPrefNotificationsList, jsonEncode(jsonList));
  }

  Future<void> markAllAsRead() async {
    final prefs = await SharedPreferences.getInstance();
    final notifications = await getNotifications();
    final updatedList = notifications.map((n) => n.copyWith(isRead: true)).toList();

    final jsonList = updatedList.map((e) => e.toJson()).toList();
    await prefs.setString(_kPrefNotificationsList, jsonEncode(jsonList));
  }

  Future<void> clearAll() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_kPrefNotificationsList);
  }

  // Settings
  Future<bool> isMonitoringReminderEnabled() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool(kPrefEnableMonitoringReminders) ?? true; // Default true
  }

  Future<void> setMonitoringReminderEnabled(bool enabled) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(kPrefEnableMonitoringReminders, enabled);
  }

  Future<bool> isDailyReminderEnabled() async {
    final prefs = await SharedPreferences.getInstance();
    // Default false since it's a new feature and timezone based scheduling isn't fully set up yet
    return prefs.getBool(kPrefEnableDailyReminders) ?? false; 
  }

  Future<void> setDailyReminderEnabled(bool enabled) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(kPrefEnableDailyReminders, enabled);
  }

  Future<bool> isApprovalNotificationEnabled() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool(kPrefEnableApprovalNotifications) ?? true; // Default true
  }

  Future<void> setApprovalNotificationEnabled(bool enabled) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(kPrefEnableApprovalNotifications, enabled);
  }
}
