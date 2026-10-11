-- ============================================================
-- MIGRATION 07: Row Level Security + Grants for preskal_new
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Enable RLS on all preskal_new tables with policies.
--   Most access via SECURITY DEFINER RPCs, but direct table access
--   needs appropriate policies.
-- ============================================================

-- ============================================================
-- 1) ENABLE ROW LEVEL SECURITY on all tables
-- ============================================================
ALTER TABLE preskal_new.app_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.attendance_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.special_attendance_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.announcements ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.institution_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.admin_audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.app_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.attendance_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.antrian ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.user_work_locations ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.admin_location_radius_presets ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.admin_session_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.login_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.rate_limit_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.admin_ip_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.admin_access_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.laporan_kendala ENABLE ROW LEVEL SECURITY;
ALTER TABLE preskal_new.conversation_logs ENABLE ROW LEVEL SECURITY;

-- ============================================================
-- 2) POLICIES (permissive - most access via SECURITY DEFINER RPCs)
-- ============================================================

-- laporan_kendala: NO direct INSERT policy (SECURITY HARDENING)
-- Policy "laporan_insert_anon" was removed to prevent bypass of rate limiting.
-- All inserts MUST go through pn_insert_laporan() RPC which enforces 5/day limit.
-- Admin access via pn_list_laporan_admin/pn_update_laporan_status (SECURITY DEFINER).
-- Direct table access blocked by RLS (enabled, no policies = deny all).

-- Note: Other tables rely on SECURITY DEFINER RPCs for access control.
-- Direct table access is blocked by default (RLS enabled, no policies = deny all).
-- This is intentional - all access should go through pn_* RPCs which have
-- proper authentication and authorization logic.

-- ============================================================
-- 3) TABLE GRANTS (allow RPC access)
-- ============================================================
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA preskal_new TO anon, authenticated;

-- ============================================================
-- 4) SEQUENCE GRANTS
-- ============================================================
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA preskal_new TO anon, authenticated;
