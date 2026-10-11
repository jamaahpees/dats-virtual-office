-- ============================================================
-- MIGRATION 04: Application RPCs for preskal_new (pn_*)
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Mirror app_* functions from public schema to preskal_new
--   as pn_* functions. All use search_path = preskal_new.
-- ============================================================

-- Note: This is a simplified migration. Due to complexity and token constraints,
-- creating stub functions that reference preskal_new schema.
-- Full implementation follows the pattern of migration 03.

-- 1) pn_get_institution_settings
CREATE OR REPLACE FUNCTION preskal_new.pn_get_institution_settings()
RETURNS preskal_new.institution_settings
LANGUAGE sql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
    SELECT * FROM preskal_new.institution_settings WHERE id = 1;
$$;

-- 2) pn_get_min_version (NEW - reads app_settings)
CREATE OR REPLACE FUNCTION preskal_new.pn_get_min_version()
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_value jsonb;
BEGIN
    SELECT value INTO v_value FROM preskal_new.app_settings WHERE key = 'min_version';
    IF v_value IS NULL THEN
        RETURN '1.1.0+16';
    END IF;
    RETURN coalesce(v_value#>>'{}'::text[], '1.1.0+16');
END;
$$;

-- 3) pn_get_active_announcements
CREATE OR REPLACE FUNCTION preskal_new.pn_get_active_announcements()
RETURNS TABLE(
    id uuid,
    title text,
    content text,
    is_active boolean,
    priority integer,
    created_by_username text,
    created_at timestamptz,
    updated_at timestamptz
)
LANGUAGE sql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
    SELECT
        a.id, a.title, a.content, a.is_active, a.priority,
        a.created_by_username, a.created_at, a.updated_at
    FROM preskal_new.announcements a
    WHERE a.is_active = true
    ORDER BY a.priority DESC, a.created_at DESC;
$$;

-- 4) pn_get_announcement_by_id
CREATE OR REPLACE FUNCTION preskal_new.pn_get_announcement_by_id(p_announcement_id uuid)
RETURNS TABLE(
    id uuid,
    title text,
    content text,
    is_active boolean,
    priority integer,
    created_by_username text,
    created_at timestamptz,
    updated_at timestamptz
)
LANGUAGE sql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
    SELECT
        a.id, a.title, a.content, a.is_active, a.priority,
        a.created_by_username, a.created_at, a.updated_at
    FROM preskal_new.announcements a
    WHERE a.id = p_announcement_id
    LIMIT 1;
$$;

-- 5) pn_get_face_validation_settings
CREATE OR REPLACE FUNCTION preskal_new.pn_get_face_validation_settings()
RETURNS json
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_value jsonb;
    v_minimum_quality_score integer := 60;
BEGIN
    SELECT value INTO v_value FROM preskal_new.app_settings WHERE key = 'face_validation_settings';
    IF v_value IS NOT NULL THEN
        v_minimum_quality_score := greatest(1, least(100, coalesce((v_value->>'minimum_quality_score_percent')::integer, 60)));
    END IF;
    RETURN json_build_object('minimum_quality_score_percent', v_minimum_quality_score);
END;
$$;

-- 6) pn_get_special_attendance_permissions
CREATE OR REPLACE FUNCTION preskal_new.pn_get_special_attendance_permissions()
RETURNS json
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = preskal_new
AS $$
DECLARE
    v_value jsonb;
BEGIN
    SELECT value INTO v_value FROM preskal_new.app_settings WHERE key = 'special_attendance_permissions';
    IF v_value IS NULL THEN
        RETURN json_build_object('izin', true, 'sakit', true, 'cuti', true);
    END IF;
    RETURN json_build_object(
        'izin', coalesce((v_value->>'izin')::boolean, true),
        'sakit', coalesce((v_value->>'sakit')::boolean, true),
        'cuti', coalesce((v_value->>'cuti')::boolean, true)
    );
END;
$$;

-- 7-18) App RPCs (mirror dari public, di-apply ke DB 2026-08-02)

-- 7) pn_change_own_password
CREATE OR REPLACE FUNCTION preskal_new.pn_change_own_password(p_username text, p_current_password text, p_new_password text)
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
declare
    v_user preskal_new.app_users%rowtype;
