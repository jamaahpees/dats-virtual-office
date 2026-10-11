-- ============================================================
-- FILE: 06_add_weekdays_only_setting.sql
-- DESC: Tambah setting weekdays_only untuk abaikan weekend
-- DATE: 2026-07-11
--
-- FUNGSI:
-- Jika weekdays_only = true, sistem tidak memperhitungkan
-- kehadiran hari Sabtu dan Minggu dalam laporan absensi
-- ============================================================

-- ╔════════════════════════════════════════════════════════════╗
-- ║  1) Add column weekdays_only ke institution_settings      ║
-- ╚════════════════════════════════════════════════════════════╝
alter table public.institution_settings
add column if not exists weekdays_only boolean default false;

-- Set default value untuk row yang sudah ada (id = 1)
update public.institution_settings
set weekdays_only = false
where id = 1 and weekdays_only is null;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  2) Update RPC get_institution_settings                    ║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.get_institution_settings()
returns table (
    id integer,
    instansi_name text,
    logo_url text,
    logo_storage_path text,
    signer_name text,
    signer_role text,
    signer_signature_url text,
    signer_signature_storage_path text,
    weekdays_only boolean,
    created_at timestamp with time zone,
    updated_at timestamp with time zone,
    updated_by_username text
)
language plpgsql
security definer
set search_path = public
as $$
begin
    return query
    select
        ins.id,
        ins.instansi_name,
        ins.logo_url,
        ins.logo_storage_path,
        ins.signer_name,
        ins.signer_role,
        ins.signer_signature_url,
        ins.signer_signature_storage_path,
        coalesce(ins.weekdays_only, false),
        ins.created_at,
        ins.updated_at,
        ins.updated_by_username
    from public.institution_settings ins
    where ins.id = 1;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  3) Update RPC admin_update_institution_settings_by_session║
-- ╚════════════════════════════════════════════════════════════╝
create or replace function public.admin_update_institution_settings_by_session(
    p_admin_session_token text,
    p_instansi_name text default null,
    p_logo_url text default null,
    p_logo_storage_path text default null,
    p_signer_name text default null,
    p_signer_role text default null,
    p_signer_signature_url text default null,
    p_signer_signature_storage_path text default null,
    p_weekdays_only boolean default null
)
returns public.institution_settings
language plpgsql
security definer
set search_path = public, private
as $$
declare
    v_admin_username text;
    v_session private.admin_session_tokens%rowtype;
    v_updated public.institution_settings;
begin
    -- Get session record
    select *
    into v_session
    from private.admin_session_tokens
    where token_hash = private.hash_admin_session_token(btrim(coalesce(p_admin_session_token, '')))
      and revoked_at is null
      and expires_at > now()
    order by created_at desc
    limit 1;

    if v_session.id is null then
        raise exception 'Sesi admin tidak valid. Silakan login ulang.' using errcode = 'P0001';
    end if;

    select username into v_admin_username
    from public.app_users
    where username = v_session.admin_username
      and is_active = true
      and lower(role) = 'admin'
    limit 1;

    if v_admin_username is null then
        raise exception 'Kredensial admin tidak valid.' using errcode = 'P0001';
    end if;

    -- Update settings
    update public.institution_settings
    set
        instansi_name = coalesce(p_instansi_name, instansi_name),
        logo_url = coalesce(p_logo_url, logo_url),
        logo_storage_path = coalesce(p_logo_storage_path, logo_storage_path),
        signer_name = coalesce(p_signer_name, signer_name),
        signer_role = coalesce(p_signer_role, signer_role),
        signer_signature_url = coalesce(p_signer_signature_url, signer_signature_url),
        signer_signature_storage_path = coalesce(p_signer_signature_storage_path, signer_signature_storage_path),
        weekdays_only = coalesce(p_weekdays_only, weekdays_only),
        updated_at = now(),
        updated_by_username = v_admin_username
    where id = 1
    returning * into v_updated;

    return v_updated;
end;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  RELOAD SCHEMA                                              ║
-- ╚════════════════════════════════════════════════════════════╝
notify pgrst, 'reload schema';
notify pgrst, 'reload config';

-- ╔════════════════════════════════════════════════════════════╗
-- ║  VERIFICATION                                               ║
-- ╚════════════════════════════════════════════════════════════╝
-- select weekdays_only from institution_settings where id = 1;
-- select proname from pg_proc where proname in ('get_institution_settings', 'admin_update_institution_settings_by_session');
-- ============================================================