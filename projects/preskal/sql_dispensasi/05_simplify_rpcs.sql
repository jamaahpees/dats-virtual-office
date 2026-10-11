-- ============================================================
-- FILE: 05_simplify_rpcs.sql
-- DESC: Sederhanakan 10 RPC → 8 RPC (hilangkan duplikasi)
-- DATE: 2026-07-11
--
-- PERUBAHAN:
-- 1. admin_preview_dispensasi_v4 + admin_preview_batch_sa_by_session
--    → admin_preview_users (dengan parameter p_skip_sa_approved)
-- 2. admin_set_attendance_sa DIHAPUS (digantikan batch version)
-- 3. admin_batch_set_attendance_sa_by_session → admin_batch_set_attendance_sa
-- 4. 6 RPC lainnya tetap (apply_dispensasi, fix_data, cleaner, set_detail)
-- ============================================================

-- ╔════════════════════════════════════════════════════════════╗
-- ║  NUCLEAR DROP: Hapus 4 fungsi yang diubah/digabung         ║
-- ╚════════════════════════════════════════════════════════════╝
do $$ declare f oid; begin
    for f in select p.oid from pg_proc p join pg_namespace n on p.pronamespace = n.oid
        where n.nspname = 'public' and p.proname in (
            'admin_preview_dispensasi_v4',
            'admin_set_attendance_sa',
            'admin_preview_batch_sa_by_session',
            'admin_batch_set_attendance_sa_by_session'
        )
    loop execute 'drop function ' || f::regprocedure || ' cascade'; end loop;
end; $$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  1) admin_preview_users (MERGER preview dispensasi + batch) ║
-- ║     p_skip_sa_approved = true  → skip SA approved (dispensasi)
-- ║     p_skip_sa_approved = false → semua user (batch SA)
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_preview_users(
    p_admin_session_token text,
    p_start_date date,
    p_end_date date,
    p_target_nik text default null,
    p_skip_sa_approved boolean default false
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
          and au.is_active = true and lower(au.role) = 'user'
          and (not p_skip_sa_approved or not exists (
              select 1 from public.special_attendance_requests sar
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
        from public.app_users au
        where au.is_active = true and lower(au.role) = 'user'
          and (not p_skip_sa_approved or not exists (
              select 1 from public.special_attendance_requests sar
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
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  2) admin_batch_set_attendance_sa (MERGER single + batch)   ║
-- ║     Gunakan start_date = end_date untuk single hari          ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_batch_set_attendance_sa(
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
    if p_sa_type is not null and p_sa_type not in ('izin', 'sakit', 'cuti') then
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
                p_sa_type, 'manual', 'SA oleh admin'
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
-- ║  VERIFICATION (jalankan query berikut)                      ║
-- ╚════════════════════════════════════════════════════════════╝
-- SELECT proname FROM pg_proc WHERE proname IN (
--   'admin_preview_users', 'admin_apply_dispensasi_v4',
--   'admin_preview_fix_data_v4', 'admin_apply_fix_data_v4',
--   'admin_cleaner_preview_v1', 'admin_cleaner_execute_v1',
--   'admin_set_attendance_detail', 'admin_batch_set_attendance_sa'
-- );
-- ============================================================
-- RINGKASAN:
-- Sebelum: 10 RPC → Sesudah: 8 RPC
-- Dihapus: admin_preview_dispensasi_v4, admin_set_attendance_sa,
--          admin_preview_batch_sa_by_session, admin_batch_set_attendance_sa_by_session
-- Ditambah: admin_preview_users, admin_batch_set_attendance_sa
-- Tetap: admin_apply_dispensasi_v4, admin_preview_fix_data_v4,
--        admin_apply_fix_data_v4, admin_cleaner_preview_v1,
--        admin_cleaner_execute_v1, admin_set_attendance_detail
-- ============================================================
