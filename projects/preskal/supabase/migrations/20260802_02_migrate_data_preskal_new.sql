-- ============================================================
-- MIGRATION 02: Migrate data to preskal_new
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Copy all data from production schemas to preskal_new.
--   Sources: public (12 tables), app_security (4 tables), private (3 tables)
--   Idempotent: ON CONFLICT DO NOTHING on all inserts
--   Password hashes are preserved.
-- ============================================================

-- ------------------------------------------------------------
-- 1) Core data from public schema
-- ------------------------------------------------------------

-- 1.1 app_users (95 rows, includes password_hash)
INSERT INTO preskal_new.app_users (
    id, username, password_hash, role, is_active, nik_nip, full_name,
    created_at, updated_at, work_lat, work_lng, work_radius_meters,
    jabatan, status_pegawai, work_location, employee_type, identity_type, snvt
)
SELECT 
    id, username, password_hash, role, is_active, nik_nip, full_name,
    created_at, updated_at, work_lat, work_lng, work_radius_meters,
    jabatan, status_pegawai, work_location, employee_type, identity_type, snvt
FROM public.app_users
ON CONFLICT (username) DO NOTHING;

-- 1.2 attendance_daily (3368 rows)
INSERT INTO preskal_new.attendance_daily (
    id, nik_nip, tanggal, nama, jam_masuk, lokasi_masuk, lat_masuk, lng_masuk,
    jam_pulang, lokasi_pulang, lat_pulang, lng_pulang, type_terakhir, lokasi_terakhir,
    lat_terakhir, lng_terakhir, created_at, updated_at, drive_file_id, drive_url,
    sheet_synced, jam_monitoring, drive_url_masuk, drive_url_pulang, jam_mon1, 
    drive_url_mon1, jam_mon2, drive_url_mon2, jam_mon3, drive_url_mon3, jam_mon4, 
    drive_url_mon4, sync_masuk, sync_pulang, sync_mon1, sync_mon2, sync_mon3, sync_mon4,
    dispensation_reason, dispensation_applied_by, dispensation_applied_at,
    durasi_kerja_minutes, is_kurang_jam, deficit_minutes, is_terlambat,
    keterlambatan_minutes, is_kompensasi, last_calculated_at, sa_type
)
SELECT 
    id, nik_nip, tanggal, nama, jam_masuk, lokasi_masuk, lat_masuk, lng_masuk,
    jam_pulang, lokasi_pulang, lat_pulang, lng_pulang, type_terakhir, lokasi_terakhir,
    lat_terakhir, lng_terakhir, created_at, updated_at, drive_file_id, drive_url,
    sheet_synced, jam_monitoring, drive_url_masuk, drive_url_pulang, jam_mon1, 
    drive_url_mon1, jam_mon2, drive_url_mon2, jam_mon3, drive_url_mon3, jam_mon4, 
    drive_url_mon4, sync_masuk, sync_pulang, sync_mon1, sync_mon2, sync_mon3, sync_mon4,
    dispensation_reason, dispensation_applied_by, dispensation_applied_at,
    durasi_kerja_minutes, is_kurang_jam, deficit_minutes, is_terlambat,
    keterlambatan_minutes, is_kompensasi, last_calculated_at, sa_type
FROM public.attendance_daily
ON CONFLICT (nik_nip, tanggal) DO NOTHING;

-- 1.3 special_attendance_requests (1070 rows)
INSERT INTO preskal_new.special_attendance_requests (
    id, requester_identity, type, selected_date, attendance_time, keterangan,
    attachment_image_path, review_status, reject_reason, reviewed_by, reviewed_at,
    created_at, updated_at, attachment_url, end_date, requester_name
)
SELECT 
    id, requester_identity, type, selected_date, attendance_time, keterangan,
    attachment_image_path, review_status, reject_reason, reviewed_by, reviewed_at,
    created_at, updated_at, attachment_url, end_date, requester_name
FROM public.special_attendance_requests
ON CONFLICT (id) DO NOTHING;

-- 1.4 announcements (2 rows)
INSERT INTO preskal_new.announcements (
    id, title, content, is_active, priority, created_by_username, created_at, updated_at
)
SELECT 
    id, title, content, is_active, priority, created_by_username, created_at, updated_at
FROM public.announcements
ON CONFLICT (id) DO NOTHING;

-- 1.5 institution_settings (1 row)
INSERT INTO preskal_new.institution_settings (
    id, instansi_name, logo_url, logo_storage_path, signer_name, signer_role,
    signer_signature_url, signer_signature_storage_path, updated_at, updated_by_username
)
SELECT 
    id, instansi_name, logo_url, logo_storage_path, signer_name, signer_role,
    signer_signature_url, signer_signature_storage_path, updated_at, updated_by_username
FROM public.institution_settings
ON CONFLICT (id) DO NOTHING;