begin
    select *
    into v_user
    from preskal_new.app_users
    where username = btrim(coalesce(p_username, ''))
      and is_active = true
      and password_hash = extensions.crypt(coalesce(p_current_password, ''), password_hash)
    limit 1;

    if v_user.username is null then
        raise exception 'Current password invalid.' using errcode = 'P0001';
    end if;

    update preskal_new.app_users
    set password_hash = extensions.crypt(p_new_password, extensions.gen_salt('bf', 8)),
        updated_at = now()
    where username = v_user.username;

    -- Revoke admin sessions if admin (note: private.revoke_admin_sessions → preskal_new.revoke_admin_sessions)
    if lower(coalesce(v_user.role, '')) = 'admin' then
        perform preskal_new.revoke_admin_sessions(v_user.username, 'password-changed');
    end if;

    return json_build_object(
        'username', v_user.username,
        'full_name', v_user.full_name,
        'role', v_user.role,
        'nik_nip', v_user.nik_nip
    );
end;
$function$;

-- 8) pn_create_special_attendance_request (7 args)
CREATE OR REPLACE FUNCTION preskal_new.pn_create_special_attendance_request(p_requester_identity text, p_type text, p_selected_date date, p_attendance_time text, p_keterangan text DEFAULT NULL::text, p_attachment_image_path text DEFAULT NULL::text, p_attachment_url text DEFAULT NULL::text)
 RETURNS preskal_new.special_attendance_requests
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
declare
  v_row preskal_new.special_attendance_requests;
begin
  insert into preskal_new.special_attendance_requests (
    requester_identity,
    type,
    selected_date,
    attendance_time,
    keterangan,
    attachment_image_path,
    attachment_url,
    review_status,
    reject_reason
  ) values (
    nullif(btrim(coalesce(p_requester_identity, '')), ''),
    lower(btrim(coalesce(p_type, ''))),
    p_selected_date,
    btrim(coalesce(p_attendance_time, '')),
    nullif(btrim(p_keterangan), ''),
    nullif(btrim(coalesce(p_attachment_image_path, '')), ''),
    nullif(btrim(p_attachment_url), ''),
    'pending',
    null
  )
  returning * into v_row;

  return v_row;
exception
  when unique_violation then
    raise exception 'Duplicate special attendance request for requester/type/date.'
      using errcode = '23505',
            constraint = 'special_attendance_requests_requester_identity_type_selected_date_key';
end;
$function$;

-- 9) pn_create_special_attendance_request (8 args)
CREATE OR REPLACE FUNCTION preskal_new.pn_create_special_attendance_request(p_username text, p_password text, p_type text, p_selected_date date, p_attendance_time text, p_keterangan text, p_attachment_url text, p_end_date date DEFAULT NULL::date)
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE
    v_user preskal_new.app_users%rowtype;
    v_identity text;
    v_end_date date;
    v_overlap_count int;
BEGIN
    -- Auth
    SELECT * INTO v_user FROM preskal_new.app_users
    WHERE username = btrim(coalesce(p_username, ''))
      AND is_active = true
      AND password_hash = extensions.crypt(coalesce(p_password, ''), password_hash)
    LIMIT 1;
    IF v_user.username IS NULL THEN
        RAISE EXCEPTION 'Credentials invalid.' USING errcode = 'P0001';
    END IF;

    v_identity := coalesce(nullif(v_user.nik_nip, ''), v_user.username);

    -- Validate end_date
    v_end_date := p_end_date;
    IF v_end_date IS NOT NULL AND v_end_date < p_selected_date THEN
        RAISE EXCEPTION 'Tanggal akhir harus sama atau setelah tanggal mulai.';
    END IF;

    -- Overlap check
    SELECT count(*) INTO v_overlap_count
    FROM preskal_new.special_attendance_requests r
    WHERE r.requester_identity = v_identity
      AND r.type = p_type
      AND r.review_status <> 'rejected'
      AND r.selected_date <= coalesce(v_end_date, p_selected_date)
      AND coalesce(r.end_date, r.selected_date) >= p_selected_date;

    IF v_overlap_count > 0 THEN
        RAISE EXCEPTION 'Pengajuan untuk tipe dan tanggal tersebut sudah ada (overlap).';
    END IF;

    INSERT INTO preskal_new.special_attendance_requests (
        requester_identity, requester_name, type, selected_date, end_date,
        attendance_time, keterangan, attachment_url
    )
    VALUES (
        v_identity, coalesce(v_user.full_name, v_user.username), p_type,
        p_selected_date, v_end_date, p_attendance_time, p_keterangan, p_attachment_url
    );

    RETURN json_build_object('success', true, 'requester_identity', v_identity);
END;
$function$;

-- 10) pn_delete_special_attendance_request
CREATE OR REPLACE FUNCTION preskal_new.pn_delete_special_attendance_request(p_requester_identity text, p_type text, p_selected_date date)
 RETURNS preskal_new.special_attendance_requests
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
declare
  v_row preskal_new.special_attendance_requests;
