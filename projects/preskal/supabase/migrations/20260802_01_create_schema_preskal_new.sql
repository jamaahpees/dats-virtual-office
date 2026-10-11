-- ============================================================
-- MIGRATION 01: Create schema preskal_new + all tables
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Buat schema baru `preskal_new` sebagai production baru.
--   Production lama (public/private/app_security) TIDAK disentuh.
--   Kolom identik persis dengan production (query information_schema.columns).
--   Idempotent: semua objek pakai IF NOT EXISTS.
-- ============================================================

-- ------------------------------------------------------------
-- 1) SCHEMA
-- ------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS preskal_new;

-- ------------------------------------------------------------
-- 2) SEQUENCES (bigint id yang di production pakai nextval,
--    plus sequence untuk tabel yang id-nya diisi manual oleh RPC)
-- ------------------------------------------------------------
CREATE SEQUENCE IF NOT EXISTS preskal_new.admin_audit_log_id_seq;
CREATE SEQUENCE IF NOT EXISTS preskal_new.user_work_locations_id_seq;
CREATE SEQUENCE IF NOT EXISTS preskal_new.admin_location_radius_presets_id_seq;
CREATE SEQUENCE IF NOT EXISTS preskal_new.admin_session_tokens_id_seq;
-- Sequence tambahan untuk tabel yang di production tidak punya default id
-- (RPC pn_* di migrasi 03-06 akan memakai ini)
CREATE SEQUENCE IF NOT EXISTS preskal_new.special_attendance_requests_id_seq;
CREATE SEQUENCE IF NOT EXISTS preskal_new.antrian_id_seq;
CREATE SEQUENCE IF NOT EXISTS preskal_new.login_attempts_id_seq;
CREATE SEQUENCE IF NOT EXISTS preskal_new.admin_ip_rules_id_seq;
CREATE SEQUENCE IF NOT EXISTS preskal_new.admin_access_events_id_seq;

-- ------------------------------------------------------------
-- 3) TABLES — public (12)
-- ------------------------------------------------------------

-- 3.1 app_users (18 kolom) — PK: username
CREATE TABLE IF NOT EXISTS preskal_new.app_users (
    id                  uuid        NOT NULL DEFAULT gen_random_uuid(),
    username            text        NOT NULL,
    password_hash       text        NOT NULL,
    role                text        NOT NULL DEFAULT 'user',
    is_active           boolean     NOT NULL DEFAULT true,
    nik_nip             text,
    full_name           text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    work_lat            double precision,
    work_lng            double precision,
    work_radius_meters  integer     NOT NULL DEFAULT 100,
    jabatan             text,
    status_pegawai      text,
    work_location       text,
    employee_type       text        DEFAULT 'ASN',
    identity_type       text        DEFAULT 'NIP/NIK',
    snvt                text        DEFAULT 'OPSDA Kalimantan V',
    CONSTRAINT app_users_pkey PRIMARY KEY (username)
);

-- 3.2 attendance_daily (49 kolom) — PK: id, UNIQUE(nik_nip, tanggal)
CREATE TABLE IF NOT EXISTS preskal_new.attendance_daily (
    id                       uuid        NOT NULL DEFAULT gen_random_uuid(),
    nik_nip                  text        NOT NULL,
    tanggal                  date        NOT NULL,
    nama                     text,
    jam_masuk                time,
    lokasi_masuk             text,
    lat_masuk                numeric,
    lng_masuk                numeric,
    jam_pulang               time,
    lokasi_pulang            text,
    lat_pulang               numeric,
    lng_pulang               numeric,
    type_terakhir            text,
    lokasi_terakhir          text,
    lat_terakhir             numeric,
    lng_terakhir             numeric,
    created_at               timestamptz NOT NULL DEFAULT now(),
    updated_at               timestamptz NOT NULL DEFAULT now(),
    drive_file_id            text,
    drive_url                text,
    sheet_synced             boolean     DEFAULT false,
    jam_monitoring           time,
    drive_url_masuk          text,
    drive_url_pulang         text,
    jam_mon1                 time,
    drive_url_mon1           text,
    jam_mon2                 time,
    drive_url_mon2           text,
    jam_mon3                 time,
    drive_url_mon3           text,
    jam_mon4                 time,
    drive_url_mon4           text,
    sync_masuk               boolean     DEFAULT false,
    sync_pulang              boolean     DEFAULT false,
    sync_mon1                boolean     DEFAULT false,
    sync_mon2                boolean     DEFAULT false,
    sync_mon3                boolean     DEFAULT false,
    sync_mon4                boolean     DEFAULT false,
    dispensation_reason      text,
    dispensation_applied_by  text,
    dispensation_applied_at  timestamptz,
    durasi_kerja_minutes     integer,
    is_kurang_jam            boolean     DEFAULT false,
    deficit_minutes          integer     DEFAULT 0,
    is_terlambat             boolean     DEFAULT false,
    keterlambatan_minutes    integer     DEFAULT 0,
    is_kompensasi            boolean     DEFAULT false,
    last_calculated_at       timestamptz,
    sa_type                  text,
    CONSTRAINT attendance_daily_pkey PRIMARY KEY (id),
    CONSTRAINT uq_attendance_daily_nik_tanggal UNIQUE (nik_nip, tanggal)
);

