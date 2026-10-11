import 'package:aplikasiabsensi/models/announcement.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import '../utils/constants.dart';

class AnnouncementService {
  final SupabaseClient _client = Supabase.instance.client;

  Future<List<Announcement>> getActiveAnnouncements() async {
    try {
      final response = await _client.rpc('pn_get_active_announcements');
      if (response == null) return [];

      final List<dynamic> data = response as List<dynamic>;
      return data
          .map((item) => Announcement.fromJson(item as Map<String, dynamic>))
          .toList();
    } catch (e) {
      throw Exception('Gagal memuat pengumuman: $e');
    }
  }

  /// Fetch announcements marked as popup (is_active AND is_popup).
  /// Used by the dashboard to show auto-popup on launch.
  Future<List<Announcement>> getPopupAnnouncements() async {
    try {
      final response = await _client.rpc('pn_get_popup_announcements');
      if (response == null) return [];

      final List<dynamic> data = response as List<dynamic>;
      return data
          .map((item) => Announcement.fromJson(item as Map<String, dynamic>))
          .toList();
    } catch (e) {
      throw Exception('Gagal memuat popup pengumuman: $e');
    }
  }

  Future<Announcement?> getAnnouncementById(String id) async {
    try {
      final response = await _client.rpc('pn_get_announcement_by_id', params: {
        'p_announcement_id': id,
      });

      if (response == null) return null;

      final data = response as Map<String, dynamic>;
      return Announcement.fromJson(data);
    } catch (e) {
      throw Exception('Gagal memuat detail pengumuman: $e');
    }
  }

  Future<Announcement> adminCreateAnnouncement({
    required String adminUsername,
    required String adminPassword,
    required String title,
    required String content,
    int priority = 0,
    bool isPopup = false,
  }) async {
    try {
      final response = await _client.rpc('pn_admin_create_announcement', params: {
        'p_admin_username': adminUsername,
        'p_admin_password': adminPassword,
        'p_title': title,
        'p_content': content,
        'p_priority': priority,
        'p_is_popup': isPopup,
      });

      if (response == null) {
        throw Exception('Gagal membuat pengumuman');
      }

      return Announcement.fromJson(response as Map<String, dynamic>);
    } catch (e) {
      throw Exception('Gagal membuat pengumuman: $e');
    }
  }

  /// Create announcement using admin session token (preferred for admin users).
  /// Admin login does NOT store plaintext password in SharedPreferences,
  /// so use the session token instead.
  Future<Announcement> adminCreateAnnouncementBySession({
    required String adminSessionToken,
    required String title,
    required String content,
    int priority = 0,
    bool isPopup = false,
  }) async {
    try {
      final response = await _client.rpc(
        'pn_admin_create_announcement',
        params: {
          'p_admin_session_token': adminSessionToken,
          'p_title': title,
          'p_content': content,
          'p_priority': priority,
          'p_is_popup': isPopup,
        },
      );

      if (response == null) {
        throw Exception('Gagal membuat pengumuman');
      }

      return Announcement.fromJson(response as Map<String, dynamic>);
    } catch (e) {
      throw Exception('Gagal membuat pengumuman: $e');
    }
  }

  Future<Announcement> adminUpdateAnnouncement({
    required String adminUsername,
    required String adminPassword,
    required String id,
    String? title,
    String? content,
    int? priority,
    bool? isActive,
    bool? isPopup,
  }) async {
    try {
      final response = await _client.rpc('pn_admin_update_announcement', params: {
        'p_admin_username': adminUsername,
        'p_admin_password': adminPassword,
        'p_announcement_id': id,
        'p_title': title,
        'p_content': content,
        'p_priority': priority,
        'p_is_active': isActive,
        'p_is_popup': isPopup,
      });

      if (response == null) {
        throw Exception('Gagal mengupdate pengumuman');
      }

      return Announcement.fromJson(response as Map<String, dynamic>);
    } catch (e) {
      throw Exception('Gagal mengupdate pengumuman: $e');
    }
  }

  /// Update announcement using admin session token (preferred for admin users).
  Future<Announcement> adminUpdateAnnouncementBySession({
    required String adminSessionToken,
    required String id,
    String? title,
    String? content,
    int? priority,
    bool? isActive,
    bool? isPopup,
  }) async {
    try {
      final response = await _client.rpc(
        'pn_admin_update_announcement',
        params: {
          'p_admin_session_token': adminSessionToken,
          'p_announcement_id': id,
          'p_title': title,
          'p_content': content,
          'p_priority': priority,
          'p_is_active': isActive,
          'p_is_popup': isPopup,
        },
      );

      if (response == null) {
        throw Exception('Gagal mengupdate pengumuman');
      }

      return Announcement.fromJson(response as Map<String, dynamic>);
    } catch (e) {
      throw Exception('Gagal mengupdate pengumuman: $e');
    }
  }

  Future<bool> adminDeleteAnnouncement({
    required String adminUsername,
    required String adminPassword,
    required String id,
  }) async {
    try {
      final response = await _client.rpc('pn_admin_delete_announcement', params: {
        'p_admin_username': adminUsername,
        'p_admin_password': adminPassword,
        'p_announcement_id': id,
      });

      return response as bool? ?? false;
    } catch (e) {
      throw Exception('Gagal menghapus pengumuman: $e');
    }
  }

  /// Delete announcement using admin session token (preferred for admin users).
  Future<bool> adminDeleteAnnouncementBySession({
    required String adminSessionToken,
    required String id,
  }) async {
    try {
      final response = await _client.rpc(
        'pn_admin_delete_announcement',
        params: {
          'p_admin_session_token': adminSessionToken,
          'p_announcement_id': id,
        },
      );

      return response as bool? ?? false;
    } catch (e) {
      throw Exception('Gagal menghapus pengumuman: $e');
    }
  }

  /// Fetch all announcements (active AND inactive) for the admin management screen.
  ///
  /// Uses admin_get_all_announcements_by_session RPC with SECURITY DEFINER to
  /// bypass the RLS policy that filters is_active=true for non-admin roles.
  /// Direct table access via .from('announcements') would only return active
  /// rows because the admin login does not authenticate against Supabase Auth.
  Future<List<Announcement>> getAllAnnouncements() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final adminToken = prefs.getString(kPrefAdminSessionToken);

      if (adminToken == null || adminToken.isEmpty) {
        throw Exception('Admin not authenticated');
      }

      final response = await _client.rpc(
        'pn_admin_get_all_announcements',
        params: {'p_admin_session_token': adminToken},
      );

      if (response == null) return [];

      final List<dynamic> data = response as List<dynamic>;
      return data
          .map((item) => Announcement.fromJson(item as Map<String, dynamic>))
          .toList();
    } catch (e) {
      throw Exception('Gagal memuat daftar pengumuman: $e');
    }
  }

  Future<List<Announcement>> getAllAnnouncementsForUser() async {
    try {
      final response = await _client
          .from('announcements')
          .select()
          .order('priority', ascending: false)
          .order('created_at', ascending: false);

      final List<dynamic> data = response as List<dynamic>;
      return data
          .map((item) => Announcement.fromJson(item as Map<String, dynamic>))
          .toList();
    } catch (e) {
      throw Exception('Gagal memuat riwayat pengumuman: $e');
    }
  }
}