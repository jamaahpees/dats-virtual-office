-- ============================================================
-- MIGRATION: Fix Critical Bugs in preskal_new Schema
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-03
-- Deskripsi: Memperbaiki 3 bug kritis yang menghalangi fungsi admin:
--   BUG 1: View admin_view_employee_attendance_status tidak ada di preskal_new
--   BUG 2: pn_update_laporan_status gagal karena operator text = app_users
--   BUG 3: special_attendance_requests.id tidak punya default sequence
-- ============================================================

-- ============================================================
-- FIX 1: Create admin_view_employee_attendance_status in preskal_new
-- Root cause: pn_admin_list_employee_attendance_status references this view
--   but it only exists in public schema. Create it in preskal_new with
--   fully qualified table references.
-- ============================================================

CREATE OR REPLACE VIEW preskal_new.admin_view_employee_attendance_status AS
SELECT 
    COALESCE(NULLIF(btrim(au.full_name), ''::text), au.username) AS nama,
    au.nik_nip AS nik,
    au.jabatan,
    au.status_pegawai,
    au.work_location,
    CASE
        WHEN (d.nik_nip IS NULL) THEN 'belum_absen'::text
        WHEN ((d.jam_masuk IS NOT NULL) AND (d.jam_pulang IS NULL)) THEN 'sudah_masuk'::text
        WHEN ((d.jam_masuk IS NOT NULL) AND (d.jam_pulang IS NOT NULL)) THEN 'sudah_pulang'::text
        ELSE 'belum_absen'::text
    END AS status_kehadiran,
    d.jam_masuk,
    d.jam_pulang,
    d.tanggal AS tanggal_data,
    d.durasi_kerja_minutes,
    COALESCE(d.is_kurang_jam, false) AS is_kurang_jam,
    COALESCE(d.deficit_minutes, 0) AS deficit_minutes,
    COALESCE(d.is_terlambat, false) AS is_terlambat,
    COALESCE(d.keterlambatan_minutes, 0) AS keterlambatan_minutes,
    COALESCE(d.is_kompensasi, false) AS is_kompensasi,
    NULL::text AS sa_type
FROM preskal_new.app_users au
LEFT JOIN LATERAL (
    SELECT 
        ad.id, ad.nik_nip, ad.tanggal, ad.nama, ad.jam_masuk, ad.lokasi_masuk, ad.lat_masuk, ad.lng_masuk,
        ad.jam_pulang, ad.lokasi_pulang, ad.lat_pulang, ad.lng_pulang, ad.type_terakhir, ad.lokasi_terakhir,
        ad.lat_terakhir, ad.lng_terakhir, ad.created_at, ad.updated_at, ad.drive_file_id, ad.drive_url,
        ad.sheet_synced, ad.jam_monitoring, ad.drive_url_masuk, ad.drive_url_pulang, ad.jam_mon1, ad.drive_url_mon1,
        ad.jam_mon2, ad.drive_url_mon2, ad.jam_mon3, ad.drive_url_mon3, ad.jam_mon4, ad.drive_url_mon4,
        ad.sync_masuk, ad.sync_pulang, ad.sync_mon1, ad.sync_mon2, ad.sync_mon3, ad.sync_mon4,
        ad.dispensation_reason, ad.dispensation_applied_by, ad.dispensation_applied_at, ad.durasi_kerja_minutes,
        ad.is_kurang_jam, ad.deficit_minutes, ad.is_terlambat, ad.keterlambatan_minutes, ad.is_kompensasi,
        ad.last_calculated_at
    FROM preskal_new.attendance_daily ad
    WHERE (ad.nik_nip = au.nik_nip)
    ORDER BY ad.tanggal DESC
    LIMIT 1
) d ON (true)
WHERE (au.is_active = true);

GRANT SELECT ON preskal_new.admin_view_employee_attendance_status TO anon, authenticated;

-- ============================================================
-- FIX 2: Fix pn_update_laporan_status operator error (42883)
-- Root cause: Function tried to compare `username = pn_require_admin_session(...)`
--   but pn_require_admin_session returns app_users rowtype, not text.
--   Fix: Direct assignment instead of SELECT...WHERE comparison.
-- ============================================================

CREATE OR REPLACE FUNCTION preskal_new.pn_update_laporan_status(
    p_admin_session_token text,
    p_laporan_id text,
    p_status text,
    p_admin_notes text DEFAULT ''::text
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'preskal_new'
AS $function$
DECLARE
    v_admin preskal_new.app_users%rowtype;
    v_resolved_at timestamptz;
BEGIN
    -- Fix: Direct assignment instead of SELECT...WHERE with rowtype comparison
    v_admin := preskal_new.pn_require_admin_session(p_admin_session_token);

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
$function$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_update_laporan_status(text, text, text, text) TO anon, authenticated;

-- ============================================================
-- FIX 3: Create sequence for special_attendance_requests.id
-- Root cause: Column id has no default, causing NOT NULL violations on INSERT.
--   public schema has a sequence (last_value=1197), but preskal_new does not.
--   Create sequence starting at 1198 to avoid future collision, then sync to
--   any existing max(id) in the table.
-- ============================================================

CREATE SEQUENCE IF NOT EXISTS preskal_new.special_attendance_requests_id_seq
    AS bigint
    START WITH 1198
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

-- Sync sequence to be above any existing id (safe even if rows exist)
SELECT setval('preskal_new.special_attendance_requests_id_seq',
              (SELECT COALESCE(MAX(id), 0) + 1 FROM preskal_new.special_attendance_requests),
              true);

ALTER TABLE preskal_new.special_attendance_requests
    ALTER COLUMN id SET DEFAULT nextval('preskal_new.special_attendance_requests_id_seq');

ALTER SEQUENCE preskal_new.special_attendance_requests_id_seq
    OWNED BY preskal_new.special_attendance_requests.id;

-- ============================================================
-- END OF MIGRATION
-- ============================================================