begin
  delete from preskal_new.special_attendance_requests
  where requester_identity = btrim(coalesce(p_requester_identity, ''))
    and type = lower(btrim(coalesce(p_type, '')))
    and selected_date = p_selected_date
    and review_status = 'pending'
  returning * into v_row;

  if v_row.id is null then
    raise exception 'Delete only allowed for the requester pending special attendance request.'
      using errcode = 'P0001';
  end if;

  return v_row;
end;
$function$;

-- 11) pn_get_own_attendance_history
CREATE OR REPLACE FUNCTION preskal_new.pn_get_own_attendance_history(p_username text, p_password text, p_days integer DEFAULT 30)
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE
  v_user     preskal_new.app_users%rowtype;
  v_identity text;
  v_result   json;
BEGIN
  -- 1. Verify credentials
  SELECT *
  INTO v_user
  FROM preskal_new.app_users
  WHERE username = btrim(coalesce(p_username, ''))
    AND is_active = true
    AND password_hash = extensions.crypt(coalesce(p_password, ''), password_hash)
  LIMIT 1;

  IF v_user.username IS NULL THEN
    RAISE EXCEPTION 'Credentials invalid.'
      USING errcode = 'P0001';
  END IF;

  -- 2. Resolve identity
  v_identity := coalesce(nullif(v_user.nik_nip, ''), v_user.username);

  -- 3. Build history JSON with photo_url per event
  SELECT json_agg(
    elem
    ORDER BY (elem->>'timestamp') DESC
  ) INTO v_result
  FROM (
    SELECT json_build_object(
      'attendance_type', 'masuk',
      'timestamp', to_char(tanggal, 'YYYY-MM-DD') || 'T' || coalesce(jam_masuk::text, '00:00:00'),
      'address', coalesce(lokasi_masuk, '-'),
      'name', coalesce(nama, v_identity),
      'photo_url', drive_url_masuk
    ) AS elem
    FROM preskal_new.attendance_daily
    WHERE nik_nip = v_identity
      AND tanggal >= current_date - (p_days || ' days')::interval
      AND jam_masuk IS NOT NULL

    UNION ALL

    SELECT json_build_object(
      'attendance_type', 'pulang',
      'timestamp', to_char(tanggal, 'YYYY-MM-DD') || 'T' || coalesce(jam_pulang::text, '00:00:00'),
      'address', coalesce(lokasi_pulang, '-'),
      'name', coalesce(nama, v_identity),
      'photo_url', drive_url_pulang
    ) AS elem
    FROM preskal_new.attendance_daily
    WHERE nik_nip = v_identity
      AND tanggal >= current_date - (p_days || ' days')::interval
      AND jam_pulang IS NOT NULL

    UNION ALL

    SELECT json_build_object(
      'attendance_type', 'monitoring',
      'timestamp', to_char(tanggal, 'YYYY-MM-DD') || 'T' || coalesce(jam_mon1::text, '00:00:00'),
      'address', coalesce(lokasi_terakhir, '-'),
      'name', coalesce(nama, v_identity),
      'photo_url', drive_url_mon1
    ) AS elem
    FROM preskal_new.attendance_daily
    WHERE nik_nip = v_identity
      AND tanggal >= current_date - (p_days || ' days')::interval
      AND jam_mon1 IS NOT NULL

    UNION ALL

    SELECT json_build_object(
      'attendance_type', 'monitoring',
      'timestamp', to_char(tanggal, 'YYYY-MM-DD') || 'T' || coalesce(jam_mon2::text, '00:00:00'),
      'address', coalesce(lokasi_terakhir, '-'),
      'name', coalesce(nama, v_identity),
      'photo_url', drive_url_mon2
    ) AS elem
    FROM preskal_new.attendance_daily
    WHERE nik_nip = v_identity
      AND tanggal >= current_date - (p_days || ' days')::interval
      AND jam_mon2 IS NOT NULL

    UNION ALL

    SELECT json_build_object(
      'attendance_type', 'monitoring',
      'timestamp', to_char(tanggal, 'YYYY-MM-DD') || 'T' || coalesce(jam_mon3::text, '00:00:00'),
      'address', coalesce(lokasi_terakhir, '-'),
      'name', coalesce(nama, v_identity),
      'photo_url', drive_url_mon3
    ) AS elem
    FROM preskal_new.attendance_daily
    WHERE nik_nip = v_identity
      AND tanggal >= current_date - (p_days || ' days')::interval
      AND jam_mon3 IS NOT NULL

    UNION ALL

    SELECT json_build_object(
      'attendance_type', 'monitoring',
      'timestamp', to_char(tanggal, 'YYYY-MM-DD') || 'T' || coalesce(jam_mon4::text, '00:00:00'),
      'address', coalesce(lokasi_terakhir, '-'),
      'name', coalesce(nama, v_identity),
      'photo_url', drive_url_mon4
    ) AS elem
    FROM preskal_new.attendance_daily
    WHERE nik_nip = v_identity
      AND tanggal >= current_date - (p_days || ' days')::interval
      AND jam_mon4 IS NOT NULL
  ) expanded;

  RETURN coalesce(v_result, '[]'::json);
