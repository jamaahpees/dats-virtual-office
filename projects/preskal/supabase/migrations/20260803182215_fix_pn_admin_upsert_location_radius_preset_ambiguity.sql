-- ============================================================
-- MIGRATION: fix_pn_admin_upsert_location_radius_preset_ambiguity
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-03
-- Deskripsi: Fix error 42702 "column preset_name is ambiguous" pada
--   pn_admin_upsert_location_radius_preset. Penyebab: kolom output
--   RETURNS TABLE (preset_name) bentrok dengan kolom target
--   ON CONFLICT (preset_name). Fix: ON CONFLICT ON CONSTRAINT
--   uq_alrp_admin_preset. Ditemukan saat live test PHASE 5.
--   Hanya menyentuh schema preskal_new.
-- ============================================================

CREATE OR REPLACE FUNCTION preskal_new.pn_admin_upsert_location_radius_preset(p_admin_session_token text, p_preset_name text, p_work_location text, p_work_lat double precision, p_work_lng double precision, p_work_radius_meters double precision)
 RETURNS TABLE(preset_name text, work_location text, work_lat double precision, work_lng double precision, work_radius_meters double precision, updated_at timestamp with time zone)
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new'
AS $function$
DECLARE v_admin preskal_new.app_users%rowtype; v_preset_name text := btrim(coalesce(p_preset_name, ''));
BEGIN
    v_admin := preskal_new.pn_require_admin_session(p_admin_session_token);
    IF v_preset_name = '' THEN RAISE EXCEPTION 'Nama preset wajib diisi.'; END IF;
    IF p_work_lat IS NULL OR p_work_lng IS NULL OR p_work_radius_meters IS NULL THEN
        RAISE EXCEPTION 'Latitude, longitude, dan radius preset wajib diisi.';
    END IF;
    IF p_work_radius_meters < 25 OR p_work_radius_meters > 1000 THEN
        RAISE EXCEPTION 'Radius preset harus antara 25 dan 1000 meter.';
    END IF;
    INSERT INTO preskal_new.admin_location_radius_presets
        (admin_username, preset_name, work_location, work_lat, work_lng, work_radius_meters)
    VALUES (v_admin.username, v_preset_name, btrim(coalesce(p_work_location, '')),
            p_work_lat, p_work_lng, p_work_radius_meters)
    ON CONFLICT ON CONSTRAINT uq_alrp_admin_preset
    DO UPDATE SET work_location = EXCLUDED.work_location, work_lat = EXCLUDED.work_lat,
                  work_lng = EXCLUDED.work_lng, work_radius_meters = EXCLUDED.work_radius_meters, updated_at = now();
    RETURN QUERY
    SELECT preset.preset_name, preset.work_location, preset.work_lat, preset.work_lng,
           preset.work_radius_meters, preset.updated_at
    FROM preskal_new.admin_location_radius_presets preset
    WHERE preset.admin_username = v_admin.username
    ORDER BY lower(preset.preset_name), preset.updated_at DESC;
END;
$function$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_upsert_location_radius_preset(text, text, text, double precision, double precision, double precision) TO anon, authenticated;