-- 3.3 special_attendance_requests (16 kolom) — PK: id (no default)
CREATE TABLE IF NOT EXISTS preskal_new.special_attendance_requests (
    id                      bigint      NOT NULL,
    requester_identity      text        NOT NULL,
    type                    text        NOT NULL,
    selected_date           date        NOT NULL,
    attendance_time         text        NOT NULL,
    keterangan              text,
    attachment_image_path   text,
    review_status           text        NOT NULL DEFAULT 'pending',
    reject_reason           text,
    reviewed_by             text,
    reviewed_at             timestamptz,
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now(),
    attachment_url          text,
    end_date                date,
    requester_name          text,
    CONSTRAINT special_attendance_requests_pkey PRIMARY KEY (id),
    CONSTRAINT uq_sar_requester_type_date UNIQUE (requester_identity, type, selected_date)
);

-- 3.4 announcements (8 kolom) — PK: id
CREATE TABLE IF NOT EXISTS preskal_new.announcements (
    id                    uuid        NOT NULL DEFAULT gen_random_uuid(),
    title                 text        NOT NULL,
    content               text        NOT NULL,
    is_active             boolean     DEFAULT true,
    priority              integer     DEFAULT 0,
    created_by_username   text,
    created_at            timestamptz DEFAULT now(),
    updated_at            timestamptz DEFAULT now(),
    CONSTRAINT announcements_pkey PRIMARY KEY (id)
);

-- 3.5 institution_settings (10 kolom) — PK: id
CREATE TABLE IF NOT EXISTS preskal_new.institution_settings (
    id                             integer     NOT NULL DEFAULT 1,
    instansi_name                  text        NOT NULL DEFAULT 'Balai Wilayah Sungai Kalimantan V',
    logo_url                       text,
    logo_storage_path              text,
    signer_name                    text        NOT NULL DEFAULT '',
    signer_role                    text        NOT NULL DEFAULT 'Kepala Bagian HRD',
    signer_signature_url           text,
    signer_signature_storage_path  text,
    updated_at                     timestamptz NOT NULL DEFAULT now(),
    updated_by_username            text,
    CONSTRAINT institution_settings_pkey PRIMARY KEY (id)
);

-- 3.6 admin_audit_log (14 kolom) — PK: id (nextval)
CREATE TABLE IF NOT EXISTS preskal_new.admin_audit_log (
    id              bigint      NOT NULL DEFAULT nextval('preskal_new.admin_audit_log_id_seq'::regclass),
    created_at      timestamptz NOT NULL DEFAULT now(),
    admin_username  text        NOT NULL,
    admin_nik       text        NOT NULL,
    operation       text        NOT NULL,
    target_table    text        NOT NULL,
    target_nik      text,
    target_date     date,
    old_value       jsonb,
    new_value       jsonb,
    success         boolean     NOT NULL DEFAULT true,
    error_message   text,
    request_params  jsonb,
    source          text        DEFAULT 'web_admin',
    CONSTRAINT admin_audit_log_pkey PRIMARY KEY (id)
);

-- 3.7 app_settings (3 kolom) — PK: key
CREATE TABLE IF NOT EXISTS preskal_new.app_settings (
    key         text        NOT NULL,
    value       jsonb       NOT NULL DEFAULT '{}'::jsonb,
    updated_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT app_settings_pkey PRIMARY KEY (key)
);

-- 3.8 attendance_queue (17 kolom) — PK: id
CREATE TABLE IF NOT EXISTS preskal_new.attendance_queue (
    id                  uuid        NOT NULL DEFAULT gen_random_uuid(),
    source              text        NOT NULL DEFAULT 'n8n_webhook',
    nama                text,
    nik_nip             text        NOT NULL,
    attendance_type     text        NOT NULL,
    lokasi              text,
    lat                 numeric,
    lng                 numeric,
    attendance_datetime timestamptz,
    attendance_date     date,
    attendance_time     time,
    payload             jsonb       NOT NULL DEFAULT '{}'::jsonb,
    status              text        NOT NULL DEFAULT 'queued',
    processed_at        timestamptz,
    failure_reason      text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT attendance_queue_pkey PRIMARY KEY (id)
);