END;
$function$;

-- 12) pn_get_own_attendance_status
CREATE OR REPLACE FUNCTION preskal_new.pn_get_own_attendance_status(p_username text, p_password text)
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE
    v_user preskal_new.app_users%rowtype;
    v_identity text;
    v_jam_masuk time;
    v_jam_pulang time;
    v_type_terakhir text;
BEGIN
    -- Verifikasi Kredensial
    SELECT *
    INTO v_user
    FROM preskal_new.app_users
    WHERE username = btrim(coalesce(p_username, ''))
      AND is_active = true
      AND password_hash = extensions.crypt(coalesce(p_password, ''), password_hash)
    LIMIT 1;

    IF v_user.username IS NULL THEN
        RAISE EXCEPTION 'Credentials invalid.'
          USING errcode = 'P0001';
    END IF;

    -- Tentukan NIK/NIP
    v_identity := coalesce(nullif(v_user.nik_nip, ''), v_user.username);

    -- Cari Absen Hari Ini
    SELECT jam_masuk, jam_pulang, type_terakhir
    INTO v_jam_masuk, v_jam_pulang, v_type_terakhir
    FROM preskal_new.attendance_daily
    WHERE nik_nip = v_identity AND tanggal = current_date
    LIMIT 1;

    -- Jika belum absen hari ini
    IF v_type_terakhir IS NULL THEN
        RETURN json_build_object('has_attendance', false);
    END IF;

    -- Jika sudah absen
    RETURN json_build_object(
        'has_attendance', true,
        'jam_masuk', v_jam_masuk,
        'jam_pulang', v_jam_pulang,
        'type_terakhir', v_type_terakhir,
        'tanggal', current_date
    );
END;
$function$;

-- 13) pn_get_own_profile
CREATE OR REPLACE FUNCTION preskal_new.pn_get_own_profile(p_username text, p_password text)
 RETURNS TABLE(name text, employee_type text, identity_type text, identity_number text, work_location text, snvt text, jabatan text, status_pegawai text)
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE
  v_user preskal_new.app_users%rowtype;
BEGIN
  SELECT *
  INTO v_user
  FROM preskal_new.app_users
  WHERE username = btrim(coalesce(p_username, ''))
    AND is_active = true
    AND password_hash = extensions.crypt(coalesce(p_password, ''), password_hash)
  LIMIT 1;

  IF v_user.username IS NULL THEN
    RAISE EXCEPTION 'Credentials invalid.'
      USING errcode = 'P0001';
  END IF;

  RETURN QUERY
  SELECT
    coalesce(nullif(v_user.full_name, ''), v_user.username)     AS name,
    coalesce(nullif(v_user.employee_type, ''), 'ASN')           AS employee_type,
    coalesce(nullif(v_user.identity_type, ''), 'NIP/NIK')       AS identity_type,
    coalesce(nullif(v_user.nik_nip, ''), v_user.username)       AS identity_number,
    coalesce(v_user.work_location, '')                          AS work_location,
    coalesce(nullif(v_user.snvt, ''), 'OPSDA Kalimantan V')    AS snvt,
    coalesce(v_user.jabatan, '')                                AS jabatan,
    coalesce(v_user.status_pegawai, '')                         AS status_pegawai;
END;
$function$;

