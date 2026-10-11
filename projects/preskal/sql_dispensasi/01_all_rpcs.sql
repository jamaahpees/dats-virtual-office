-- ============================================================
-- ALL RPCs for Dispensasi & Fix Data, Perbaikan Detail, 
-- and Pengajuan Khusus (Batch SA)
--
-- CARA PAKAI (DEMO DATABASE):
--   1. Buka Supabase Dashboard → SQL Editor
--   2. Copy-paste SELURUH isi file ini
--   3. Run
--   4. Pastikan tidak ada error merah
-- ============================================================

-- ╔════════════════════════════════════════════════════════════╗
-- ║  NUCLEAR DROP: Hapus semua versi lama fungsi               ║
-- ╚════════════════════════════════════════════════════════════╝
do $$ declare f oid; begin
    for f in select p.oid from pg_proc p join pg_namespace n on p.pronamespace = n.oid
        where n.nspname = 'public' and p.proname in (
            'admin_preview_dispensasi_v4', 'admin_apply_dispensasi_v4',
            'admin_preview_fix_data_v4', 'admin_apply_fix_data_v4',
            'admin_cleaner_preview_v1', 'admin_cleaner_execute_v1',
            'admin_set_attendance_detail', 'admin_set_attendance_sa',
            'admin_preview_batch_sa_by_session', 'admin_batch_set_attendance_sa_by_session'
        )
    loop execute 'drop function ' || f::regprocedure || ' cascade'; end loop;
