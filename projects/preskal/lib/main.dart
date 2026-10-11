import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:package_info_plus/package_info_plus.dart';

import 'screens/admin_user_management_screen.dart';
import 'screens/admin_employee_monitoring_screen.dart';
import 'screens/admin_special_attendance_review_screen.dart';
import 'screens/admin_announcement_management_screen.dart';
import 'screens/admin_laporan_review_screen.dart';
import 'screens/login_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/attendance_camera_screen.dart';
import 'screens/attendance_monitoring_screen.dart';
import 'screens/profile_settings_screen.dart';
import 'screens/special_attendance_request_screen.dart';
import 'screens/special_attendance_status_screen.dart';
import 'screens/announcement_list_screen.dart';
import 'screens/announcement_detail_screen.dart';
import 'screens/announcement_history_screen.dart';
import 'screens/update_required_screen.dart';
import 'models/special_attendance_request.dart';
import 'services/notification_service.dart';
import 'utils/constants.dart';
import 'utils/version_utils.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Supabase.initialize(
    url: kSupabaseUrl,
    anonKey: kSupabasePublishableKey,
    postgrestOptions: const PostgrestClientOptions(
      schema: 'preskal_new',
    ),
  );
  await NotificationService().init();

  // Version gate: check minimum required version
  String initialRoute = '/login';
  try {
    final minVersionResult = await Supabase.instance.client
        .rpc('pn_get_min_version')
        .timeout(const Duration(seconds: 5));
    
    final minVersion = minVersionResult as String? ?? '1.1.0+16';
    final packageInfo = await PackageInfo.fromPlatform();
    final installedVersion = '${packageInfo.version}+${packageInfo.buildNumber}';

    if (isVersionBelow(installedVersion, minVersion)) {
      initialRoute = '/update-required';
    } else {
      // Normal login/dashboard routing
      final prefs = await SharedPreferences.getInstance();
      final username = prefs.getString(kPrefUsername) ?? '';
      initialRoute = username.isNotEmpty ? '/dashboard' : '/login';
    }
  } catch (e) {
    // Fail-open: if version check fails (offline, RPC error), allow app to start
    debugPrint('Version gate failed (fail-open): $e');
    final prefs = await SharedPreferences.getInstance();
    final username = prefs.getString(kPrefUsername) ?? '';
    initialRoute = username.isNotEmpty ? '/dashboard' : '/login';
  }

  runApp(PresKalApp(initialRoute: initialRoute));
}

class PresKalApp extends StatelessWidget {
  const PresKalApp({super.key, required this.initialRoute});

  final String initialRoute;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'PresKal',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF2563EB),
          brightness: Brightness.light,
        ),
        useMaterial3: true,
        scaffoldBackgroundColor: const Color(0xFFF5F6FA),
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          foregroundColor: Color(0xFF111827),
          elevation: 0,
          scrolledUnderElevation: 1,
          surfaceTintColor: Colors.transparent,
          centerTitle: false,
          titleTextStyle: TextStyle(
            fontSize: 17,
            fontWeight: FontWeight.w800,
            color: Color(0xFF111827),
            letterSpacing: -0.3,
          ),
          iconTheme: IconThemeData(color: Color(0xFF6B7280), size: 22),
        ),
        cardTheme: CardThemeData(
          elevation: 0,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.all(Radius.circular(16)),
            side: BorderSide(color: Color(0xFFE5E7EB), width: 0.5),
          ),
          color: Colors.white,
          surfaceTintColor: Colors.transparent,
          margin: EdgeInsets.zero,
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: Color(0xFFE5E7EB)),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: Color(0xFFE5E7EB)),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: Color(0xFF2563EB), width: 1.5),
          ),
          errorBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: Color(0xFFEF4444)),
          ),
          disabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
            borderSide: const BorderSide(color: Color(0xFFE5E7EB)),
          ),
          labelStyle: const TextStyle(color: Color(0xFF6B7280), fontWeight: FontWeight.w500),
          floatingLabelStyle: const TextStyle(color: Color(0xFF2563EB), fontWeight: FontWeight.w600),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: const Color(0xFF2563EB),
            foregroundColor: Colors.white,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
            textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
          ),
        ),
        elevatedButtonTheme: ElevatedButtonThemeData(
          style: ElevatedButton.styleFrom(
            backgroundColor: const Color(0xFF2563EB),
            foregroundColor: Colors.white,
            elevation: 0,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
            textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
          ),
        ),
        outlinedButtonTheme: OutlinedButtonThemeData(
          style: OutlinedButton.styleFrom(
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            side: const BorderSide(color: Color(0xFFE5E7EB)),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
          ),
        ),
        textButtonTheme: TextButtonThemeData(
          style: TextButton.styleFrom(
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
          ),
        ),
        chipTheme: ChipThemeData(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          side: const BorderSide(color: Color(0xFFE5E7EB)),
          backgroundColor: Colors.white,
        ),
        dividerTheme: const DividerThemeData(
          color: Color(0xFFF3F4F6),
          thickness: 1,
        ),
        snackBarTheme: SnackBarThemeData(
          behavior: SnackBarBehavior.floating,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          backgroundColor: const Color(0xFF1F2937),
        ),
        dialogTheme: DialogThemeData(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          surfaceTintColor: Colors.transparent,
        ),
      ),
      initialRoute: initialRoute,
      routes: {
        '/update-required': (context) => const UpdateRequiredScreen(),
        '/login': (context) => const LoginScreen(),
        '/dashboard': (context) => const DashboardScreen(),
        '/camera': (context) {
          final args =
              ModalRoute.of(context)!.settings.arguments
                  as Map<String, dynamic>?;
          String type = 'masuk';
          if (args?['jenisAbsen'] != null) {
            final jenis = (args!['jenisAbsen'] as String).toLowerCase();
            if (jenis.contains('monitoring')) {
              type = 'monitoring';
            } else {
              type = jenis.contains('pulang') ? 'pulang' : 'masuk';
            }
          } else if (args?['type'] != null) {
            type = args!['type'];
          }
          return AttendanceCameraScreen(attendanceType: type);
        },
        '/monitoring': (context) => const AttendanceMonitoringScreen(),
        '/profile-settings': (context) => const ProfileSettingsScreen(),
        '/admin-users': (context) => const AdminUserManagementScreen(),
        kAdminEmployeeMonitoringRoute: (context) =>
            const AdminEmployeeMonitoringScreen(),
        SpecialAttendanceContract.adminReviewRoute: (context) =>
            const AdminSpecialAttendanceReviewScreen(),
        SpecialAttendanceContract.userSubmissionRoute: (context) =>
            const SpecialAttendanceRequestScreen(),
        SpecialAttendanceContract.userStatusRoute: (context) =>
            const SpecialAttendanceStatusScreen(),
        '/announcements': (context) => const AnnouncementListScreen(),
        '/announcement-detail': (context) => const AnnouncementDetailScreen(),
        '/announcement-history': (context) =>
            const AnnouncementHistoryScreen(),
        '/admin-announcements': (context) =>
            const AdminAnnouncementManagementScreen(),
        '/admin-laporan': (context) => const AdminLaporanReviewScreen(),
      },
    );
  }
}