-- 1.6 admin_audit_log (31011 rows)
INSERT INTO preskal_new.admin_audit_log (
    id, created_at, admin_username, admin_nik, operation, target_table,
    target_nik, target_date, old_value, new_value, success, error_message,
    request_params, source
)
SELECT 
    id, created_at, admin_username, admin_nik, operation, target_table,
    target_nik, target_date, old_value, new_value, success, error_message,
    request_params, source
FROM public.admin_audit_log
ON CONFLICT (id) DO NOTHING;

-- 1.7 app_settings (2 rows)
INSERT INTO preskal_new.app_settings (key, value, updated_at)
SELECT key, value, updated_at
FROM public.app_settings
ON CONFLICT (key) DO NOTHING;

-- 1.8 attendance_queue (0 rows, but include for completeness)
INSERT INTO preskal_new.attendance_queue (
    id, source, nama, nik_nip, attendance_type, lokasi, lat, lng,
    attendance_datetime, attendance_date, attendance_time, payload,
    status, processed_at, failure_reason, created_at, updated_at
)
SELECT 
    id, source, nama, nik_nip, attendance_type, lokasi, lat, lng,
    attendance_datetime, attendance_date, attendance_time, payload,
    status, processed_at, failure_reason, created_at, updated_at
FROM public.attendance_queue
ON CONFLICT (id) DO NOTHING;

-- 1.9 antrian (0 rows, but include for completeness)
INSERT INTO preskal_new.antrian (
    id, nik_nip, nama, type, tanggal, attachment_url, created_at
)
SELECT 
    id, nik_nip, nama, type, tanggal, attachment_url, created_at
FROM public.antrian
ON CONFLICT (id) DO NOTHING;

-- ------------------------------------------------------------
-- 2) Private schema tables
-- ------------------------------------------------------------

-- 2.1 user_work_locations (123 rows)
INSERT INTO preskal_new.user_work_locations (
    id, username, location_name, work_lat, work_lng, work_radius_meters,
    is_active, created_at, updated_at
)
SELECT 
    id, username, location_name, work_lat, work_lng, work_radius_meters,
    is_active, created_at, updated_at
FROM private.user_work_locations
ON CONFLICT (id) DO NOTHING;

-- 2.2 admin_location_radius_presets (0 rows)
INSERT INTO preskal_new.admin_location_radius_presets (
    id, admin_username, preset_name, work_location, work_lat, work_lng,
    work_radius_meters, created_at, updated_at
)
SELECT 
    id, admin_username, preset_name, work_location, work_lat, work_lng,
    work_radius_meters, created_at, updated_at
FROM private.admin_location_radius_presets
ON CONFLICT (id) DO NOTHING;

-- 2.3 admin_session_tokens (133 rows)
INSERT INTO preskal_new.admin_session_tokens (
    id, admin_username, token_hash, created_at, expires_at, last_used_at,
    revoked_at, revoked_reason
)
SELECT 
    id, admin_username, token_hash, created_at, expires_at, last_used_at,
    revoked_at, revoked_reason
FROM private.admin_session_tokens
ON CONFLICT (id) DO NOTHING;

-- ------------------------------------------------------------
-- 3) app_security schema (brute-force protection tables)
-- ------------------------------------------------------------

-- 3.1 login_attempts (0 rows)
INSERT INTO preskal_new.login_attempts (
    id, created_at, username, client_ip, user_agent, success, reason
)
SELECT 
    id, created_at, username, client_ip, user_agent, success, reason
FROM app_security.login_attempts
ON CONFLICT (id) DO NOTHING;

-- 3.2 rate_limit_state (0 rows)
INSERT INTO preskal_new.rate_limit_state (
    subject, window_started_at, request_count, blocked_until, updated_at
)
SELECT 
    subject, window_started_at, request_count, blocked_until, updated_at
FROM app_security.rate_limit_state
ON CONFLICT (subject) DO NOTHING;

-- 3.3 admin_ip_rules (0 rows)
INSERT INTO preskal_new.admin_ip_rules (
    id, created_at, cidr_block, is_allow, note, active
)
SELECT 
    id, created_at, cidr_block, is_allow, note, active
FROM app_security.admin_ip_rules
ON CONFLICT (id) DO NOTHING;

-- 3.4 admin_access_events (0 rows)
INSERT INTO preskal_new.admin_access_events (
    id, created_at, actor_identity, action, route, metadata
)
SELECT 
    id, created_at, actor_identity, action, route, metadata
FROM app_security.admin_access_events
ON CONFLICT (id) DO NOTHING;

-- ------------------------------------------------------------
-- 4) Verification counts (for manual check)
-- ------------------------------------------------------------
-- Expected after migration (based on production counts at 2026-08-02):
-- app_users: 95
-- attendance_daily: 3368
-- special_attendance_requests: 1070
-- announcements: 2
-- institution_settings: 1
-- admin_audit_log: 31011
-- app_settings: 2
-- attendance_queue: 0
-- antrian: 0
-- user_work_locations: 123
-- admin_location_radius_presets: 0
-- admin_session_tokens: 133
-- login_attempts: 0
-- rate_limit_state: 0
-- admin_ip_rules: 0
-- admin_access_events: 0
