-- ============================================================
-- MIGRATION: fix_pn_admin_list_users_missing_work_radius_meters
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-04
-- Deskripsi: Fix missing work_radius_meters column on RETURNS TABLE
--   pn_admin_list_users. Fungsi live tidak mengembalikan kolom
--   work_radius_meters padahal preskal_new.app_users.work_radius_meters
--   ada (integer NOT NULL DEFAULT 100) dan frontend parseAppUserRecord
--   mewajibkan field tersebut. Hanya menyentuh schema preskal_new.
-- ============================================================

DROP FUNCTION IF EXISTS preskal_new.pn_admin_list_users(text);

CREATE FUNCTION preskal_new.pn_admin_list_users(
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
    work_radius_meters double precision,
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
        u.jabatan, u.status_pegawai, u.work_location,
        u.work_radius_meters::double precision,
        u.created_at
    FROM preskal_new.app_users u
    ORDER BY u.full_name, u.username;
END;
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_list_users(text) TO authenticated;