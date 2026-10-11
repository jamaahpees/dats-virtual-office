-- ============================================================
-- MIGRATION 08: RPC pn_admin_delete_user
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Admin function to delete user by session token.
--   Adapted from public.admin_delete_user_by_session for preskal_new schema.
--   Fixes dangling RPC called by Flutter app (lib/services/admin_user_service.dart:188).
-- ============================================================

CREATE OR REPLACE FUNCTION preskal_new.pn_admin_delete_user(
    p_admin_session_token text,
    p_target_username text
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
BEGIN
    -- Verify admin session
    PERFORM preskal_new.pn_require_admin_session(p_admin_session_token);

    -- Revoke any admin sessions for the target user
    PERFORM preskal_new.pn_revoke_admin_sessions(p_target_username, 'user-deleted');
    
    -- Delete the user (but protect admin accounts)
    DELETE FROM preskal_new.app_users
    WHERE username = p_target_username
      AND lower(role) <> 'admin';
    
    IF NOT FOUND THEN
        RAISE EXCEPTION 'User tidak ditemukan atau tidak dapat dihapus (admin tidak bisa dihapus)' USING errcode = 'P0001';
    END IF;
END;
$$;

-- Grant execute permissions
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_delete_user(text, text) TO anon, authenticated;
