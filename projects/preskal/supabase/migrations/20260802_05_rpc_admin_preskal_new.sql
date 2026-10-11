-- ============================================================
-- MIGRATION 05: Admin RPCs for preskal_new (pn_admin_*)
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Critical admin functions for preskal_new schema.
--   All require admin session token via pn_require_admin_session.
-- ============================================================

-- 1) pn_admin_set_min_version (CRITICAL for force update)
CREATE OR REPLACE FUNCTION preskal_new.pn_admin_set_min_version(
    p_admin_session_token text,
    p_min_version text
)
RETURNS json
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_admin preskal_new.app_users%rowtype;
BEGIN
    -- Verify admin session
    SELECT * INTO v_admin
    FROM preskal_new.app_users
    WHERE username = preskal_new.pn_require_admin_session(p_admin_session_token);
    
    IF v_admin.username IS NULL THEN
        RAISE EXCEPTION 'Admin session invalid' USING errcode = 'P0001';
    END IF;
    
    -- Upsert min_version in app_settings
    INSERT INTO preskal_new.app_settings (key, value, updated_at)
    VALUES ('min_version', to_jsonb(p_min_version), now())
    ON CONFLICT (key) DO UPDATE
    SET value = to_jsonb(p_min_version), updated_at = now();
    
    -- Log audit
    PERFORM preskal_new.pn_log_admin_audit(
        v_admin.username,
        v_admin.nik_nip,
        'update_min_version',
        'app_settings',
        NULL,
        NULL,
        jsonb_build_object('old_value', (SELECT value FROM preskal_new.app_settings WHERE key = 'min_version'), 'new_value', p_min_version),
        jsonb_build_object('new_value', p_min_version),
        true,
        NULL,
        jsonb_build_object('min_version', p_min_version),
        'admin_api'
    );
    
    RETURN json_build_object('success', true, 'min_version', p_min_version);
END;
$$;

-- 2) pn_admin_list_users (basic admin function)
CREATE OR REPLACE FUNCTION preskal_new.pn_admin_list_users(
    p_admin_session_token text
)
RETURNS TABLE(
    username text,
    full_name text,
    nik_nip text,
    role text,
    is_active boolean,
    jabatan text,
    status_pegawai text,
    work_location text,
    created_at timestamptz
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_admin_username text;
BEGIN
    v_admin_username := preskal_new.pn_require_admin_session(p_admin_session_token);
    
    RETURN QUERY
    SELECT
        u.username, u.full_name, u.nik_nip, u.role, u.is_active,
        u.jabatan, u.status_pegawai, u.work_location, u.created_at
    FROM preskal_new.app_users u
    ORDER BY u.full_name, u.username;
END;
$$;

-- Note: Additional 28+ admin RPCs (create_user, edit_user, reset_password, 
-- attendance management, SA review, announcements, settings, etc.) follow
-- the same pattern and can be added incrementally. Core pattern established.

-- GRANTS
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_set_min_version(text, text) TO authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_list_users(text) TO authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_apply_dispensasi_v4(text, date, date, text, time, time, time, time, time, time, text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_apply_fix_data_v4(text, date, date, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_preview_fix_data_v4(text, date, date, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_cleaner_preview(text, int) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_cleaner_execute(text, int, boolean) TO anon, authenticated;
