-- ============================================================
-- MIGRATION: pn_admin_apply_dispensasi_v5 (partial jam support)
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-04
-- Deskripsi: v5 admin dispensasi dengan jam choosable (nullable params).
--   User bisa pilih field jam mana yang diterapkan — hanya pulang,
--   hanya monitoring, hanya masuk, atau kombinasi. Tidak wajib semua 6 field.
--   NULL param = jangan sentuh kolom tersebut (UPDATE) / biarkan NULL (INSERT).
--   Minimal 1 jam param wajib non-NULL.
-- ============================================================

SET search_path TO 'preskal_new';

-- Drop existing v5 if any (safe for new function)
DROP FUNCTION IF EXISTS preskal_new.pn_admin_apply_dispensasi_v5(
    text, date, date, text, 
    time without time zone, time without time zone,
    time without time zone, time without time zone,
    time without time zone, time without time zone,
    text, text
) CASCADE;

-- Create v5 with nullable jam params
CREATE FUNCTION preskal_new.pn_admin_apply_dispensasi_v5(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_target_nik text DEFAULT NULL::text,
    p_jam_masuk time without time zone DEFAULT NULL::time without time zone,
    p_jam_pulang time without time zone DEFAULT NULL::time without time zone,
    p_jam_mon1 time without time zone DEFAULT NULL::time without time zone,
    p_jam_mon2 time without time zone DEFAULT NULL::time without time zone,
    p_jam_mon3 time without time zone DEFAULT NULL::time without time zone,
    p_jam_mon4 time without time zone DEFAULT NULL::time without time zone,
    p_reason text DEFAULT ''::text,
    p_mode text DEFAULT 'skip_existing'::text
)
RETURNS TABLE(
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_applied boolean,
    out_message text
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'preskal_new'
AS $function$
declare
    v_admin preskal_new.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_reason text := btrim(coalesce(p_reason, ''));
    v_mode text := lower(btrim(coalesce(p_mode, 'skip_existing')));
    v_user record;
    v_current_date date;
    v_existing_count int;
    v_has_sa boolean;
    v_upsert_count int;
begin
    -- Verify admin session
    v_admin := preskal_new.pn_require_admin_session(p_admin_session_token);

    -- Validasi tanggal
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    -- Validasi alasan
    if v_reason = '' then
        raise exception 'Alasan dispensasi wajib diisi.' using errcode = 'P0001';
    end if;

    -- Validasi mode
    if v_mode not in ('skip_existing', 'overwrite') then
        raise exception 'Mode harus "skip_existing" atau "overwrite".' using errcode = 'P0001';
    end if;

    -- Validasi minimal 1 jam param non-NULL
    if p_jam_masuk is null and p_jam_pulang is null and
       p_jam_mon1 is null and p_jam_mon2 is null and
       p_jam_mon3 is null and p_jam_mon4 is null then
        raise exception 'Pilih minimal satu jam yang akan diterapkan.' using errcode = 'P0001';
    end if;

    -- Loop rentang tanggal
    for v_current_date in select generate_series(p_start_date, p_end_date, '1 day'::interval)::date
    loop
        -- Jika target NIK spesifik
        if v_target_nik != '' then
            select au.nik_nip, au.full_name into v_user
            from preskal_new.app_users au
            where au.nik_nip = v_target_nik and au.is_active = true and lower(au.role) = 'user';

            if v_user.nik_nip is null then
                raise exception 'User dengan NIK % tidak ditemukan.', v_target_nik using errcode = 'P0001';
            end if;

            -- Skip jika ada SA approved covering tanggal ini
            select exists (
                select 1 from preskal_new.special_attendance_requests sar
                where sar.requester_identity = v_user.nik_nip
                  and sar.review_status = 'approved'
                  and sar.selected_date <= v_current_date
                  and coalesce(sar.end_date, sar.selected_date) >= v_current_date
            ) into v_has_sa;

            if v_has_sa then
                out_nik := v_user.nik_nip;
                out_nama := v_user.full_name;
                out_tanggal := v_current_date;
                out_applied := false;
                out_message := 'Dilewati: ada izin/cuti/sakit disetujui';
                return next;
                continue;
            end if;

            -- Cek apakah attendance sudah ada
            select count(*) into v_existing_count
            from preskal_new.attendance_daily d
            where d.nik_nip = v_user.nik_nip and d.tanggal = v_current_date;

            if v_existing_count > 0 and v_mode = 'skip_existing' then
                out_nik := v_user.nik_nip;
                out_nama := v_user.full_name;
                out_tanggal := v_current_date;
                out_applied := false;
                out_message := 'Data sudah ada, dilewati (skip_existing)';
                return next;
            else
                -- UPDATE dengan COALESCE pattern (partial update)
                update preskal_new.attendance_daily
                set jam_masuk = COALESCE(p_jam_masuk, jam_masuk),
                    jam_pulang = COALESCE(p_jam_pulang, jam_pulang),
                    jam_mon1 = COALESCE(p_jam_mon1, jam_mon1),
                    jam_mon2 = COALESCE(p_jam_mon2, jam_mon2),
                    jam_mon3 = COALESCE(p_jam_mon3, jam_mon3),
                    jam_mon4 = COALESCE(p_jam_mon4, jam_mon4),
                    dispensation_reason = v_reason,
                    dispensation_applied_by = v_admin.username,
                    dispensation_applied_at = now(),
                    updated_at = now()
                where nik_nip = v_user.nik_nip and tanggal = v_current_date;

                get diagnostics v_upsert_count = row_count;

                -- Jika tidak ada row yang di-update, INSERT baru
                if v_upsert_count = 0 then
                    insert into preskal_new.attendance_daily (
                        nik_nip, tanggal, nama,
                        jam_masuk, jam_pulang,
                        jam_mon1, jam_mon2, jam_mon3, jam_mon4,
                        dispensation_reason, dispensation_applied_by, dispensation_applied_at,
                        type_terakhir, lokasi_terakhir
                    ) values (
                        v_user.nik_nip, v_current_date, v_user.full_name,
                        p_jam_masuk, p_jam_pulang,
                        p_jam_mon1, p_jam_mon2, p_jam_mon3, p_jam_mon4,
                        v_reason, v_admin.username, now(),
                        'dispensasi', 'Dispensasi oleh admin'
                    );
                end if;

                out_nik := v_user.nik_nip;
                out_nama := v_user.full_name;
                out_tanggal := v_current_date;
                out_applied := true;
                out_message := 'Dispensasi diterapkan';
                return next;
            end if;

        -- Jika target semua user
        else
            for v_user in
                select au.nik_nip, au.full_name
                from preskal_new.app_users au
                where au.is_active = true and lower(au.role) = 'user'
                order by au.nik_nip
            loop
                -- Skip jika ada SA approved
                select exists (
                    select 1 from preskal_new.special_attendance_requests sar
                    where sar.requester_identity = v_user.nik_nip
                      and sar.review_status = 'approved'
                      and sar.selected_date <= v_current_date
                      and coalesce(sar.end_date, sar.selected_date) >= v_current_date
                ) into v_has_sa;

                if v_has_sa then
                    out_nik := v_user.nik_nip;
                    out_nama := v_user.full_name;
                    out_tanggal := v_current_date;
                    out_applied := false;
                    out_message := 'Dilewati: ada izin/cuti/sakit disetujui';
                    return next;
                    continue;
                end if;

                -- Cek apakah attendance sudah ada
                select count(*) into v_existing_count
                from preskal_new.attendance_daily d
                where d.nik_nip = v_user.nik_nip and d.tanggal = v_current_date;

                if v_existing_count > 0 and v_mode = 'skip_existing' then
                    out_nik := v_user.nik_nip;
                    out_nama := v_user.full_name;
                    out_tanggal := v_current_date;
                    out_applied := false;
                    out_message := 'Data sudah ada, dilewati';
                    return next;
                else
                    -- UPDATE dengan COALESCE pattern
                    update preskal_new.attendance_daily
                    set jam_masuk = COALESCE(p_jam_masuk, jam_masuk),
                        jam_pulang = COALESCE(p_jam_pulang, jam_pulang),
                        jam_mon1 = COALESCE(p_jam_mon1, jam_mon1),
                        jam_mon2 = COALESCE(p_jam_mon2, jam_mon2),
                        jam_mon3 = COALESCE(p_jam_mon3, jam_mon3),
                        jam_mon4 = COALESCE(p_jam_mon4, jam_mon4),
                        dispensation_reason = v_reason,
                        dispensation_applied_by = v_admin.username,
                        dispensation_applied_at = now(),
                        updated_at = now()
                    where nik_nip = v_user.nik_nip and tanggal = v_current_date;

                    get diagnostics v_upsert_count = row_count;

                    -- Jika tidak ada row yang di-update, INSERT baru
                    if v_upsert_count = 0 then
                        insert into preskal_new.attendance_daily (
                            nik_nip, tanggal, nama,
                            jam_masuk, jam_pulang,
                            jam_mon1, jam_mon2, jam_mon3, jam_mon4,
                            dispensation_reason, dispensation_applied_by, dispensation_applied_at,
                            type_terakhir, lokasi_terakhir
                        ) values (
                            v_user.nik_nip, v_current_date, v_user.full_name,
                            p_jam_masuk, p_jam_pulang,
                            p_jam_mon1, p_jam_mon2, p_jam_mon3, p_jam_mon4,
                            v_reason, v_admin.username, now(),
                            'dispensasi', 'Dispensasi oleh admin'
                        );
                    end if;

                    out_nik := v_user.nik_nip;
                    out_nama := v_user.full_name;
                    out_tanggal := v_current_date;
                    out_applied := true;
                    out_message := 'Dispensasi diterapkan';
                    return next;
                end if;
            end loop;
        end if;
    end loop;
end;
$function$;

-- Grant execute
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_apply_dispensasi_v5(
    text, date, date, text,
    time without time zone, time without time zone,
    time without time zone, time without time zone,
    time without time zone, time without time zone,
    text, text
) TO anon, authenticated;

-- Schema reload
NOTIFY pgrst, 'reload schema';
