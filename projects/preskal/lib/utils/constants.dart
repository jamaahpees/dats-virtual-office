const String kWebhookUrl =
    'https://n8n.hanzserver.web.id/webhook/preskalv-attendance-v2';
const String kLoginWebhookUrl =
    'https://n8n.hanzserver.web.id/webhook/auth-login';
const String kLoginWebhookBasicAuthUsername = 'preskal_app';
const String kLoginWebhookBasicAuthPassword = 'SecurePreskal2026';
const String kSupabaseUrl = 'https://cxlraxlfebxtptiswook.supabase.co';
const String kSupabasePublishableKey =
    'sb_publishable_teiD7yDJIYz2sahgCo2oFQ_Ku6Y_OHq';
const double kGpsAccuracyThreshold = 100.0; // in meters
const int kNetworkTimeoutSeconds = 30;
const int kNtpTimeoutSeconds = 10;
const String kPrefUsername = 'username';
const String kPrefIsTester = 'is_tester';
const String kPrefUserRole = 'user_role';
const String kPrefUserPassword = 'user_password';
const String kPrefAdminSessionToken = 'admin_session_token';
const String kPrefUserFullName = 'user_full_name';
const String kPrefUserNikNip = 'user_nik_nip';
const String kPrefUserWorkLat = 'user_work_lat';
const String kPrefUserWorkLng = 'user_work_lng';
const String kPrefUserWorkRadiusMeters = 'user_work_radius_meters';
const String kTesterUsername = 'dumy';
const String kTesterPassword = 'dumy';
const String kTesterAdminSessionToken = 'tester-bypass-admin-session-token';
const String kPrefAttendanceHistory = 'attendance_history';
const String kPrefProfileName = 'profile_name';
const String kPrefProfileEmployeeType = 'profile_employee_type';
const String kPrefProfileIdentityType = 'profile_identity_type';
const String kPrefProfileIdentityNumber = 'profile_identity_number';
const String kPrefProfileWorkLocation = 'profile_work_location';
const String kPrefUserWorkLocationsCache = 'user_work_locations_cache';
const String kPrefProfileSnvt = 'profile_snvt';
const String kPrefProfileJabatan = 'profile_jabatan';
const String kPrefProfileStatusPegawai = 'profile_status_pegawai';
const String kPrefPendingAttendanceQueue = 'pending_attendance_queue';
const String kPrefPendingSpecialAttendanceQueue =
    'pending_special_attendance_queue';
const String kPrefLastMonitoringTime = 'last_monitoring_time';
const String kPrefLastMonitoringReminderTime = 'last_monitoring_reminder_time';
const String kPrefLastShownPopupAnnouncementIds =
    'last_shown_popup_announcement_ids';
const int kPopupAutoCloseSeconds = 15;
const String kPrefLastActionTime = 'last_action_time';
const String kPrefLastActionType = 'last_action_type';
const String kPrefLastTrustedTimeUtc = 'last_trusted_time_utc';
const String kPrefLastTrustedDeviceTimeUtc = 'last_trusted_device_time_utc';
const String kPrefLastSeenDeviceTimeUtc = 'last_seen_device_time_utc';
const String kPrefMapLocationFavorites = 'map_location_favorites';
const double kDefaultMapLatTarakan = 3.3254742475410577;
const double kDefaultMapLngTarakan = 117.58197895898047;
const int kMinWorkRadiusMeters = 50;
const int kSliderMaxWorkRadiusMeters = 5000;
const int kMaxWorkRadiusMeters = 50000;
const int kTimeRollbackToleranceSeconds = 300;
const String kTimeAnomalyMessage =
    'Anda memundurkan waktu. Silakan sinkron waktu otomatis atau pastikan jaringan seluler/data menyala.';
const double kFaceMinWidthRatio = 0.22;
const double kFaceMinHeightRatio = 0.30;
const double kFaceCenterToleranceRatio = 0.12;
const double kFaceMaxYawDegrees = 15.0;
const double kFaceMaxPitchDegrees = 15.0;
const double kFaceMaxRollDegrees = 12.0;
const int kFaceMinimumQualityScore = 60;
const int kRequiredStableFaceFrames = 4;
const double kFaceStabilityCenterDeltaRatio = 0.05;
const double kFaceStabilitySizeDeltaRatio = 0.08;
const int kFaceMinimumQualityScoreMin = 1;
const int kFaceMinimumQualityScoreMax = 100;
const String kPrefFaceMinimumQualityScore = 'face_minimum_quality_score';

const String kPrefSpecialPermIzin = 'special_perm_izin';
const String kPrefSpecialPermSakit = 'special_perm_sakit';
const String kPrefSpecialPermCuti = 'special_perm_cuti';

// Attendance separator hour (24-hour format)
const int kAttendanceSeparatorHour = 12;
const int kEarliestCheckInHour = 4;
const int kWorkdayEndHour = 16;
const int kMonitoringIntervalHours = 2;

int normalizeFaceMinimumQualityScore(int? value) {
  final resolved = value ?? kFaceMinimumQualityScore;
  if (resolved < kFaceMinimumQualityScoreMin) {
    return kFaceMinimumQualityScoreMin;
  }

  if (resolved > kFaceMinimumQualityScoreMax) {
    return kFaceMinimumQualityScoreMax;
  }

  return resolved;
}