-- 3.9 antrian (7 kolom) — PK: id (no default)
CREATE TABLE IF NOT EXISTS preskal_new.antrian (
    id              bigint      NOT NULL,
    nik_nip         text        NOT NULL,
    nama            text        NOT NULL,
    type            text        NOT NULL,
    tanggal         date        NOT NULL,
    attachment_url  text        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT timezone('Asia/Makassar'::text, now()),
    CONSTRAINT antrian_pkey PRIMARY KEY (id)
);

-- 3.10 user_work_locations (9 kolom) — PK: id, UNIQUE(username, location_name) [private -> preskal_new]
CREATE TABLE IF NOT EXISTS preskal_new.user_work_locations (
    id                  bigint          NOT NULL DEFAULT nextval('preskal_new.user_work_locations_id_seq'::regclass),
    username            text            NOT NULL,
    location_name       text            NOT NULL,
    work_lat            double precision NOT NULL,
    work_lng            double precision NOT NULL,
    work_radius_meters  double precision NOT NULL,
    is_active           boolean         NOT NULL DEFAULT true,
    created_at          timestamptz     NOT NULL DEFAULT now(),
    updated_at          timestamptz     NOT NULL DEFAULT now(),
    CONSTRAINT user_work_locations_pkey PRIMARY KEY (id),
    CONSTRAINT uq_user_work_locations_username_name UNIQUE (username, location_name)
);

-- 3.11 admin_location_radius_presets (9 kolom) — PK: id, UNIQUE(admin_username, preset_name) [private -> preskal_new]
CREATE TABLE IF NOT EXISTS preskal_new.admin_location_radius_presets (
    id                  bigint          NOT NULL DEFAULT nextval('preskal_new.admin_location_radius_presets_id_seq'::regclass),
    admin_username      text            NOT NULL,
    preset_name         text            NOT NULL,
    work_location       text            NOT NULL DEFAULT ''::text,
    work_lat            double precision NOT NULL,
    work_lng            double precision NOT NULL,
    work_radius_meters  double precision NOT NULL,
    created_at          timestamptz     NOT NULL DEFAULT now(),
    updated_at          timestamptz     NOT NULL DEFAULT now(),
    CONSTRAINT admin_location_radius_presets_pkey PRIMARY KEY (id),
    CONSTRAINT uq_alrp_admin_preset UNIQUE (admin_username, preset_name)
);

-- 3.12 admin_session_tokens (8 kolom) — PK: id, UNIQUE(token_hash) [private -> preskal_new]
CREATE TABLE IF NOT EXISTS preskal_new.admin_session_tokens (
    id               bigint      NOT NULL DEFAULT nextval('preskal_new.admin_session_tokens_id_seq'::regclass),
    admin_username   text        NOT NULL,
    token_hash       text        NOT NULL,
    created_at       timestamptz NOT NULL DEFAULT now(),
    expires_at       timestamptz NOT NULL,
    last_used_at     timestamptz,
    revoked_at       timestamptz,
    revoked_reason   text,
    CONSTRAINT admin_session_tokens_pkey PRIMARY KEY (id),
    CONSTRAINT uq_admin_session_tokens_token_hash UNIQUE (token_hash)
);

-- ------------------------------------------------------------
-- 4) TABLES — app_security (4 proteksi brute-force)
-- ------------------------------------------------------------

-- 4.1 login_attempts (7 kolom) — PK: id (no default)
CREATE TABLE IF NOT EXISTS preskal_new.login_attempts (
    id          bigint      NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    username    text,
    client_ip   inet,
    user_agent  text,
    success     boolean     NOT NULL DEFAULT false,
    reason      text,
    CONSTRAINT login_attempts_pkey PRIMARY KEY (id)
);

-- 4.2 rate_limit_state (5 kolom) — PK: subject
CREATE TABLE IF NOT EXISTS preskal_new.rate_limit_state (
    subject           text        NOT NULL,
    window_started_at timestamptz NOT NULL,
    request_count     integer     NOT NULL DEFAULT 0,
    blocked_until     timestamptz,
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT rate_limit_state_pkey PRIMARY KEY (subject)
);

