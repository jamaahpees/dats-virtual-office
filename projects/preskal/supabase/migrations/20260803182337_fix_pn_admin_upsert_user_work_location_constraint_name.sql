-- ============================================================
-- MIGRATION: fix_pn_admin_upsert_user_work_location_constraint_name
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-03
-- Deskripsi: Fix error referensi constraint pada
--   pn_admin_upsert_user_work_location. Kode lama memakai
--   user_work_locations_username_name_unique (tidak ada), nama
--   asli di DB adalah uq_user_work_locations_username_name.
--   Ditemukan saat live test PHASE 5. Hanya menyentuh schema preskal_new.
-- ============================================================

CREATE OR REPLACE FUNCTION preskal_new.pn_admin_upsert_user_work_location(p_admin_session_token text, p_target_username text, p_location_name text, p_work_lat double precision, p_work_lng double precision, p_work_radius_meters double precision, p_is_active boolean DEFAULT true, p_set_as_primary boolean DEFAULT false)
 RETURNS TABLE(username text, location_name text, work_location text, work_lat double precision, work_lng double precision, work_radius_meters double precision, is_active boolean, updated_at timestamp with time zone)
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE v_admin preskal_new.app_users%rowtype; v_target_username text := btrim(coalesce(p_target_username, ''));
        v_location_name text := btrim(coalesce(p_location_name, '')); v_existing_multi_count integer := 0;
BEGIN
    v_admin := preskal_new.pn_require_admin_session(p_admin_session_token);
    IF v_target_username = '' THEN RAISE EXCEPTION 'Target username wajib diisi.'; END IF;
    IF v_location_name = '' THEN RAISE EXCEPTION 'Nama lokasi wajib diisi.'; END IF;
    IF p_work_lat IS NULL OR p_work_lng IS NULL OR p_work_radius_meters IS NULL THEN
        RAISE EXCEPTION 'Latitude, longitude, dan radius wajib diisi.';
    END IF;
    IF p_work_radius_meters < 50 OR p_work_radius_meters > 50000 THEN
        RAISE EXCEPTION 'Radius harus antara 50 dan 50000 meter.';
    END IF;
    SELECT count(*) INTO v_existing_multi_count FROM preskal_new.user_work_locations AS existing_location
    WHERE existing_location.username = v_target_username;
    IF v_existing_multi_count = 0 THEN
        INSERT INTO preskal_new.user_work_locations (username, location_name, work_lat, work_lng, work_radius_meters, is_active)
        SELECT app_user.username, coalesce(nullif(btrim(app_user.work_location), ''), 'Lokasi Awal'),
               app_user.work_lat, app_user.work_lng, app_user.work_radius_meters, true
        FROM preskal_new.app_users AS app_user
        WHERE app_user.username = v_target_username AND app_user.work_lat IS NOT NULL
          AND app_user.work_lng IS NOT NULL AND app_user.work_radius_meters IS NOT NULL
          AND app_user.work_radius_meters BETWEEN 50 AND 50000
        ON CONFLICT ON CONSTRAINT uq_user_work_locations_username_name
        DO UPDATE SET work_lat = EXCLUDED.work_lat, work_lng = EXCLUDED.work_lng,
                      work_radius_meters = EXCLUDED.work_radius_meters, is_active = true, updated_at = now();
    END IF;
    INSERT INTO preskal_new.user_work_locations (username, location_name, work_lat, work_lng, work_radius_meters, is_active)
    VALUES (v_target_username, v_location_name, p_work_lat, p_work_lng, p_work_radius_meters, coalesce(p_is_active, true))
    ON CONFLICT ON CONSTRAINT uq_user_work_locations_username_name
    DO UPDATE SET work_lat = EXCLUDED.work_lat, work_lng = EXCLUDED.work_lng,
                  work_radius_meters = EXCLUDED.work_radius_meters, is_active = EXCLUDED.is_active, updated_at = now();
    IF coalesce(p_set_as_primary, false) THEN
        UPDATE preskal_new.app_users AS app_user
        SET work_lat = p_work_lat, work_lng = p_work_lng, work_radius_meters = p_work_radius_meters,
            work_location = v_location_name, updated_at = now()
        WHERE app_user.username = v_target_username;
    END IF;
    RETURN QUERY
    SELECT location.username, location.location_name, location.location_name AS work_location,
           location.work_lat, location.work_lng, location.work_radius_meters,
           location.is_active, location.updated_at
    FROM preskal_new.user_work_locations location
    WHERE location.username = v_target_username
    ORDER BY location.is_active DESC, lower(location.location_name), location.updated_at DESC;
END;
$function$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_upsert_user_work_location(text, text, text, double precision, double precision, double precision, boolean, boolean) TO anon, authenticated;
