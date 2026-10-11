-- ============================================================
-- MIGRATION: Hermes - Laporan Kendala Table
-- Tanggal: 21 Juli 2026
-- Deskripsi: Membuat tabel untuk menyimpan laporan kendala
--            dari pengguna yang dikirim melalui Hermes WhatsApp Bot
--
-- CARA PAKAI:
--   1. Buka Supabase Dashboard → SQL Editor
--   2. Copy-paste SELURUH isi file ini
--   3. Run
--   4. Pastikan tidak ada error merah
-- ============================================================

-- ╔════════════════════════════════════════════════════════════╗
-- ║  0) DROP existing objects (clean slate)                    ║
-- ╚════════════════════════════════════════════════════════════╝
DROP TABLE IF EXISTS public.laporan_kendala CASCADE;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  1) CREATE TABLE laporan_kendala                           ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE TABLE public.laporan_kendala (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    laporan_id      text        UNIQUE NOT NULL,          -- LK-20260721-001 (auto-generated)
    wa_number       text        NOT NULL,                  -- Nomor WhatsApp pengirim
    sender_name     text        DEFAULT '',                -- Nama kontak WhatsApp
    kategori        text        NOT NULL DEFAULT 'Error',  -- Error / Permasalahan / Saran / Lainnya
    uraian          text        NOT NULL DEFAULT '',       -- Deskripsi kendala
    media_url       text        DEFAULT '',               -- URL foto/screenshot (jika ada)
    status          text        NOT NULL DEFAULT 'pending',-- pending / in_progress / resolved / closed
    admin_notes     text        DEFAULT '',                -- Catatan admin (jika ada)
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    resolved_at     timestamptz                           -- Waktu selesai (nullable)
);

COMMENT ON TABLE  public.laporan_kendala IS 'Laporan kendala aplikasi dari Hermes WhatsApp Bot';
COMMENT ON COLUMN public.laporan_kendala.laporan_id IS 'Format: LK-YYYYMMDD-NNN';
COMMENT ON COLUMN public.laporan_kendala.wa_number IS 'Nomor WhatsApp pengirim tanpa + atau spasi';
COMMENT ON COLUMN public.laporan_kendala.kategori IS 'Kategori: Error, Permasalahan, Saran, Lainnya';
COMMENT ON COLUMN public.laporan_kendala.status IS 'Status: pending, in_progress, resolved, closed';

-- ╔════════════════════════════════════════════════════════════╗
-- ║  2) INDEXES                                                 ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE INDEX idx_laporan_wa_number   ON public.laporan_kendala(wa_number);
CREATE INDEX idx_laporan_status      ON public.laporan_kendala(status);
CREATE INDEX idx_laporan_kategori    ON public.laporan_kendala(kategori);
CREATE INDEX idx_laporan_created_at  ON public.laporan_kendala(created_at DESC);

-- ╔════════════════════════════════════════════════════════════╗
-- ║  3) AUTO-INCREMENT laporan_id via SEQUENCE                  ║
-- ╚════════════════════════════════════════════════════════════╝
-- Format: LK-YYYYMMDD-NNN
-- Reset setiap hari

CREATE SEQUENCE IF NOT EXISTS public.seq_laporan_daily
    INCREMENT 1
    MINVALUE 1
    MAXVALUE 999
    START 1
    CYCLE;

CREATE OR REPLACE FUNCTION public.generate_laporan_id()
RETURNS text
LANGUAGE sql
STABLE
AS $$
    SELECT 'LK-' || to_char(now(), 'YYYYMMDD') || '-' || lpad(
        COALESCE(
            (SELECT laporan_id::text FROM public.laporan_kendala
             WHERE laporan_id LIKE 'LK-' || to_char(now(), 'YYYYMMDD') || '-%'
             ORDER BY laporan_id DESC LIMIT 1),
            'LK-' || to_char(now(), 'YYYYMMDD') || '-000'
        ) 
    , 3, '0');
$$;

-- Fungsi yang benar untuk generate ID auto-increment per hari
CREATE OR REPLACE FUNCTION public.next_laporan_id()
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    today_prefix text := 'LK-' || to_char(now(), 'YYYYMMDD') || '-';
    last_seq_val integer;
    new_id text;
BEGIN
    -- Ambil nomor urut terakhir untuk hari ini
    SELECT COALESCE(
        MAX(SPLIT_PART(laporan_id, '-', 3)::integer), 0
    ) INTO last_seq_val
    FROM public.laporan_kendala
    WHERE laporan_id LIKE today_prefix || '%';

    new_id := today_prefix || lpad((last_seq_val + 1)::text, 3, '0');
    RETURN new_id;