-- 4.3 admin_ip_rules (6 kolom) — PK: id (no default)
CREATE TABLE IF NOT EXISTS preskal_new.admin_ip_rules (
    id          bigint      NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    cidr_block  cidr        NOT NULL,
    is_allow    boolean     NOT NULL DEFAULT true,
    note        text,
    active      boolean     NOT NULL DEFAULT true,
    CONSTRAINT admin_ip_rules_pkey PRIMARY KEY (id)
);

-- 4.4 admin_access_events (6 kolom) — PK: id (no default)
CREATE TABLE IF NOT EXISTS preskal_new.admin_access_events (
    id              bigint      NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    actor_identity  text,
    action          text        NOT NULL,
    route           text,
    metadata        jsonb       NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT admin_access_events_pkey PRIMARY KEY (id)
);

-- ------------------------------------------------------------
-- 5) TABLES — baru (adaptasi dari sql_dispensasi/07 & 08)
-- ------------------------------------------------------------

-- 5.1 laporan_kendala — ADAPTASI: wa_number NULLABLE + contact_info (form anonim, D12)
CREATE TABLE IF NOT EXISTS preskal_new.laporan_kendala (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    laporan_id      text        UNIQUE NOT NULL,
    wa_number       text,                            -- NULLABLE (D12): form anonim boleh tanpa WA
    contact_info    text        DEFAULT '',          -- BARU (D12): nama/email/HP dari form anonim
    sender_name     text        DEFAULT '',
    kategori        text        NOT NULL DEFAULT 'Error',  -- Error / Permasalahan / Saran / Lainnya
    uraian          text        NOT NULL DEFAULT '',
    media_url       text        DEFAULT '',
    status          text        NOT NULL DEFAULT 'pending', -- pending / in_progress / resolved / closed
    admin_notes     text        DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    resolved_at     timestamptz
);

COMMENT ON TABLE  preskal_new.laporan_kendala IS 'Laporan kendala aplikasi (Lapor Admin) dari Android form / web';
COMMENT ON COLUMN preskal_new.laporan_kendala.laporan_id IS 'Format: LK-YYYYMMDD-NNN';
COMMENT ON COLUMN preskal_new.laporan_kendala.kategori IS 'Kategori: Error, Permasalahan, Saran, Lainnya';
COMMENT ON COLUMN preskal_new.laporan_kendala.status IS 'Status: pending, in_progress, resolved, closed';

CREATE INDEX IF NOT EXISTS idx_laporan_wa_number   ON preskal_new.laporan_kendala(wa_number);
CREATE INDEX IF NOT EXISTS idx_laporan_status      ON preskal_new.laporan_kendala(status);
CREATE INDEX IF NOT EXISTS idx_laporan_kategori    ON preskal_new.laporan_kendala(kategori);
CREATE INDEX IF NOT EXISTS idx_laporan_created_at  ON preskal_new.laporan_kendala(created_at DESC);

-- Trigger updated_at (fungsi dibuat di schema preskal_new)
CREATE OR REPLACE FUNCTION preskal_new.update_updated_at_column()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_laporan_kendala_updated_at ON preskal_new.laporan_kendala;
CREATE TRIGGER trg_laporan_kendala_updated_at
    BEFORE UPDATE ON preskal_new.laporan_kendala
    FOR EACH ROW
    EXECUTE FUNCTION preskal_new.update_updated_at_column();

-- 5.2 conversation_logs — dari sql_dispensasi/08 (belum ada di production)
CREATE TABLE IF NOT EXISTS preskal_new.conversation_logs (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    wa_number       text        NOT NULL,
    sender_name     text        DEFAULT '',
    issue_category  text        NOT NULL,
    user_query      text        NOT NULL,
    bot_response    text        NOT NULL,
    escalated       boolean     DEFAULT false,
    session_date    date        DEFAULT CURRENT_DATE,
    created_at      timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE  preskal_new.conversation_logs IS 'Log percakapan helpdesk per user (bukan per-message)';
COMMENT ON COLUMN preskal_new.conversation_logs.issue_category IS 'Kategori: Koneksi, Login, GPS, Kamera, Absen, JamKerja, Profil, InfoApp';

CREATE INDEX IF NOT EXISTS idx_conversation_wa_number ON preskal_new.conversation_logs(wa_number);
CREATE INDEX IF NOT EXISTS idx_conversation_category ON preskal_new.conversation_logs(issue_category);
CREATE INDEX IF NOT EXISTS idx_conversation_date ON preskal_new.conversation_logs(session_date DESC);
CREATE INDEX IF NOT EXISTS idx_conversation_created ON preskal_new.conversation_logs(created_at DESC);
