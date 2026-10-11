-- =============================================================================
-- Fix: Monitoring slot-fill bug di RPC pn_upsert_attendance_daily
--
-- Masalah:
--   1. Cabang monitoring pada RPC 10-arg melakukan "sequential-fill": setiap scan
--      monitoring mengisi slot kosong pertama (mon1 -> mon2 -> mon3 -> mon4) dengan
--      timestamp yang SAMA, padahal user cuma scan sekali di window tertentu.
--      Bukti: NIK 6405020404920002 tanggal 2026-09-03 -> scan 09:30:58 (window Mon1)
--      mengisi jam_mon2, jam_mon3, jam_mon4 dengan 09:30:58 yang identik.
--   2. Bug di cabang INSERT: saat row pertama dibuat dengan p_type='monitoring',
--      kolom jam_mon1 diisi duplikat (bukan slot sesuai window), dan sync_mon1=false
--      padahal slot lain true.
--
-- Perbaikan:
--   - Tentukan slot dari waktu absensi (v_time) berdasarkan window yang SAMA dengan
--     klien (monitoring_scheduler.slotForTime):
--         [07:30, 11:00) -> slot 1 (jam_mon1)
--         [11:00, 13:00) -> slot 2 (jam_mon2)
--         [13:00, 15:00) -> slot 3 (jam_mon3)
--         [15:00, next)  -> slot 4 (jam_mon4)
--     Sebelum 07:30 -> tidak ada slot (hanya jam_monitoring dicatat).
--   - Isi HANYA slot yang sesuai window; jangan menyentuh slot lain.
--   - Perbaiki cabang INSERT agar mengisi slot yang benar.
-- =============================================================================

CREATE OR REPLACE FUNCTION preskal_new.pn_upsert_attendance_daily(
    p_nik_nip text,
    p_tanggal text,
    p_nama text,
    p_type text,
    p_lokasi text,
    p_jam text,
    p_drive_file_id text DEFAULT NULL::text,
    p_drive_url text DEFAULT NULL::text,
    p_drive_url_masuk text DEFAULT NULL::text,
    p_drive_url_pulang text DEFAULT NULL::text
)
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
    v_slot             int;  -- 1..4, atau 0 kalau di luar window Mon (sebelum 07:30)
    v_row              preskal_new.attendance_daily%ROWTYPE;
