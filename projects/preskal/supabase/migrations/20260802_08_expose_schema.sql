-- ============================================================
-- MIGRATION 08: Expose preskal_new schema to PostgREST
-- Project : cxlraxlfebxtptiswook (Supabase)
-- Tanggal : 2026-08-02
-- Deskripsi: Make preskal_new schema accessible via REST API by
--   adding it to PostgREST db_schemas configuration.
-- ============================================================

-- 1) Add preskal_new to PostgREST db_schemas (alongside public)
ALTER ROLE authenticator SET pgrst.db_schemas = 'public, preskal_new';

-- 2) Grant schema usage to anon and authenticated roles
GRANT USAGE ON SCHEMA preskal_new TO anon, authenticated;

-- 3) Notify PostgREST to reload schema cache
NOTIFY pgrst, 'reload schema';