end; $$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  1) PREVIEW DISPENSASI V4                                  ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_preview_dispensasi_v4(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_target_nik text default null
)
returns table (
    affected_users bigint,
    total_days integer,
    total_records bigint,
    sample_niks text[],
    sample_dates date[]
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_user_count bigint;
    v_day_count integer;
    v_samples text[];
begin
    v_admin := private.require_admin_session(p_admin_session_token);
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
        from public.app_users au
        where au.nik_nip = v_target_nik
          and au.is_active = true and lower(au.role) = 'user'
          and not exists (
              select 1 from public.special_attendance_requests sar
              where sar.requester_identity = au.nik_nip
                and sar.review_status = 'approved'
                and sar.selected_date <= p_end_date
                and coalesce(sar.end_date, sar.selected_date) >= p_start_date
          );
        if coalesce(v_user_count, 0) = 0 then
            raise exception 'User dengan NIK % tidak ditemukan, tidak aktif, atau sudah memiliki izin/cuti/sakit disetujui.', v_target_nik using errcode = 'P0001';
        end if;
    else
        select count(*), (array_agg(au.nik_nip order by au.nik_nip))[1:5]
        into v_user_count, v_samples
        from public.app_users au
        where au.is_active = true and lower(au.role) = 'user'
          and not exists (
              select 1 from public.special_attendance_requests sar
              where sar.requester_identity = au.nik_nip
                and sar.review_status = 'approved'
                and sar.selected_date <= p_end_date
                and coalesce(sar.end_date, sar.selected_date) >= p_start_date
          );
    end if;

    affected_users := v_user_count;
    total_days := v_day_count;
    total_records := v_user_count * v_day_count;
    sample_niks := v_samples;
    sample_dates := array(select generate_series(p_start_date, p_end_date, '1 day'::interval)::date);
    return next;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  2) APPLY DISPENSASI V4 (manual UPSERT + skip SA approved) ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_apply_dispensasi_v4(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_target_nik text default null,
    p_jam_masuk time default '07:30:00',
    p_jam_pulang time default '16:00:00',
    p_jam_mon1 time default '07:30:00',
    p_jam_mon2 time default '10:00:00',
    p_jam_mon3 time default '13:00:00',
    p_jam_mon4 time default '15:30:00',
    p_reason text default '',
    p_mode text default 'skip_existing'
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_applied boolean,
    out_message text
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_reason text := btrim(coalesce(p_reason, ''));
    v_mode text := lower(btrim(coalesce(p_mode, 'skip_existing')));
    v_user record;
    v_current_date date;
    v_existing_count int;
    v_has_sa boolean;
    v_upsert_count int;
begin
    v_admin := private.require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;
    if v_reason = '' then
        raise exception 'Alasan dispensasi wajib diisi.' using errcode = 'P0001';
    end if;
    if v_mode not in ('skip_existing', 'overwrite') then
        raise exception 'Mode harus "skip_existing" atau "overwrite".' using errcode = 'P0001';
    end if;

    for v_current_date in select generate_series(p_start_date, p_end_date, '1 day'::interval)::date
    loop
        if v_target_nik != '' then
            select au.nik_nip, au.full_name into v_user
            from public.app_users au
            where au.nik_nip = v_target_nik and au.is_active = true and lower(au.role) = 'user';
            if v_user.nik_nip is null then
                raise exception 'User dengan NIK % tidak ditemukan.', v_target_nik using errcode = 'P0001';
            end if;

            select exists (
                select 1 from public.special_attendance_requests sar
                where sar.requester_identity = v_user.nik_nip
                  and sar.review_status = 'approved'
                  and sar.selected_date <= v_current_date
                  and coalesce(sar.end_date, sar.selected_date) >= v_current_date
            ) into v_has_sa;

            if v_has_sa then
                out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
                out_applied := false; out_message := 'Dilewati: ada izin/cuti/sakit disetujui'; return next;
                continue;
            end if;

            select count(*) into v_existing_count
            from public.attendance_daily d
            where d.nik_nip = v_user.nik_nip and d.tanggal = v_current_date;

            if v_existing_count > 0 and v_mode = 'skip_existing' then
                out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
                out_applied := false; out_message := 'Data sudah ada, dilewati (skip_existing)'; return next;
            else
                update public.attendance_daily
                set jam_masuk = p_jam_masuk, jam_pulang = p_jam_pulang,
                    jam_mon1 = p_jam_mon1, jam_mon2 = p_jam_mon2,
                    jam_mon3 = p_jam_mon3, jam_mon4 = p_jam_mon4,
                    dispensation_reason = v_reason,
                    dispensation_applied_by = v_admin.username,
                    dispensation_applied_at = now(), updated_at = now()
                where nik_nip = v_user.nik_nip and tanggal = v_current_date;

                get diagnostics v_upsert_count = row_count;
                if v_upsert_count = 0 then
                    insert into public.attendance_daily (
                        nik_nip, tanggal, nama, jam_masuk, jam_pulang,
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

                out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
                out_applied := true; out_message := 'Dispensasi diterapkan'; return next;
            end if;
        else
            for v_user in
                select au.nik_nip, au.full_name
                from public.app_users au
                where au.is_active = true and lower(au.role) = 'user'
                order by au.nik_nip
            loop
                select exists (
                    select 1 from public.special_attendance_requests sar
                    where sar.requester_identity = v_user.nik_nip
                      and sar.review_status = 'approved'
                      and sar.selected_date <= v_current_date
                      and coalesce(sar.end_date, sar.selected_date) >= v_current_date
                ) into v_has_sa;

                if v_has_sa then
                    out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
                    out_applied := false; out_message := 'Dilewati: ada izin/cuti/sakit disetujui'; return next;
                    continue;
                end if;

                select count(*) into v_existing_count
                from public.attendance_daily d
                where d.nik_nip = v_user.nik_nip and d.tanggal = v_current_date;

                if v_existing_count > 0 and v_mode = 'skip_existing' then
                    out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
                    out_applied := false; out_message := 'Data sudah ada, dilewati'; return next;
                else
                    update public.attendance_daily
                    set jam_masuk = p_jam_masuk, jam_pulang = p_jam_pulang,
                        jam_mon1 = p_jam_mon1, jam_mon2 = p_jam_mon2,
                        jam_mon3 = p_jam_mon3, jam_mon4 = p_jam_mon4,
                        dispensation_reason = v_reason,
                        dispensation_applied_by = v_admin.username,
                        dispensation_applied_at = now(), updated_at = now()
                    where nik_nip = v_user.nik_nip and tanggal = v_current_date;

                    get diagnostics v_upsert_count = row_count;
                    if v_upsert_count = 0 then
                        insert into public.attendance_daily (
                            nik_nip, tanggal, nama, jam_masuk, jam_pulang,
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

                    out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
                    out_applied := true; out_message := 'Dispensasi diterapkan'; return next;
                end if;
            end loop;
        end if;
    end loop;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  3) PREVIEW FIX DATA V4 (skip SA approved)                  ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_preview_fix_data_v4(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_nik text default null
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_cur_masuk time,
    out_cur_pulang time,
    out_prop_masuk time,
    out_prop_pulang time,
    out_has_changes boolean
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_target_nik text := btrim(coalesce(p_nik, ''));
    v_record public.attendance_daily%rowtype;
    v_earliest time;
    v_latest time;
    v_has_changes boolean;
    v_has_sa boolean;
    v_count int := 0;
begin
    perform private.require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    if v_target_nik = '' then
        for v_record in
            select d.* from public.attendance_daily d
            join public.app_users au on au.nik_nip = d.nik_nip
            where d.tanggal >= p_start_date and d.tanggal <= p_end_date
              and (d.jam_masuk is null or d.jam_pulang is null)
              and au.is_active = true and lower(au.role) = 'user'
              and not exists (
                  select 1 from public.special_attendance_requests sar
                  where sar.requester_identity = d.nik_nip
                    and sar.review_status = 'approved'
                    and sar.selected_date <= d.tanggal
                    and coalesce(sar.end_date, sar.selected_date) >= d.tanggal
              )
            order by d.nik_nip, d.tanggal
        loop
            select least(v_record.jam_masuk, v_record.jam_pulang,
                         v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4),
                   greatest(v_record.jam_masuk, v_record.jam_pulang,
                            v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4)
            into v_earliest, v_latest;
            v_has_changes := (v_record.jam_masuk is distinct from v_earliest)
                          or (v_record.jam_pulang is distinct from v_latest);
            out_nik := v_record.nik_nip; out_nama := v_record.nama; out_tanggal := v_record.tanggal;
            out_cur_masuk := v_record.jam_masuk; out_cur_pulang := v_record.jam_pulang;
            out_prop_masuk := v_earliest; out_prop_pulang := v_latest;
            out_has_changes := v_has_changes; v_count := v_count + 1; return next;
        end loop;
    else
        for v_record in
            select d.* from public.attendance_daily d
            where d.nik_nip = v_target_nik
              and d.tanggal >= p_start_date and d.tanggal <= p_end_date
              and (d.jam_masuk is null or d.jam_pulang is null)
              and not exists (
                  select 1 from public.special_attendance_requests sar
                  where sar.requester_identity = d.nik_nip
                    and sar.review_status = 'approved'
                    and sar.selected_date <= d.tanggal
                    and coalesce(sar.end_date, sar.selected_date) >= d.tanggal
              )
            order by d.tanggal
        loop
            select least(v_record.jam_masuk, v_record.jam_pulang,
                         v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4),
                   greatest(v_record.jam_masuk, v_record.jam_pulang,
                            v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4)
            into v_earliest, v_latest;
            v_has_changes := (v_record.jam_masuk is distinct from v_earliest)
                          or (v_record.jam_pulang is distinct from v_latest);
            out_nik := v_record.nik_nip; out_nama := v_record.nama; out_tanggal := v_record.tanggal;
            out_cur_masuk := v_record.jam_masuk; out_cur_pulang := v_record.jam_pulang;
            out_prop_masuk := v_earliest; out_prop_pulang := v_latest;
            out_has_changes := v_has_changes; v_count := v_count + 1; return next;
        end loop;
    end if;
    if v_count = 0 then
        raise exception 'Tidak ada data absensi yang perlu diperbaiki (atau semua sudah memiliki izin/cuti/sakit).' using errcode = 'P0001';
    end if;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  4) APPLY FIX DATA V4 (skip SA approved)                    ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_apply_fix_data_v4(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_nik text default null
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_old_masuk time,
    out_old_pulang time,
    out_new_masuk time,
    out_new_pulang time,
    out_applied boolean,
    out_message text
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_target_nik text := btrim(coalesce(p_nik, ''));
    v_record public.attendance_daily%rowtype;
    v_earliest time;
    v_latest time;
    v_count int := 0;
begin
    perform private.require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    if v_target_nik = '' then
        for v_record in
            select d.* from public.attendance_daily d
            join public.app_users au on au.nik_nip = d.nik_nip
            where d.tanggal >= p_start_date and d.tanggal <= p_end_date
              and (d.jam_masuk is null or d.jam_pulang is null)
              and au.is_active = true and lower(au.role) = 'user'
              and not exists (
                  select 1 from public.special_attendance_requests sar
                  where sar.requester_identity = d.nik_nip
                    and sar.review_status = 'approved'
                    and sar.selected_date <= d.tanggal
                    and coalesce(sar.end_date, sar.selected_date) >= d.tanggal
              )
            order by d.nik_nip, d.tanggal
        loop
            select least(v_record.jam_masuk, v_record.jam_pulang,
                         v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4),
                   greatest(v_record.jam_masuk, v_record.jam_pulang,
                            v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4)
            into v_earliest, v_latest;
            update public.attendance_daily
            set jam_masuk = v_earliest, jam_pulang = v_latest, updated_at = now()
            where nik_nip = v_record.nik_nip and tanggal = v_record.tanggal;
            out_nik := v_record.nik_nip; out_nama := v_record.nama; out_tanggal := v_record.tanggal;
            out_old_masuk := v_record.jam_masuk; out_old_pulang := v_record.jam_pulang;
            out_new_masuk := v_earliest; out_new_pulang := v_latest;
            out_applied := true; out_message := 'Data berhasil diperbaiki';
            v_count := v_count + 1; return next;
        end loop;
    else
        for v_record in
            select d.* from public.attendance_daily d
            where d.nik_nip = v_target_nik
              and d.tanggal >= p_start_date and d.tanggal <= p_end_date
              and (d.jam_masuk is null or d.jam_pulang is null)
              and not exists (
                  select 1 from public.special_attendance_requests sar
                  where sar.requester_identity = d.nik_nip
                    and sar.review_status = 'approved'
                    and sar.selected_date <= d.tanggal
                    and coalesce(sar.end_date, sar.selected_date) >= d.tanggal
              )
            order by d.tanggal
        loop
            select least(v_record.jam_masuk, v_record.jam_pulang,
                         v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4),
                   greatest(v_record.jam_masuk, v_record.jam_pulang,
                            v_record.jam_mon1, v_record.jam_mon2, v_record.jam_mon3, v_record.jam_mon4)
            into v_earliest, v_latest;
            update public.attendance_daily
            set jam_masuk = v_earliest, jam_pulang = v_latest, updated_at = now()
            where nik_nip = v_record.nik_nip and tanggal = v_record.tanggal;
            out_nik := v_record.nik_nip; out_nama := v_record.nama; out_tanggal := v_record.tanggal;
            out_old_masuk := v_record.jam_masuk; out_old_pulang := v_record.jam_pulang;
            out_new_masuk := v_earliest; out_new_pulang := v_latest;
            out_applied := true; out_message := 'Data berhasil diperbaiki';
            v_count := v_count + 1; return next;
        end loop;
    end if;
    if v_count = 0 then
        raise exception 'Tidak ada data absensi yang perlu diperbaiki (atau semua sudah memiliki izin/cuti/sakit).' using errcode = 'P0001';
    end if;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  5) CLEANER: Preview conflict records                      ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_cleaner_preview_v1(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_target_nik text default null
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_sa_type text,
    out_jam_masuk time,
    out_jam_pulang time,
    out_status_kehadiran text
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_record record;
    v_sa record;
    v_count int := 0;
begin
    v_admin := private.require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    for v_record in
        select d.nik_nip, d.nama, d.tanggal, d.jam_masuk, d.jam_pulang,
               d.jam_mon1, d.jam_mon2, d.jam_mon3, d.jam_mon4
        from public.attendance_daily d
        join public.app_users au on au.nik_nip = d.nik_nip
        where d.tanggal >= p_start_date and d.tanggal <= p_end_date
          and au.is_active = true and lower(au.role) = 'user'
          and (v_target_nik = '' or d.nik_nip = v_target_nik)
        order by d.nik_nip, d.tanggal
    loop
        select sar.type into v_sa
        from public.special_attendance_requests sar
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
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  6) CLEANER: Execute delete conflict records                ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_cleaner_execute_v1(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_target_nik text default null
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_sa_type text,
    out_deleted boolean,
    out_message text
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_record record;
    v_sa record;
    v_count int := 0;
begin
    v_admin := private.require_admin_session(p_admin_session_token);
    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    for v_record in
        select d.nik_nip, d.nama, d.tanggal
        from public.attendance_daily d
        join public.app_users au on au.nik_nip = d.nik_nip
        where d.tanggal >= p_start_date and d.tanggal <= p_end_date
          and au.is_active = true and lower(au.role) = 'user'
          and (v_target_nik = '' or d.nik_nip = v_target_nik)
        order by d.nik_nip, d.tanggal
    loop
        select sar.type into v_sa
        from public.special_attendance_requests sar
        where sar.requester_identity = v_record.nik_nip
          and sar.review_status = 'approved'
          and sar.selected_date <= v_record.tanggal
          and coalesce(sar.end_date, sar.selected_date) >= v_record.tanggal
        limit 1;

        if v_sa.type is not null then
            delete from public.attendance_daily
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
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  7) SET ATTENDANCE DETAIL (Edit jam masuk/pulang per hari) ║
-- ║  For: Perbaikan Detail screen                               ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_set_attendance_detail(
    p_admin_session_token text,
    p_nik text,
    p_tanggal date,
    p_jam_masuk time default null,
    p_jam_pulang time default null
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_jam_masuk time,
    out_jam_pulang time,
    out_applied boolean,
    out_message text
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_user record;
    v_old record;
begin
    v_admin := private.require_admin_session(p_admin_session_token);
    v_user := null;

    -- Cari user
    select au.nik_nip, au.full_name into v_user
    from public.app_users au
    where au.nik_nip = p_nik and au.is_active = true;
    if v_user.nik_nip is null then
        raise exception 'User dengan NIK % tidak ditemukan.', p_nik using errcode = 'P0001';
    end if;

    -- Simpan data lama untuk return
    select jam_masuk, jam_pulang into v_old
    from public.attendance_daily
    where nik_nip = p_nik and tanggal = p_tanggal;

    -- Update atau insert
    insert into public.attendance_daily (
        nik_nip, tanggal, nama,
        jam_masuk, jam_pulang,
        type_terakhir, lokasi_terakhir
    ) values (
        p_nik, p_tanggal, v_user.full_name,
        coalesce(p_jam_masuk, v_old.jam_masuk),
        coalesce(p_jam_pulang, v_old.jam_pulang),
        'manual', 'Edit oleh admin'
    )
    on conflict (nik_nip, tanggal)
    do update set
        jam_masuk = coalesce(p_jam_masuk, public.attendance_daily.jam_masuk),
        jam_pulang = coalesce(p_jam_pulang, public.attendance_daily.jam_pulang),
        updated_at = now();

    out_nik := p_nik;
    out_nama := v_user.full_name;
    out_tanggal := p_tanggal;
    out_jam_masuk := coalesce(p_jam_masuk, v_old.jam_masuk);
    out_jam_pulang := coalesce(p_jam_pulang, v_old.jam_pulang);
    out_applied := true;
    out_message := 'Data berhasil disimpan';
    return next;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  8) SET ATTENDANCE SA (Set izin/cuti/sakit per hari)       ║
-- ║  For: Perbaikan Detail screen                               ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_set_attendance_sa(
    p_admin_session_token text,
    p_nik text,
    p_tanggal date,
    p_sa_type text default null
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_sa_type text,
    out_applied boolean,
    out_message text
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_user record;
    v_sa_type text;
begin
    v_admin := private.require_admin_session(p_admin_session_token);

    -- Validasi type
    if p_sa_type is not null and p_sa_type not in ('izin', 'sakit', 'cuti') then
        raise exception 'Tipe SA harus izin, sakit, atau cuti.' using errcode = 'P0001';
    end if;

    -- Cari user
    select au.nik_nip, au.full_name into v_user
    from public.app_users au
    where au.nik_nip = p_nik and au.is_active = true;
    if v_user.nik_nip is null then
        raise exception 'User dengan NIK % tidak ditemukan.', p_nik using errcode = 'P0001';
    end if;

    v_sa_type := p_sa_type;

    -- Update atau insert
    insert into public.attendance_daily (
        nik_nip, tanggal, nama,
        sa_type, type_terakhir, lokasi_terakhir
    ) values (
        p_nik, p_tanggal, v_user.full_name,
        v_sa_type, 'manual', 'SA oleh admin'
    )
    on conflict (nik_nip, tanggal)
    do update set
        sa_type = v_sa_type,
        updated_at = now();

    out_nik := p_nik;
    out_nama := v_user.full_name;
    out_tanggal := p_tanggal;
    out_sa_type := v_sa_type;
    out_applied := true;
    out_message := case when v_sa_type is not null then v_sa_type || ' diterapkan' else 'Izin/cuti/sakit dihapus' end;
    return next;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  9) PREVIEW BATCH SA (Pengajuan Khusus batch)              ║
-- ╚════════════════════════════════════════════════════════════╝
drop function if exists public.admin_preview_batch_sa_by_session(text, date, date, text);
create or replace function public.admin_preview_batch_sa_by_session(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_target_nik text default null
)
returns table (
    total_users bigint,
    total_days integer,
    total_records bigint,
    sample_niks text[],
    sample_dates date[]
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_user_count bigint;
    v_day_count integer;
    v_samples text[];
begin
    v_admin := private.require_admin_session(p_admin_session_token);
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
        from public.app_users au
        where au.nik_nip = v_target_nik
          and au.is_active = true
          and lower(au.role) = 'user';
        if coalesce(v_user_count, 0) = 0 then
            raise exception 'User dengan NIK % tidak ditemukan atau tidak aktif.', v_target_nik using errcode = 'P0001';
        end if;
    else
        select count(*), (array_agg(au.nik_nip order by au.nik_nip))[1:5]
        into v_user_count, v_samples
        from public.app_users au
        where au.is_active = true and lower(au.role) = 'user';
    end if;

    total_users := v_user_count;
    total_days := v_day_count;
    total_records := v_user_count * v_day_count;
    sample_niks := v_samples;
    sample_dates := array(select generate_series(p_start_date, p_end_date, '1 day'::interval)::date);
    return next;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║ 10) EXECUTE BATCH SA (Input izin/cuti/sakit batch)         ║
-- ╚════════════════════════════════════════════════════════════╝
drop function if exists public.admin_batch_set_attendance_sa_by_session(text, date, date, text, text);
create or replace function public.admin_batch_set_attendance_sa_by_session(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_sa_type text,
    p_target_nik text default null
)
returns table (
    out_nik text,
    out_nama text,
    out_tanggal date,
    out_applied boolean,
    out_message text
)
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin public.app_users%rowtype;
    v_target_nik text := btrim(coalesce(p_target_nik, ''));
    v_user record;
    v_current_date date;
    v_upsert_count int;
begin
    v_admin := private.require_admin_session(p_admin_session_token);

    -- Validasi type
    if p_sa_type is null or p_sa_type not in ('izin', 'sakit', 'cuti') then
        raise exception 'Tipe SA harus izin, sakit, atau cuti.' using errcode = 'P0001';
    end if;

    if p_start_date is null or p_end_date is null then
        raise exception 'Tanggal mulai dan tanggal akhir wajib diisi.' using errcode = 'P0001';
    end if;
    if p_end_date < p_start_date then
        raise exception 'Tanggal akhir tidak boleh sebelum tanggal mulai.' using errcode = 'P0001';
    end if;

    for v_current_date in select generate_series(p_start_date, p_end_date, '1 day'::interval)::date
    loop
        if v_target_nik != '' then
            -- Single user mode
            select au.nik_nip, au.full_name into v_user
            from public.app_users au
            where au.nik_nip = v_target_nik and au.is_active = true and lower(au.role) = 'user';
            if v_user.nik_nip is null then
                raise exception 'User dengan NIK % tidak ditemukan.', v_target_nik using errcode = 'P0001';
            end if;

            insert into public.attendance_daily (
                nik_nip, tanggal, nama,
                sa_type, type_terakhir, lokasi_terakhir
            ) values (
                v_user.nik_nip, v_current_date, v_user.full_name,
                p_sa_type, 'manual', 'Batch SA oleh admin'
            )
            on conflict (nik_nip, tanggal)
            do update set
                sa_type = p_sa_type,
                updated_at = now();

            out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
            out_applied := true; out_message := p_sa_type || ' diterapkan'; return next;
        else
            -- Batch mode: all active users
            for v_user in
                select au.nik_nip, au.full_name
                from public.app_users au
                where au.is_active = true and lower(au.role) = 'user'
                order by au.nik_nip
            loop
                insert into public.attendance_daily (
                    nik_nip, tanggal, nama,
                    sa_type, type_terakhir, lokasi_terakhir
                ) values (
                    v_user.nik_nip, v_current_date, v_user.full_name,
                    p_sa_type, 'manual', 'Batch SA oleh admin'
                )
                on conflict (nik_nip, tanggal)
                do update set
                    sa_type = p_sa_type,
                    updated_at = now();

                out_nik := v_user.nik_nip; out_nama := v_user.full_name; out_tanggal := v_current_date;
                out_applied := true; out_message := p_sa_type || ' diterapkan'; return next;
            end loop;
        end if;
    end loop;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  RELOAD SCHEMA                                              ║
-- ╚════════════════════════════════════════════════════════════╝
notify pgrst, 'reload schema';
notify pgrst, 'reload config';

-- ╔════════════════════════════════════════════════════════════╗
-- ║  VERIFICATION                                              ║
-- ╚════════════════════════════════════════════════════════════╝
-- Jalankan query berikut untuk verifikasi:
-- SELECT proname FROM pg_proc WHERE proname IN (
--   'admin_preview_dispensasi_v4', 'admin_apply_dispensasi_v4',
--   'admin_preview_fix_data_v4', 'admin_apply_fix_data_v4',
--   'admin_cleaner_preview_v1', 'admin_cleaner_execute_v1',
--   'admin_set_attendance_detail', 'admin_set_attendance_sa',
--   'admin_preview_batch_sa_by_session', 'admin_batch_set_attendance_sa_by_session'
-- );
-- ============================================================
-- DONE. Refresh halaman web & test.
-- ============================================================