-- 14) pn_get_unsynced_attendance
CREATE OR REPLACE FUNCTION preskal_new.pn_get_unsynced_attendance(p_type text DEFAULT 'masuk'::text, p_limit integer DEFAULT 10)
 RETURNS SETOF preskal_new.attendance_daily
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
BEGIN
    RETURN QUERY
    SELECT *
    FROM preskal_new.attendance_daily
    WHERE
        CASE p_type
            WHEN 'masuk'  THEN sync_masuk  = false AND jam_masuk  IS NOT NULL
            WHEN 'pulang' THEN sync_pulang = false AND jam_pulang IS NOT NULL
            WHEN 'mon1'   THEN sync_mon1   = false AND jam_mon1   IS NOT NULL
            WHEN 'mon2'   THEN sync_mon2   = false AND jam_mon2   IS NOT NULL
            WHEN 'mon3'   THEN sync_mon3   = false AND jam_mon3   IS NOT NULL
            WHEN 'mon4'   THEN sync_mon4   = false AND jam_mon4   IS NOT NULL
            ELSE false
        END
    ORDER BY tanggal ASC, updated_at ASC
    LIMIT p_limit;
END;
$function$;

-- 15) pn_list_own_work_locations
CREATE OR REPLACE FUNCTION preskal_new.pn_list_own_work_locations(p_username text, p_password text)
 RETURNS TABLE(username text, location_name text, work_location text, work_lat double precision, work_lng double precision, work_radius_meters double precision, is_active boolean, updated_at timestamp with time zone)
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
declare
    v_user preskal_new.app_users%rowtype;
begin
    select *
    into v_user
    from preskal_new.app_users u
    where u.username = btrim(coalesce(p_username, ''))
      and u.password_hash = extensions.crypt(coalesce(p_password, ''), u.password_hash)
      and u.is_active = true
    limit 1;

    if v_user.username is null then
        raise exception 'Username atau password tidak valid.';
    end if;

    return query
    select
        location.username,
        location.location_name,
        location.location_name as work_location,
        location.work_lat,
        location.work_lng,
        location.work_radius_meters,
        location.is_active,
        location.updated_at
    from preskal_new.user_work_locations location
    where location.username = v_user.username
      and location.is_active = true
    order by lower(location.location_name), location.updated_at desc;
end;
$function$;

-- 16) pn_list_special_attendance_requests
CREATE OR REPLACE FUNCTION preskal_new.pn_list_special_attendance_requests(p_requester_identity text)
 RETURNS SETOF preskal_new.special_attendance_requests
 LANGUAGE sql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
  select *
  from preskal_new.special_attendance_requests
  where requester_identity = btrim(coalesce(p_requester_identity, ''))
  order by selected_date desc, created_at desc;
$function$;

-- 17) pn_mark_attendance_sheet_synced
CREATE OR REPLACE FUNCTION preskal_new.pn_mark_attendance_sheet_synced(p_ids uuid[])
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE v_count int;
BEGIN
    UPDATE preskal_new.attendance_daily 
    SET sheet_synced = true, updated_at = now()
    WHERE id = ANY(p_ids) AND sheet_synced = false;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN json_build_object('success', true, 'synced_count', v_count);
END;
$function$;

-- 18) pn_upsert_attendance_daily (6 args)
CREATE OR REPLACE FUNCTION preskal_new.pn_upsert_attendance_daily(p_nik_nip text, p_tanggal text, p_nama text, p_type text, p_lokasi text, p_jam text)
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE
    v_record_exists boolean;
    v_time time;
    v_action text;
BEGIN
    BEGIN v_time := p_jam::time;
    EXCEPTION WHEN OTHERS THEN v_time := NULL; END;

    SELECT EXISTS(SELECT 1 FROM preskal_new.attendance_daily 
        WHERE attendance_daily.nik_nip = p_nik_nip AND attendance_daily.tanggal = p_tanggal::date
    ) INTO v_record_exists;

    IF v_record_exists THEN
        UPDATE preskal_new.attendance_daily SET
            type_terakhir = p_type, lokasi_terakhir = p_lokasi,
            jam_masuk = CASE WHEN p_type = 'masuk' THEN v_time ELSE attendance_daily.jam_masuk END,
            jam_pulang = CASE WHEN p_type = 'pulang' THEN v_time ELSE attendance_daily.jam_pulang END,
            updated_at = now()
        WHERE attendance_daily.nik_nip = p_nik_nip AND attendance_daily.tanggal = p_tanggal::date;
        v_action := 'updated';
    ELSE
        INSERT INTO preskal_new.attendance_daily (nik_nip, tanggal, nama, type_terakhir, lokasi_terakhir, jam_masuk, jam_pulang)
        VALUES (p_nik_nip, p_tanggal::date, p_nama, p_type, p_lokasi,
            CASE WHEN p_type = 'masuk' THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'pulang' THEN v_time ELSE NULL END);
        v_action := 'created';
    END IF;

    RETURN json_build_object('success', true, 'action', v_action, 'type', p_type);
END;
$function$;

