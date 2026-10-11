-- ============================================================
-- MIGRATION 06: Laporan Kendala RPCs for preskal_new
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: RPCs for "Lapor Admin" feature in preskal_new schema.
--   Adapted from sql_dispensasi/07: wa_number nullable, contact_info field.
-- ============================================================

-- 1) pn_next_laporan_id (with row lock safety)
CREATE OR REPLACE FUNCTION preskal_new.pn_next_laporan_id()
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    today_prefix text := 'LK-' || to_char(now(), 'YYYYMMDD') || '-';
    last_seq_val integer;
    new_id text;
BEGIN
    SELECT COALESCE(MAX(SPLIT_PART(laporan_id, '-', 3)::integer), 0)
    INTO last_seq_val
    FROM preskal_new.laporan_kendala
    WHERE laporan_id LIKE today_prefix || '%'
    FOR UPDATE;  -- Row lock for safety
    
    new_id := today_prefix || lpad((last_seq_val + 1)::text, 3, '0');
    RETURN new_id;
END;
$$;

-- 2) pn_insert_laporan (with rate-limit, validation, nullable wa_number)
CREATE OR REPLACE FUNCTION preskal_new.pn_insert_laporan(
    p_wa_number text DEFAULT NULL,
    p_contact_info text DEFAULT '',
    p_sender_name text DEFAULT '',
    p_kategori text DEFAULT 'Error',
    p_uraian text DEFAULT '',
    p_media_url text DEFAULT '',
    p_client_ip text DEFAULT NULL
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_laporan_id text;
    v_rate_subject text;
    v_blocked_until timestamptz;
    v_request_count integer;
BEGIN
    -- Validasi kategori (ENUM: Error, Permasalahan, Saran, Lainnya)
    IF p_kategori NOT IN ('Error', 'Permasalahan', 'Saran', 'Lainnya') THEN
        RAISE EXCEPTION 'Kategori tidak valid. Pilih: Error, Permasalahan, Saran, atau Lainnya' USING errcode = 'P0001';
    END IF;
    
    -- Validasi uraian (10-2000 chars)
    IF length(btrim(p_uraian)) < 10 THEN
        RAISE EXCEPTION 'Uraian minimal 10 karakter' USING errcode = 'P0001';
    END IF;
    IF length(btrim(p_uraian)) > 2000 THEN
        RAISE EXCEPTION 'Uraian maksimal 2000 karakter' USING errcode = 'P0001';
    END IF;
    
    -- Rate limit: max 5 laporan per hari per IP/client
    v_rate_subject := 'laporan:' || COALESCE(p_client_ip, 'anon');
    
    SELECT blocked_until, request_count
    INTO v_blocked_until, v_request_count
    FROM preskal_new.rate_limit_state
    WHERE subject = v_rate_subject;
    
    IF v_blocked_until IS NOT NULL AND v_blocked_until > now() THEN
        RAISE EXCEPTION 'Rate limit: terlalu banyak laporan hari ini. Coba lagi besok.' USING errcode = 'P0001';
    END IF;
    
    -- Count today's reports
    IF COALESCE(v_request_count, 0) >= 5 THEN
        -- Block until tomorrow
        INSERT INTO preskal_new.rate_limit_state (subject, window_started_at, request_count, blocked_until, updated_at)
        VALUES (v_rate_subject, now()::date, 5, (now()::date + interval '1 day'), now())
        ON CONFLICT (subject) DO UPDATE
        SET blocked_until = (now()::date + interval '1 day'), updated_at = now();
        
        RAISE EXCEPTION 'Rate limit: maksimal 5 laporan per hari' USING errcode = 'P0001';
    END IF;
    
    -- Generate laporan_id
    v_laporan_id := preskal_new.pn_next_laporan_id();
    
    -- Insert laporan
    INSERT INTO preskal_new.laporan_kendala (
        laporan_id, wa_number, contact_info, sender_name, kategori, uraian, media_url
    ) VALUES (
        v_laporan_id, p_wa_number, COALESCE(p_contact_info, ''), 
        COALESCE(p_sender_name, ''), p_kategori, btrim(p_uraian), COALESCE(p_media_url, '')
    );
    
    -- Update rate limit counter
    INSERT INTO preskal_new.rate_limit_state (subject, window_started_at, request_count, updated_at)
    VALUES (v_rate_subject, now()::date, 1, now())
    ON CONFLICT (subject) DO UPDATE
    SET request_count = preskal_new.rate_limit_state.request_count + 1, updated_at = now();
    
    RETURN jsonb_build_object(
        'laporan_id', v_laporan_id,
        'status', 'pending',
        'created_at', now()
    );
END;
$$;

-- 3) pn_list_laporan_admin (requires admin session)
CREATE OR REPLACE FUNCTION preskal_new.pn_list_laporan_admin(
    p_admin_session_token text,
    p_status text DEFAULT NULL
)
RETURNS TABLE(
    id uuid, laporan_id text, wa_number text, contact_info text, sender_name text,
    kategori text, uraian text, media_url text, status text, admin_notes text,
    created_at timestamptz, updated_at timestamptz, resolved_at timestamptz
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
    SELECT l.id, l.laporan_id, l.wa_number, l.contact_info, l.sender_name,
           l.kategori, l.uraian, l.media_url, l.status, l.admin_notes,
           l.created_at, l.updated_at, l.resolved_at
    FROM preskal_new.laporan_kendala l
    WHERE p_status IS NULL OR l.status = p_status
    ORDER BY l.created_at DESC;
END;
$$;

-- 4) pn_get_laporan_summary (admin summary stats)
CREATE OR REPLACE FUNCTION preskal_new.pn_get_laporan_summary(
    p_admin_session_token text,
    p_days integer DEFAULT 7
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_admin_username text;
    v_result jsonb;
BEGIN
    v_admin_username := preskal_new.pn_require_admin_session(p_admin_session_token);
    
    SELECT jsonb_build_object(
        'total', COUNT(*),
        'pending', COUNT(*) FILTER (WHERE status = 'pending'),
        'in_progress', COUNT(*) FILTER (WHERE status = 'in_progress'),
        'resolved', COUNT(*) FILTER (WHERE status = 'resolved'),
        'closed', COUNT(*) FILTER (WHERE status = 'closed'),
        'kategori', (
            SELECT jsonb_agg(jsonb_build_object('kategori', k, 'count', c))
            FROM (
                SELECT kategori AS k, COUNT(*) AS c
                FROM preskal_new.laporan_kendala
                WHERE created_at >= now() - (p_days || ' days')::interval
                GROUP BY kategori
                ORDER BY c DESC
            ) sub
        )
    ) INTO v_result
    FROM preskal_new.laporan_kendala
    WHERE created_at >= now() - (p_days || ' days')::interval;
    
    RETURN COALESCE(v_result, '{}'::jsonb);
END;
$$;

-- 5) pn_update_laporan_status (sets resolved_at when resolved/closed)
CREATE OR REPLACE FUNCTION preskal_new.pn_update_laporan_status(
    p_admin_session_token text,
    p_laporan_id text,
    p_status text,
    p_admin_notes text DEFAULT ''
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_admin preskal_new.app_users%rowtype;
    v_resolved_at timestamptz;
BEGIN
    SELECT * INTO v_admin
    FROM preskal_new.app_users
    WHERE username = preskal_new.pn_require_admin_session(p_admin_session_token);
    
    -- Set resolved_at when status is resolved or closed
    v_resolved_at := CASE 
        WHEN p_status IN ('resolved', 'closed') THEN now()
        ELSE NULL
    END;
    
    UPDATE preskal_new.laporan_kendala
    SET status = p_status,
        admin_notes = COALESCE(p_admin_notes, admin_notes),
        resolved_at = v_resolved_at,
        updated_at = now()
    WHERE laporan_id = p_laporan_id;
    
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Laporan tidak ditemukan: %', p_laporan_id USING errcode = 'P0001';
    END IF;
    
    RETURN jsonb_build_object(
        'success', true,
        'laporan_id', p_laporan_id,
        'status', p_status,
        'updated_by', v_admin.username
    );
END;
$$;

-- GRANTS
GRANT EXECUTE ON FUNCTION preskal_new.pn_next_laporan_id() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_insert_laporan(text, text, text, text, text, text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_list_laporan_admin(text, text) TO authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_laporan_summary(text, integer) TO authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_update_laporan_status(text, text, text, text) TO authenticated;