END;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  4) AUTO-UPDATE updated_at                                  ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE OR REPLACE FUNCTION public.update_updated_at_column()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_laporan_kendala_updated_at
    BEFORE UPDATE ON public.laporan_kendala
    FOR EACH ROW
    EXECUTE FUNCTION public.update_updated_at_column();

-- ╔════════════════════════════════════════════════════════════╗
-- ║  5) ROW LEVEL SECURITY                                       ║
-- ╚════════════════════════════════════════════════════════════╝
ALTER TABLE public.laporan_kendala ENABLE ROW LEVEL SECURITY;

-- Hapus policy lama jika ada
DROP POLICY IF EXISTS "Hermes bot insert" ON public.laporan_kendala;
DROP POLICY IF EXISTS "Admin read all" ON public.laporan_kendala;
DROP POLICY IF EXISTS "Admin update" ON public.laporan_kendala;

-- Hermes bot (service role) bisa insert
CREATE POLICY "Hermes bot insert" ON public.laporan_kendala
    FOR INSERT
    WITH CHECK (true);

-- Admin bisa SELECT
CREATE POLICY "Admin read all" ON public.laporan_kendala
    FOR SELECT
    USING (
        EXISTS (
            SELECT 1 FROM public.app_users
            WHERE username = COALESCE(auth.jwt() ->> 'sub', '')
              AND role = 'admin'
        )
    );

-- Admin bisa UPDATE status
CREATE POLICY "Admin update" ON public.laporan_kendala
    FOR UPDATE
    USING (
        EXISTS (
            SELECT 1 FROM public.app_users
            WHERE username = COALESCE(auth.jwt() ->> 'sub', '')
              AND role = 'admin'
        )
    );

-- ╔════════════════════════════════════════════════════════════╗
-- ║  6) RPC: get_laporan_summary (admin)                       ║
-- ╚════════════════════════════════════════════════════════════╝
-- Dipanggil saat admin bertanya "laporan preskal"
CREATE OR REPLACE FUNCTION public.get_laporan_summary(
    p_days integer DEFAULT 7
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_result jsonb;
BEGIN
    SELECT jsonb_build_object(
        'total', COUNT(*),
        'pending', COUNT(*) FILTER (WHERE status = 'pending'),
        'in_progress', COUNT(*) FILTER (WHERE status = 'in_progress'),
        'resolved', COUNT(*) FILTER (WHERE status = 'resolved'),
        'closed', COUNT(*) FILTER (WHERE status = 'closed'),
        'kategori', (
            SELECT jsonb_agg(jsonb_build_object('kategori', k, 'count', c))
            FROM (
                SELECT kategori AS k, COUNT(*) AS c
                FROM public.laporan_kendala
                WHERE created_at >= now() - (p_days || ' days')::interval
                GROUP BY kategori
                ORDER BY c DESC
            ) sub
        )
    ) INTO v_result
    FROM public.laporan_kendala
    WHERE created_at >= now() - (p_days || ' days')::interval;

    RETURN COALESCE(v_result, '{}'::jsonb);
END;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  7) RPC: insert_laporan (dipanggil Hermes bot)             ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE OR REPLACE FUNCTION public.insert_laporan(
    p_wa_number text,
    p_sender_name text DEFAULT '',
    p_kategori text DEFAULT 'Error',
    p_uraian text DEFAULT '',
    p_media_url text DEFAULT ''
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_laporan_id text;
    v_result jsonb;
BEGIN
    -- Validasi
    IF p_wa_number = '' THEN
        RAISE EXCEPTION 'wa_number wajib diisi' USING errcode = 'P0001';
    END IF;
    IF p_uraian = '' THEN
        RAISE EXCEPTION 'uraian kendala wajib diisi' USING errcode = 'P0001';
    END IF;

    -- Generate laporan_id
    v_laporan_id := public.next_laporan_id();

    -- Insert
    INSERT INTO public.laporan_kendala (
        laporan_id, wa_number, sender_name, kategori, uraian, media_url
    ) VALUES (
        v_laporan_id, p_wa_number, p_sender_name, p_kategori, p_uraian, p_media_url
    );

    -- Return
    SELECT jsonb_build_object(
        'laporan_id', v_laporan_id,
        'status', 'pending',
        'created_at', now()
    ) INTO v_result;

    RETURN v_result;
END;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  8) VERIFIKASI                                               ║
-- ╚════════════════════════════════════════════════════════════╝
-- Jalankan query berikut untuk verifikasi:
-- SELECT * FROM public.laporan_kendala LIMIT 5;
-- SELECT public.next_laporan_id();
-- SELECT public.get_laporan_summary(7);