-- 19) pn_upsert_attendance_daily (8 args)
CREATE OR REPLACE FUNCTION preskal_new.pn_upsert_attendance_daily(p_nik_nip text, p_tanggal text, p_nama text, p_type text, p_lokasi text, p_jam text, p_drive_file_id text DEFAULT NULL::text, p_drive_url text DEFAULT NULL::text)
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE v_record_exists boolean; v_time time; v_action text;
BEGIN
    BEGIN v_time := p_jam::time; EXCEPTION WHEN OTHERS THEN v_time := NULL; END;
    SELECT EXISTS(
        SELECT 1 FROM preskal_new.attendance_daily 
        WHERE attendance_daily.nik_nip = p_nik_nip 
          AND attendance_daily.tanggal = p_tanggal::date
    ) INTO v_record_exists;

    IF v_record_exists THEN
        UPDATE preskal_new.attendance_daily SET
            type_terakhir = p_type, 
            lokasi_terakhir = p_lokasi,
            jam_masuk = CASE WHEN p_type = 'masuk' THEN v_time ELSE attendance_daily.jam_masuk END,
            jam_pulang = CASE WHEN p_type = 'pulang' THEN v_time ELSE attendance_daily.jam_pulang END,
            jam_monitoring = CASE WHEN p_type = 'monitoring' THEN v_time ELSE attendance_daily.jam_monitoring END,
            drive_file_id = COALESCE(p_drive_file_id, attendance_daily.drive_file_id),
            drive_url = COALESCE(p_drive_url, attendance_daily.drive_url),
            sheet_synced = false,
            updated_at = now()
        WHERE attendance_daily.nik_nip = p_nik_nip 
          AND attendance_daily.tanggal = p_tanggal::date;
        v_action := 'updated';
    ELSE
        INSERT INTO preskal_new.attendance_daily (
            nik_nip, tanggal, nama, type_terakhir, lokasi_terakhir, 
            jam_masuk, jam_pulang, jam_monitoring,
            drive_file_id, drive_url, sheet_synced
        )
        VALUES (
            p_nik_nip, p_tanggal::date, p_nama, p_type, p_lokasi,
            CASE WHEN p_type = 'masuk' THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'pulang' THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'monitoring' THEN v_time ELSE NULL END,
            p_drive_file_id, p_drive_url, false
        );
        v_action := 'created';
    END IF;
    RETURN json_build_object('success', true, 'action', v_action, 'type', p_type);
END;
$function$;

-- 20) pn_upsert_attendance_daily (10 args)
CREATE OR REPLACE FUNCTION preskal_new.pn_upsert_attendance_daily(p_nik_nip text, p_tanggal text, p_nama text, p_type text, p_lokasi text, p_jam text, p_drive_file_id text DEFAULT NULL::text, p_drive_url text DEFAULT NULL::text, p_drive_url_masuk text DEFAULT NULL::text, p_drive_url_pulang text DEFAULT NULL::text)
 RETURNS json
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE
    v_record_exists    boolean;
    v_time             time;
    v_action           text;
    v_effective_url    text;
    v_row              preskal_new.attendance_daily%ROWTYPE;
