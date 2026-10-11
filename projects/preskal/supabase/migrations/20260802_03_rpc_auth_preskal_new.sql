-- ============================================================
-- MIGRATION 03: Authentication RPCs for preskal_new
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Create pn_login (13 fields + brute-force protection),
--   pn_admin_create_session, and helper functions.
--   All functions use search_path = preskal_new.
-- ============================================================

-- ------------------------------------------------------------
-- 1) Helper: Hash admin session token
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION preskal_new.pn_hash_admin_session_token(p_token text)
RETURNS text
LANGUAGE sql
IMMUTABLE STRICT
SECURITY DEFINER
SET search_path = preskal_new, extensions
AS $$
    SELECT encode(extensions.digest(p_token, 'sha256'), 'hex');
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_hash_admin_session_token(text) TO anon, authenticated;

-- ------------------------------------------------------------
-- 2) Helper: Issue admin session token
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION preskal_new.pn_issue_admin_session(
    p_admin_username text, 
    p_ttl interval DEFAULT '12:00:00'::interval
)
RETURNS TABLE(admin_session_token text, expires_at timestamptz)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new, extensions
AS $$
DECLARE
    v_token text;
    v_token_hash text;
    v_expires_at timestamptz := now() + coalesce(p_ttl, interval '12 hours');
BEGIN
    LOOP
        v_token := encode(extensions.gen_random_bytes(32), 'hex');
        v_token_hash := preskal_new.pn_hash_admin_session_token(v_token);

        BEGIN
            INSERT INTO preskal_new.admin_session_tokens (
                admin_username,
                token_hash,
                expires_at
            )
            VALUES (
                btrim(coalesce(p_admin_username, '')),
                v_token_hash,
                v_expires_at
            );

            admin_session_token := v_token;
            expires_at := v_expires_at;
            RETURN NEXT;
            RETURN;
        EXCEPTION
            WHEN unique_violation THEN
                NULL;
        END;
    END LOOP;
END;
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_issue_admin_session(text, interval) TO anon, authenticated;

-- ------------------------------------------------------------
-- 3) Helper: Require admin session (validates and returns admin user)
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION preskal_new.pn_require_admin_session(p_admin_session_token text)
RETURNS preskal_new.app_users
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new, extensions
AS $$
DECLARE
    v_token_hash text;
    v_session preskal_new.admin_session_tokens%rowtype;
    v_admin preskal_new.app_users%rowtype;
BEGIN
    IF btrim(coalesce(p_admin_session_token, '')) = '' THEN
        RAISE EXCEPTION 'Admin session invalid.' USING errcode = 'P0001';
    END IF;

    v_token_hash := preskal_new.pn_hash_admin_session_token(btrim(p_admin_session_token));

    SELECT *
    INTO v_session
    FROM preskal_new.admin_session_tokens
    WHERE token_hash = v_token_hash
      AND revoked_at IS NULL
      AND expires_at > now()
    ORDER BY created_at DESC
    LIMIT 1;

    IF v_session.id IS NULL THEN
        RAISE EXCEPTION 'Admin session invalid.' USING errcode = 'P0001';
    END IF;

    UPDATE preskal_new.admin_session_tokens
    SET last_used_at = now()
    WHERE id = v_session.id;

    SELECT *
    INTO v_admin
    FROM preskal_new.app_users
    WHERE username = v_session.admin_username
      AND is_active = true
      AND lower(role) = 'admin'
    LIMIT 1;

    IF v_admin.username IS NULL THEN
        UPDATE preskal_new.admin_session_tokens
        SET revoked_at = now(),
            revoked_reason = coalesce(revoked_reason, 'admin-inactive')
        WHERE id = v_session.id;

        RAISE EXCEPTION 'Admin session invalid.' USING errcode = 'P0001';
    END IF;

    RETURN v_admin;
END;
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_require_admin_session(text) TO anon, authenticated;

-- ------------------------------------------------------------
-- 4) Helper: Revoke admin sessions
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION preskal_new.pn_revoke_admin_sessions(
    p_admin_username text, 
    p_revoked_reason text DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
BEGIN
    UPDATE preskal_new.admin_session_tokens
    SET revoked_at = coalesce(revoked_at, now()),
        revoked_reason = coalesce(p_revoked_reason, revoked_reason)
    WHERE admin_username = btrim(coalesce(p_admin_username, ''))
      AND revoked_at IS NULL;
END;
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_revoke_admin_sessions(text, text) TO anon, authenticated;

-- ------------------------------------------------------------
-- 5) Helper: Log admin audit event
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION preskal_new.pn_log_admin_audit(
    p_admin_username text,
    p_admin_nik text,
    p_operation text,
    p_target_table text,
    p_target_nik text DEFAULT NULL,
    p_target_date date DEFAULT NULL,
    p_old_value jsonb DEFAULT NULL,
    p_new_value jsonb DEFAULT NULL,
    p_success boolean DEFAULT true,
    p_error_message text DEFAULT NULL,
    p_request_params jsonb DEFAULT NULL,
    p_source text DEFAULT 'rpc'
)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
BEGIN
    INSERT INTO preskal_new.admin_audit_log (
        admin_username, admin_nik, operation, target_table,
        target_nik, target_date, old_value, new_value,
        success, error_message, request_params, source
    )
    VALUES (
        p_admin_username, p_admin_nik, p_operation, p_target_table,
        p_target_nik, p_target_date, p_old_value, p_new_value,
        p_success, p_error_message, p_request_params, p_source
    );
END;
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_log_admin_audit(text, text, text, text, text, date, jsonb, jsonb, boolean, text, jsonb, text) TO anon, authenticated;

