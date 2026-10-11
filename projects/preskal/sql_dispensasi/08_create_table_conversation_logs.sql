-- ============================================================
-- MIGRATION: Conversation Logs Table
-- Tanggal: 21 Juli 2026
-- Deskripsi: Menyimpan summary percakapan helpdesk per user
--            untuk efisiensi database (tidak per-message)
-- ============================================================

-- ╔════════════════════════════════════════════════════════════╗
-- ║  1) CREATE TABLE conversation_logs                         ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE TABLE IF NOT EXISTS public.conversation_logs (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    wa_number       text        NOT NULL,
    sender_name     text        DEFAULT '',
    issue_category  text        NOT NULL,          -- Koneksi, Login, GPS, Kamera, dll
    user_query      text        NOT NULL,          -- Pesan asli user
    bot_response    text        NOT NULL,          -- Summary response bot
    escalated       boolean     DEFAULT false,     -- Apakah di-eskalasi ke admin
    session_date    date        DEFAULT CURRENT_DATE,
    created_at      timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE  public.conversation_logs IS 'Log percakapan helpdesk per user (bukan per-message)';
COMMENT ON COLUMN public.conversation_logs.issue_category IS 'Kategori: Koneksi, Login, GPS, Kamera, Absen, JamKerja, Profil, InfoApp';
COMMENT ON COLUMN public.conversation_logs.user_query IS 'Pesan asli dari user';
COMMENT ON COLUMN public.conversation_logs.bot_response IS 'Type response yang diberikan (bukan full text)';

-- ╔════════════════════════════════════════════════════════════╗
-- ║  2) INDEXES                                                 ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE INDEX idx_conversation_wa_number ON public.conversation_logs(wa_number);
CREATE INDEX idx_conversation_category ON public.conversation_logs(issue_category);
CREATE INDEX idx_conversation_date ON public.conversation_logs(session_date DESC);
CREATE INDEX idx_conversation_created ON public.conversation_logs(created_at DESC);

-- ╔════════════════════════════════════════════════════════════╗
-- ║  3) RLS POLICY                                              ║
-- ╚════════════════════════════════════════════════════════════╝
ALTER TABLE public.conversation_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Hermes bot insert conversation" ON public.conversation_logs;
DROP POLICY IF EXISTS "Admin read conversations" ON public.conversation_logs;

CREATE POLICY "Hermes bot insert conversation" ON public.conversation_logs
    FOR INSERT
    WITH CHECK (true);

CREATE POLICY "Admin read conversations" ON public.conversation_logs
    FOR SELECT
    USING (
        EXISTS (
            SELECT 1 FROM public.app_users
            WHERE username = COALESCE(auth.jwt() ->> 'sub', '')
              AND role = 'admin'
        )
    );

-- ╔════════════════════════════════════════════════════════════╗
-- ║  4) RPC: get_conversation_stats (admin)                    ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE OR REPLACE FUNCTION public.get_conversation_stats(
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
        'escalated', COUNT(*) FILTER (WHERE escalated = true),
        'categories', (
            SELECT jsonb_agg(jsonb_build_object('category', c, 'count', cnt))
            FROM (
                SELECT issue_category AS c, COUNT(*) AS cnt
                FROM public.conversation_logs
                WHERE created_at >= now() - (p_days || ' days')::interval
                GROUP BY issue_category
                ORDER BY cnt DESC
            ) sub
        )
    ) INTO v_result
    FROM public.conversation_logs
    WHERE created_at >= now() - (p_days || ' days')::interval;

    RETURN COALESCE(v_result, '{}'::jsonb);
END;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  5) RPC: insert_conversation_log                           ║
-- ╚════════════════════════════════════════════════════════════╝
CREATE OR REPLACE FUNCTION public.insert_conversation_log(
    p_wa_number text,
    p_sender_name text DEFAULT '',
    p_issue_category text DEFAULT 'Lainnya',
    p_user_query text DEFAULT '',
    p_bot_response text DEFAULT '',
    p_escalated boolean DEFAULT false
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_id uuid;
BEGIN
    INSERT INTO public.conversation_logs (
        wa_number, sender_name, issue_category, user_query, bot_response, escalated
    ) VALUES (
        p_wa_number, p_sender_name, p_issue_category, p_user_query, p_bot_response, p_escalated
    )
    RETURNING id INTO v_id;

    RETURN v_id;
END;
$$;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  6) VERIFIKASI                                              ║
-- ╚════════════════════════════════════════════════════════════╝
-- Test query:
-- SELECT * FROM public.conversation_logs LIMIT 5;
-- SELECT public.get_conversation_stats(7);