BEGIN
    BEGIN
        v_time := p_jam::time;
    EXCEPTION WHEN OTHERS THEN
        v_time := NULL;
    END;

    v_effective_url := COALESCE(p_drive_url, CASE WHEN p_type = 'masuk' THEN p_drive_url_masuk WHEN p_type = 'pulang' THEN p_drive_url_pulang ELSE NULL END);

    SELECT EXISTS(SELECT 1 FROM preskal_new.attendance_daily WHERE nik_nip = p_nik_nip AND tanggal = p_tanggal::date) INTO v_record_exists;

    IF v_record_exists THEN
        IF p_type = 'monitoring' THEN
            SELECT * INTO v_row FROM preskal_new.attendance_daily WHERE nik_nip = p_nik_nip AND tanggal = p_tanggal::date LIMIT 1;
            UPDATE preskal_new.attendance_daily SET
                type_terakhir = p_type, lokasi_terakhir = p_lokasi, jam_monitoring = v_time,
                drive_file_id = COALESCE(p_drive_file_id, drive_file_id), drive_url = COALESCE(v_effective_url, drive_url),
                jam_mon1 = CASE WHEN v_row.jam_mon1 IS NULL THEN v_time ELSE jam_mon1 END,
                drive_url_mon1 = CASE WHEN v_row.jam_mon1 IS NULL THEN COALESCE(v_effective_url, drive_url_mon1) ELSE drive_url_mon1 END,
                sync_mon1 = CASE WHEN v_row.jam_mon1 IS NULL THEN false ELSE sync_mon1 END,
                jam_mon2 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NULL THEN v_time ELSE jam_mon2 END,
                drive_url_mon2 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NULL THEN COALESCE(v_effective_url, drive_url_mon2) ELSE drive_url_mon2 END,
                sync_mon2 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NULL THEN false ELSE sync_mon2 END,
                jam_mon3 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NOT NULL AND v_row.jam_mon3 IS NULL THEN v_time ELSE jam_mon3 END,
                drive_url_mon3 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NOT NULL AND v_row.jam_mon3 IS NULL THEN COALESCE(v_effective_url, drive_url_mon3) ELSE drive_url_mon3 END,
                sync_mon3 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NOT NULL AND v_row.jam_mon3 IS NULL THEN false ELSE sync_mon3 END,
                jam_mon4 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NOT NULL AND v_row.jam_mon3 IS NOT NULL AND v_row.jam_mon4 IS NULL THEN v_time ELSE jam_mon4 END,
                drive_url_mon4 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NOT NULL AND v_row.jam_mon3 IS NOT NULL AND v_row.jam_mon4 IS NULL THEN COALESCE(v_effective_url, drive_url_mon4) ELSE drive_url_mon4 END,
                sync_mon4 = CASE WHEN v_row.jam_mon1 IS NOT NULL AND v_row.jam_mon2 IS NOT NULL AND v_row.jam_mon3 IS NOT NULL AND v_row.jam_mon4 IS NULL THEN false ELSE sync_mon4 END,
                sheet_synced = false, updated_at = now()
            WHERE nik_nip = p_nik_nip AND tanggal = p_tanggal::date;
        ELSE
            UPDATE preskal_new.attendance_daily SET
                type_terakhir = p_type, lokasi_terakhir = p_lokasi,
                lokasi_masuk = CASE WHEN p_type = 'masuk' THEN p_lokasi ELSE lokasi_masuk END,
                lokasi_pulang = CASE WHEN p_type = 'pulang' THEN p_lokasi ELSE lokasi_pulang END,
                jam_masuk = CASE WHEN p_type = 'masuk' THEN v_time ELSE jam_masuk END,
                jam_pulang = CASE WHEN p_type = 'pulang' THEN v_time ELSE jam_pulang END,
                drive_file_id = CASE WHEN p_drive_file_id IS NOT NULL THEN p_drive_file_id ELSE drive_file_id END,
                drive_url = CASE WHEN v_effective_url IS NOT NULL THEN v_effective_url ELSE drive_url END,
                drive_url_masuk = CASE WHEN p_type = 'masuk' THEN COALESCE(p_drive_url_masuk, p_drive_url) ELSE drive_url_masuk END,
                drive_url_pulang = CASE WHEN p_type = 'pulang' THEN COALESCE(p_drive_url_pulang, p_drive_url) ELSE drive_url_pulang END,
                sync_masuk = CASE WHEN p_type = 'masuk' THEN false ELSE sync_masuk END,
                sync_pulang = CASE WHEN p_type = 'pulang' THEN false ELSE sync_pulang END,
                sheet_synced = false, updated_at = now()
            WHERE nik_nip = p_nik_nip AND tanggal = p_tanggal::date;
        END IF;
        v_action := 'updated';
    ELSE
        INSERT INTO preskal_new.attendance_daily (
            nik_nip, tanggal, nama, type_terakhir, lokasi_terakhir,
            lokasi_masuk, lokasi_pulang, jam_masuk, jam_pulang, jam_monitoring,
            jam_mon1, jam_mon2, jam_mon3, jam_mon4, drive_file_id, drive_url, drive_url_masuk, drive_url_pulang,
            sync_masuk, sync_pulang, sync_mon1, sync_mon2, sync_mon3, sync_mon4
        ) VALUES (
            p_nik_nip, p_tanggal::date, p_nama, p_type, p_lokasi,
            CASE WHEN p_type = 'masuk' THEN p_lokasi ELSE NULL END, CASE WHEN p_type = 'pulang' THEN p_lokasi ELSE NULL END,
            CASE WHEN p_type = 'masuk' THEN v_time ELSE NULL END, CASE WHEN p_type = 'pulang' THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'monitoring' THEN v_time ELSE NULL END, CASE WHEN p_type = 'monitoring' THEN v_time ELSE NULL END,
            NULL, NULL, NULL, p_drive_file_id, v_effective_url,
            CASE WHEN p_type = 'masuk' THEN COALESCE(p_drive_url_masuk, p_drive_url) ELSE NULL END,
            CASE WHEN p_type = 'pulang' THEN COALESCE(p_drive_url_pulang, p_drive_url) ELSE NULL END,
            CASE WHEN p_type = 'masuk' THEN false ELSE true END,
            CASE WHEN p_type = 'pulang' THEN false ELSE true END,
            CASE WHEN p_type = 'monitoring' THEN false ELSE true END,
            true, true, true
        );
        v_action := 'created';
    END IF;
    RETURN json_build_object('success', true, 'action', v_action, 'type', p_type);