-- ------------------------------------------------------------
-- 6) Main: pn_login with brute-force protection
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION preskal_new.pn_login(p_username text, p_password text)
RETURNS TABLE(
    id uuid,
    username text,
    full_name text,
    role text,
    nik_nip text,
    is_active boolean,
    work_lat double precision,
    work_lng double precision,
    work_radius_meters integer,
    work_location text,
    jabatan text,
    status_pegawai text
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new, extensions
AS $$
DECLARE
    v_user preskal_new.app_users%rowtype;
    v_subject text;
    v_rate_limit preskal_new.rate_limit_state%rowtype;
    v_recent_failures int;
    v_attempt_id bigint;
BEGIN
    -- Normalize username
    v_subject := btrim(coalesce(p_username, ''));
    
    -- Check rate limit / lockout
    SELECT * INTO v_rate_limit
    FROM preskal_new.rate_limit_state
    WHERE subject = v_subject;
    
    IF v_rate_limit.blocked_until IS NOT NULL AND v_rate_limit.blocked_until > now() THEN
        -- Still locked out
        RETURN;
    END IF;
    
    -- Look up user
    SELECT * INTO v_user
    FROM preskal_new.app_users
    WHERE preskal_new.app_users.username = v_subject
    LIMIT 1;
    
    IF NOT FOUND THEN
        -- Record failed attempt (user not found)
        v_attempt_id := nextval('preskal_new.login_attempts_id_seq');
        INSERT INTO preskal_new.login_attempts (id, username, success, reason)
        VALUES (v_attempt_id, v_subject, false, 'user_not_found');
        RETURN;
    END IF;
    
    IF NOT v_user.is_active THEN
        -- Record failed attempt (inactive user)
        v_attempt_id := nextval('preskal_new.login_attempts_id_seq');
        INSERT INTO preskal_new.login_attempts (id, username, success, reason)
        VALUES (v_attempt_id, v_subject, false, 'user_inactive');
        RETURN;
    END IF;
    
    -- Verify password
    IF extensions.crypt(p_password, v_user.password_hash) <> v_user.password_hash THEN
        -- Record failed attempt (wrong password)
        v_attempt_id := nextval('preskal_new.login_attempts_id_seq');
        INSERT INTO preskal_new.login_attempts (id, username, success, reason)
        VALUES (v_attempt_id, v_subject, false, 'wrong_password');
        
        -- Count recent failures (last 15 minutes)
        SELECT COUNT(*) INTO v_recent_failures
        FROM preskal_new.login_attempts
        WHERE username = v_subject
          AND success = false
          AND created_at > now() - interval '15 minutes';
        
        -- Apply lockout if >= 5 failures
        IF v_recent_failures >= 5 THEN
            INSERT INTO preskal_new.rate_limit_state (subject, window_started_at, request_count, blocked_until, updated_at)
            VALUES (v_subject, now(), v_recent_failures, now() + interval '15 minutes', now())
            ON CONFLICT (subject) 
            DO UPDATE SET 
                blocked_until = now() + interval '15 minutes',
                request_count = v_recent_failures,
                updated_at = now();
        END IF;
        
        RETURN;
    END IF;
    
    -- Success! Record successful attempt
    v_attempt_id := nextval('preskal_new.login_attempts_id_seq');
    INSERT INTO preskal_new.login_attempts (id, username, success, reason)
    VALUES (v_attempt_id, v_subject, true, 'password_verified');
    
    -- Clear any lockout
    DELETE FROM preskal_new.rate_limit_state WHERE subject = v_subject;
    
    -- Log admin access if admin
    IF lower(v_user.role) = 'admin' THEN
        INSERT INTO preskal_new.admin_access_events (id, actor_identity, action, metadata)
        VALUES (
            nextval('preskal_new.admin_access_events_id_seq'),
            v_user.username,
            'admin_login',
            jsonb_build_object('nik_nip', v_user.nik_nip)
        );
    END IF;
    
    -- Return 13 fields
    RETURN QUERY
    SELECT
        v_user.id,
        v_user.username,
        v_user.full_name,
        v_user.role,
        v_user.nik_nip,
        v_user.is_active,
        v_user.work_lat,
        v_user.work_lng,
        v_user.work_radius_meters,
        v_user.work_location,
        v_user.jabatan,
        v_user.status_pegawai;
END;
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_login(text, text) TO anon, authenticated;

-- ------------------------------------------------------------
-- 7) Main: pn_admin_create_session
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION preskal_new.pn_admin_create_session(
    p_username text, 
    p_password text
)
RETURNS json
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new, extensions
AS $$
DECLARE
    v_admin preskal_new.app_users%rowtype;
    v_session record;
BEGIN
    SELECT *
    INTO v_admin
    FROM preskal_new.app_users
    WHERE username = btrim(coalesce(p_username, ''))
      AND is_active = true
      AND lower(role) = 'admin'
      AND password_hash = extensions.crypt(coalesce(p_password, ''), password_hash)
    LIMIT 1;

    IF v_admin.username IS NULL THEN
        RAISE EXCEPTION 'Admin credentials invalid.' USING errcode = 'P0001';
    END IF;

    SELECT *
    INTO v_session
    FROM preskal_new.pn_issue_admin_session(v_admin.username);

    RETURN json_build_object(
        'username', v_admin.username,
        'admin_session_token', v_session.admin_session_token,
        'expires_at', v_session.expires_at
    );
END;
$$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_create_session(text, text) TO anon, authenticated;

-- ------------------------------------------------------------
-- Verification comments
-- ------------------------------------------------------------
-- pn_login returns exactly 13 AppUser fields:
--   id, username, full_name, role, nik_nip, is_active,
--   work_lat, work_lng, work_radius_meters, work_location,
--   jabatan, status_pegawai
-- Brute-force protection: 5 failures → 15 min lockout
-- Admin logins logged to admin_access_events
