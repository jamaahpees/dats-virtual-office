-- ============================================================
-- Setup admin_demo dengan password "admin123" + buat session
-- 
-- CARA PAKAI:
--   1. Copy-paste ke SQL Editor
--   2. Run
--   3. Catat admin_session_token dari output
-- ============================================================

-- 1. Update password admin_demo dengan bcrypt hash yang valid
update public.app_users
set password_hash = extensions.crypt('admin123', extensions.gen_salt('bf', 10))
where username = 'admin_demo';

-- 2. Hapus session lama
delete from public.admin_sessions where username = 'admin_demo';

-- 3. Buat session baru
insert into public.admin_sessions (
    username, admin_session_token, expires_at, created_at
) values (
    'admin_demo',
    'demo_session_token_' || encode(extensions.gen_random_bytes(16), 'hex'),
    now() + interval '24 hours',
    now()
)
returning admin_session_token;