BEGIN
    BEGIN
        v_time := p_jam::time;
    EXCEPTION WHEN OTHERS THEN
        v_time := NULL;
    END;

    -- v_effective_url: prioritas p_drive_url, lalu fallback p_drive_url_masuk/pulang.
    v_effective_url := COALESCE(p_drive_url, CASE WHEN p_type = 'masuk' THEN p_drive_url_masuk WHEN p_type = 'pulang' THEN p_drive_url_pulang ELSE NULL END);

    -- Tentukan slot monitoring dari waktu (samakan dengan monitoring_scheduler.slotForTime).
    --   0 = di luar window (sebelum 07:30) -> jangan isi slot Mon manapun.
    --   1 = Mon1 [07:30, 11:00), 2 = Mon2 [11:00, 13:00),
    --   3 = Mon3 [13:00, 15:00), 4 = Mon4 [15:00, next day 00:00).
    IF p_type = 'monitoring' AND v_time IS NOT NULL THEN
        IF v_time < time '07:30' THEN
            v_slot := 0;
        ELSIF v_time < time '11:00' THEN
            v_slot := 1;
        ELSIF v_time < time '13:00' THEN
            v_slot := 2;
        ELSIF v_time < time '15:00' THEN
            v_slot := 3;
        ELSE
            v_slot := 4;
        END IF;
    ELSE
        v_slot := 0;
    END IF;

    SELECT EXISTS(SELECT 1 FROM preskal_new.attendance_daily WHERE nik_nip = p_nik_nip AND tanggal = p_tanggal::date) INTO v_record_exists;

    IF v_record_exists THEN
        IF p_type = 'monitoring' THEN
            -- Isi HANYA slot yang sesuai window (v_slot). Jangan sequential-fill.
            UPDATE preskal_new.attendance_daily SET
                type_terakhir = p_type, lokasi_terakhir = p_lokasi, jam_monitoring = v_time,
                drive_file_id = COALESCE(p_drive_file_id, drive_file_id),
                drive_url = COALESCE(v_effective_url, drive_url),
                jam_mon1 = CASE WHEN v_slot = 1 THEN v_time ELSE jam_mon1 END,
                drive_url_mon1 = CASE WHEN v_slot = 1 THEN COALESCE(v_effective_url, drive_url_mon1) ELSE drive_url_mon1 END,
                sync_mon1 = CASE WHEN v_slot = 1 THEN false ELSE sync_mon1 END,
                jam_mon2 = CASE WHEN v_slot = 2 THEN v_time ELSE jam_mon2 END,
                drive_url_mon2 = CASE WHEN v_slot = 2 THEN COALESCE(v_effective_url, drive_url_mon2) ELSE drive_url_mon2 END,
                sync_mon2 = CASE WHEN v_slot = 2 THEN false ELSE sync_mon2 END,
                jam_mon3 = CASE WHEN v_slot = 3 THEN v_time ELSE jam_mon3 END,
                drive_url_mon3 = CASE WHEN v_slot = 3 THEN COALESCE(v_effective_url, drive_url_mon3) ELSE drive_url_mon3 END,
                sync_mon3 = CASE WHEN v_slot = 3 THEN false ELSE sync_mon3 END,
                jam_mon4 = CASE WHEN v_slot = 4 THEN v_time ELSE jam_mon4 END,
                drive_url_mon4 = CASE WHEN v_slot = 4 THEN COALESCE(v_effective_url, drive_url_mon4) ELSE drive_url_mon4 END,
                sync_mon4 = CASE WHEN v_slot = 4 THEN false ELSE sync_mon4 END,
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
        -- INSERT row baru. Untuk monitoring, isi jam_monitoring + slot sesuai window saja.
        INSERT INTO preskal_new.attendance_daily (
            nik_nip, tanggal, nama, type_terakhir, lokasi_terakhir,
            lokasi_masuk, lokasi_pulang, jam_masuk, jam_pulang, jam_monitoring,
            jam_mon1, jam_mon2, jam_mon3, jam_mon4, drive_file_id, drive_url, drive_url_masuk, drive_url_pulang,
            sync_masuk, sync_pulang, sync_mon1, sync_mon2, sync_mon3, sync_mon4
        ) VALUES (
            p_nik_nip, p_tanggal::date, p_nama, p_type, p_lokasi,
            CASE WHEN p_type = 'masuk' THEN p_lokasi ELSE NULL END,
            CASE WHEN p_type = 'pulang' THEN p_lokasi ELSE NULL END,
            CASE WHEN p_type = 'masuk' THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'pulang' THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'monitoring' THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 1 THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 2 THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 3 THEN v_time ELSE NULL END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 4 THEN v_time ELSE NULL END,
            p_drive_file_id, v_effective_url,
            CASE WHEN p_type = 'masuk' THEN COALESCE(p_drive_url_masuk, p_drive_url) ELSE NULL END,
            CASE WHEN p_type = 'pulang' THEN COALESCE(p_drive_url_pulang, p_drive_url) ELSE NULL END,
            CASE WHEN p_type = 'masuk' THEN false ELSE true END,
            CASE WHEN p_type = 'pulang' THEN false ELSE true END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 1 THEN false ELSE true END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 2 THEN false ELSE true END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 3 THEN false ELSE true END,
            CASE WHEN p_type = 'monitoring' AND v_slot = 4 THEN false ELSE true END
        );
        v_action := 'created';
    END IF;
    RETURN json_build_object('success', true, 'action', v_action, 'type', p_type);
END;
$function$;
