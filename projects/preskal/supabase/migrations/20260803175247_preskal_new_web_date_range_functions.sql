-- ============================================================
-- MIGRATION: preskal_new_web_date_range_functions
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-03
-- Deskripsi: 3 fungsi baru untuk web admin (PHASE 1 migrasi web
--   ke schema preskal_new). Versi date-range agar tidak bentrok
--   dengan versi Android pn_admin_cleaner_preview(text,integer).
--   Hanya menyentuh schema preskal_new — public TIDAK disentuh.
-- ============================================================

CREATE OR REPLACE FUNCTION preskal_new.pn_admin_preview_users(p_admin_session_token text, p_start_date date, p_end_date date, p_target_nik text DEFAULT NULL::text, p_skip_sa_approved boolean DEFAULT false)
 RETURNS TABLE(total_users bigint, total_days integer, total_records bigint, sample_niks text[], sample_dates date[])
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new', 'extensions'
AS $function$
declare
    v_admin preskal_new.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_user_count bigint;
    v_day_count integer;
    v_samples text[];
begin
    v_admin := preskal_new.pn_require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;
    v_day_count := (p_end_date - p_start_date) + 1;

    if v_target_nik != '' then
        select count(*), (array_agg(au.nik_nip))
        into v_user_count, v_samples
        from preskal_new.app_users au
        where au.nik_nip = v_target_nik
          and au.is_active = true and lower(au.role) = 'user'
          and (not p_skip_sa_approved or not exists (
              select 1 from preskal_new.special_attendance_requests sar
              where sar.requester_identity = au.nik_nip
                and sar.review_status = 'approved'
                and sar.selected_date <= p_end_date
                and coalesce(sar.end_date, sar.selected_date) >= p_start_date
          ));
        if coalesce(v_user_count, 0) = 0 then
            raise exception 'User dengan NIK % tidak ditemukan, tidak aktif, atau sudah memiliki izin/cuti/sakit disetujui.', v_target_nik using errcode = 'P0001';
        end if;
    else
        select count(*), (array_agg(au.nik_nip order by au.nik_nip))[1:5]
        into v_user_count, v_samples
        from preskal_new.app_users au
        where au.is_active = true and lower(au.role) = 'user'
          and (not p_skip_sa_approved or not exists (
              select 1 from preskal_new.special_attendance_requests sar
              where sar.requester_identity = au.nik_nip
                and sar.review_status = 'approved'
                and sar.selected_date <= p_end_date
                and coalesce(sar.end_date, sar.selected_date) >= p_start_date
          ));
    end if;

    total_users := v_user_count;
    total_days := v_day_count;
    total_records := v_user_count * v_day_count;
    sample_niks := v_samples;
    sample_dates := array(select generate_series(p_start_date, p_end_date, '1 day'::interval)::date);
    return next;
end;
$function$;

CREATE OR REPLACE FUNCTION preskal_new.pn_admin_cleaner_preview_range(p_admin_session_token text, p_start_date date, p_end_date date, p_target_nik text DEFAULT NULL::text)
 RETURNS TABLE(out_nik text, out_nama text, out_tanggal date, out_sa_type text, out_jam_masuk time without time zone, out_jam_pulang time without time zone, out_status_kehadiran text)
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new', 'extensions'
AS $function$
declare
    v_admin preskal_new.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_record record;
    v_sa record;
    v_count int := 0;
begin
    v_admin := preskal_new.pn_require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    for v_record in
        select d.nik_nip, d.nama, d.tanggal, d.jam_masuk, d.jam_pulang,
               d.jam_mon1, d.jam_mon2, d.jam_mon3, d.jam_mon4
        from preskal_new.attendance_daily d
        join preskal_new.app_users au on au.nik_nip = d.nik_nip
        where d.tanggal >= p_start_date and d.tanggal <= p_end_date
          and au.is_active = true and lower(au.role) = 'user'
          and (v_target_nik = '' or d.nik_nip = v_target_nik)
        order by d.nik_nip, d.tanggal
    loop
        select sar.type into v_sa
        from preskal_new.special_attendance_requests sar
        where sar.requester_identity = v_record.nik_nip
          and sar.review_status = 'approved'
          and sar.selected_date <= v_record.tanggal
          and coalesce(sar.end_date, sar.selected_date) >= v_record.tanggal
        limit 1;

        if v_sa.type is not null then
            out_nik := v_record.nik_nip;
            out_nama := v_record.nama;
            out_tanggal := v_record.tanggal;
            out_sa_type := v_sa.type;
            out_jam_masuk := v_record.jam_masuk;
            out_jam_pulang := v_record.jam_pulang;
            out_status_kehadiran := case
                when v_record.jam_masuk is not null or v_record.jam_pulang is not null
                    or v_record.jam_mon1 is not null or v_record.jam_mon2 is not null
                    or v_record.jam_mon3 is not null or v_record.jam_mon4 is not null
                then 'ada_data_absensi'
                else 'kosong'
            end;
            v_count := v_count + 1;
            return next;
        end if;
    end loop;

    if v_count = 0 then
        raise exception 'Tidak ditemukan data absensi yang bentrok dengan izin/cuti/sakit.' using errcode = 'P0001';
    end if;
end;
$function$;

CREATE OR REPLACE FUNCTION preskal_new.pn_admin_cleaner_execute_range(p_admin_session_token text, p_start_date date, p_end_date date, p_target_nik text DEFAULT NULL::text)
 RETURNS TABLE(out_nik text, out_nama text, out_tanggal date, out_sa_type text, out_deleted boolean, out_message text)
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'preskal_new', 'extensions'
AS $function$
declare
    v_admin preskal_new.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_record record;
    v_sa record;
    v_count int := 0;
begin
    v_admin := preskal_new.pn_require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    for v_record in
        select d.nik_nip, d.nama, d.tanggal
        from preskal_new.attendance_daily d
        join preskal_new.app_users au on au.nik_nip = d.nik_nip
        where d.tanggal >= p_start_date and d.tanggal <= p_end_date
          and au.is_active = true and lower(au.role) = 'user'
          and (v_target_nik = '' or d.nik_nip = v_target_nik)
        order by d.nik_nip, d.tanggal
    loop
        select sar.type into v_sa
        from preskal_new.special_attendance_requests sar
        where sar.requester_identity = v_record.nik_nip
          and sar.review_status = 'approved'
          and sar.selected_date <= v_record.tanggal
          and coalesce(sar.end_date, sar.selected_date) >= v_record.tanggal
        limit 1;

        if v_sa.type is not null then
            delete from preskal_new.attendance_daily
            where nik_nip = v_record.nik_nip and tanggal = v_record.tanggal;

            out_nik := v_record.nik_nip;
            out_nama := v_record.nama;
            out_tanggal := v_record.tanggal;
            out_sa_type := v_sa.type;
            out_deleted := true;
            out_message := 'Data absensi dihapus (bentrok dengan ' || v_sa.type || ' disetujui)';
            v_count := v_count + 1;
            return next;
        end if;
    end loop;

    if v_count = 0 then
        raise exception 'Tidak ada data absensi yang perlu dihapus.' using errcode = 'P0001';
    end if;
end;
$function$;

GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_preview_users(text, date, date, text, boolean) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_cleaner_preview_range(text, date, date, text) TO anon, authenticated;
GRANT EXECUTE ON FUNCTION preskal_new.pn_admin_cleaner_execute_range(text, date, date, text) TO anon, authenticated;
