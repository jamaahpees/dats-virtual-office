-- ============================================================
-- MIGRATION: Add Multi-Day Support to Identity-Based Special Attendance RPC
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-03
-- Deskripsi: Upgrade pn_create_special_attendance_request (identity-based 7-arg)
--   to support multi-day requests via p_end_date parameter and populate
--   requester_name field. Adds overlap checking with existing requests.
--   Does NOT modify the credential-based 8-arg overload.
-- ============================================================

-- ============================================================
-- DROP OLD 7-ARG IDENTITY-BASED FUNCTION
-- Must drop by exact signature to avoid ambiguity with the
-- credential-based 8-arg overload (different parameter names).
-- ============================================================

DROP FUNCTION IF EXISTS preskal_new.pn_create_special_attendance_request(
    text,  -- p_requester_identity
    text,  -- p_type
    date,  -- p_selected_date
    text,  -- p_attendance_time
    text,  -- p_keterangan
    text,  -- p_attachment_image_path
    text   -- p_attachment_url
);

-- ============================================================
-- CREATE NEW 8-ARG IDENTITY-BASED FUNCTION
-- Adds p_end_date parameter for multi-day support.
-- Resolves requester_name from app_users table.
-- Checks for overlapping requests using daterange operator.
-- ============================================================

CREATE OR REPLACE FUNCTION preskal_new.pn_create_special_attendance_request(
    p_requester_identity text,
    p_type text,
    p_selected_date date,
    p_attendance_time text,
    p_keterangan text DEFAULT NULL::text,
    p_attachment_image_path text DEFAULT NULL::text,
    p_attachment_url text DEFAULT NULL::text,
    p_end_date date DEFAULT NULL::date
)
RETURNS preskal_new.special_attendance_requests
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'preskal_new'
AS $function$
DECLARE
    v_row preskal_new.special_attendance_requests;
    v_user preskal_new.app_users%rowtype;
    v_requester_name text;
    v_effective_end date;
    v_overlap_count int;
    v_clean_identity text;
BEGIN
    -- Clean and validate requester_identity
    v_clean_identity := nullif(btrim(coalesce(p_requester_identity, '')), '');
    IF v_clean_identity IS NULL THEN
        RAISE EXCEPTION 'Requester identity tidak boleh kosong.';
    END IF;

    -- Resolve requester_name from app_users
    -- Match by username or nik_nip (identity can be either)
    SELECT * INTO v_user FROM preskal_new.app_users
    WHERE (username = v_clean_identity OR nik_nip = v_clean_identity)
      AND is_active = true
    LIMIT 1;

    -- Fallback to identity if user not found or name is empty
    v_requester_name := coalesce(
        nullif(btrim(v_user.full_name), ''),
        v_user.username,
        v_clean_identity
    );

    -- Determine effective end date (defaults to selected_date for single-day)
    v_effective_end := coalesce(p_end_date, p_selected_date);

    -- Validate end_date is not before selected_date
    IF v_effective_end < p_selected_date THEN
        RAISE EXCEPTION 'Tanggal akhir harus sama atau setelah tanggal mulai.';
    END IF;

    -- Check for overlapping requests (exclude rejected ones)
    -- Uses inclusive date range [selected_date, end_date]
    SELECT count(*) INTO v_overlap_count
    FROM preskal_new.special_attendance_requests r
    WHERE r.requester_identity = v_clean_identity
      AND r.type = lower(btrim(coalesce(p_type, '')))
      AND r.review_status <> 'rejected'
      AND daterange(r.selected_date, coalesce(r.end_date, r.selected_date), '[]')
          && daterange(p_selected_date, v_effective_end, '[]');

    IF v_overlap_count > 0 THEN
        RAISE EXCEPTION 'Pengajuan untuk tipe dan tanggal tersebut sudah ada (overlap).';
    END IF;

    -- Insert new request with end_date and requester_name
    INSERT INTO preskal_new.special_attendance_requests (
        requester_identity,
        requester_name,
        type,
        selected_date,
        end_date,
        attendance_time,
        keterangan,
        attachment_image_path,
        attachment_url,
        review_status,
        reject_reason
    ) VALUES (
        v_clean_identity,
        v_requester_name,
        lower(btrim(coalesce(p_type, ''))),
        p_selected_date,
        v_effective_end,
        btrim(coalesce(p_attendance_time, '')),
        nullif(btrim(p_keterangan), ''),
        nullif(btrim(coalesce(p_attachment_image_path, '')), ''),
        nullif(btrim(p_attachment_url), ''),
        'pending',
        null
    )
    RETURNING * INTO v_row;

    RETURN v_row;

EXCEPTION
    WHEN unique_violation THEN
        -- This should rarely fire due to overlap check, but kept for safety
        RAISE EXCEPTION 'Duplicate special attendance request for requester/type/date.'
            USING errcode = '23505',
                  constraint = 'special_attendance_requests_requester_identity_type_selected_date_key';
END;
$function$;

-- ============================================================
-- GRANT EXECUTE PERMISSIONS
-- Must use full signature to grant on the new 8-arg version.
-- The credential-based 8-arg overload keeps its existing grants.
-- ============================================================

GRANT EXECUTE ON FUNCTION preskal_new.pn_create_special_attendance_request(
    text,  -- p_requester_identity
    text,  -- p_type
    date,  -- p_selected_date
    text,  -- p_attendance_time
    text,  -- p_keterangan
    text,  -- p_attachment_image_path
    text,  -- p_attachment_url
    date   -- p_end_date
) TO anon, authenticated, service_role;

-- ============================================================
-- RELOAD SCHEMA
-- Notify PostgREST to reload schema cache so new function
-- signature is immediately available to clients.
-- ============================================================

NOTIFY pgrst, 'reload schema';