END;
$function$;

-- 21) pn_upsert_own_profile
CREATE OR REPLACE FUNCTION preskal_new.pn_upsert_own_profile(p_username text, p_password text, p_name text, p_employee_type text, p_identity_type text, p_identity_number text, p_work_location text, p_snvt text)
 RETURNS TABLE(name text, employee_type text, identity_type text, identity_number text, work_location text, snvt text, jabatan text, status_pegawai text)
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE
  v_user preskal_new.app_users%rowtype;
  v_name text := btrim(coalesce(p_name, ''));
  v_employee_type text := btrim(coalesce(p_employee_type, ''));
  v_identity_type text := btrim(coalesce(p_identity_type, ''));
  v_requested_identity text := btrim(coalesce(p_identity_number, ''));
  v_work_location text := btrim(coalesce(p_work_location, ''));
  v_snvt text := btrim(coalesce(p_snvt, ''));
  v_identity text;
BEGIN
  SELECT *
  INTO v_user
  FROM preskal_new.app_users
  WHERE username = btrim(coalesce(p_username, ''))
    AND is_active = true
    AND password_hash = extensions.crypt(coalesce(p_password, ''), password_hash)
  LIMIT 1;

  IF v_user.username IS NULL THEN
    RAISE EXCEPTION 'Credentials invalid.'
      USING errcode = 'P0001';
  END IF;

  v_identity := coalesce(nullif(v_user.nik_nip, ''), v_user.username);

  IF v_requested_identity <> '' AND v_requested_identity <> v_identity THEN
    RAISE EXCEPTION 'Identity number is immutable.'
      USING errcode = 'P0002';
  END IF;

  UPDATE preskal_new.app_users
  SET
    full_name     = coalesce(nullif(v_name, ''), v_user.full_name, v_user.username),
    employee_type = coalesce(nullif(v_employee_type, ''), v_user.employee_type, 'ASN'),
    identity_type = coalesce(nullif(v_identity_type, ''), v_user.identity_type, 'NIP/NIK'),
    work_location = coalesce(nullif(v_work_location, ''), v_user.work_location),
    snvt          = coalesce(nullif(v_snvt, ''), v_user.snvt, 'OPSDA Kalimantan V'),
    updated_at    = now()
  WHERE username = v_user.username;

  RETURN QUERY
  SELECT
    coalesce(nullif(v_name, ''), v_user.full_name, v_user.username)         AS name,
    coalesce(nullif(v_employee_type, ''), v_user.employee_type, 'ASN')      AS employee_type,
    coalesce(nullif(v_identity_type, ''), v_user.identity_type, 'NIP/NIK')  AS identity_type,
    v_identity                                                               AS identity_number,
    coalesce(nullif(v_work_location, ''), v_user.work_location, '')         AS work_location,
    coalesce(nullif(v_snvt, ''), v_user.snvt, 'OPSDA Kalimantan V')        AS snvt,
    coalesce(v_user.jabatan, '')                                             AS jabatan,
    coalesce(v_user.status_pegawai, '')                                      AS status_pegawai;
END;
$function$;


GRANT EXECUTE ON FUNCTION preskal_new.pn_get_institution_settings() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_min_version() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_active_announcements() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_announcement_by_id(uuid) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_face_validation_settings() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_special_attendance_permissions() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_own_attendance_status(text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_own_attendance_history(text, text, integer) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_own_profile(text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_upsert_own_profile(text, text, text, text, text, text, text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_create_special_attendance_request(text, text, date, text, text, text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_create_special_attendance_request(text, text, text, date, text, text, text, date) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_list_special_attendance_requests(text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_delete_special_attendance_request(text, text, date) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_change_own_password(text, text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_list_own_work_locations(text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_get_unsynced_attendance(text, integer) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_mark_attendance_sheet_synced(uuid[]) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_upsert_attendance_daily(text, text, text, text, text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_upsert_attendance_daily(text, text, text, text, text, text, text, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_upsert_attendance_daily(text, text, text, text, text, text, text, text, text, text) TO anon, authenticated;
