-- ============================================================
-- 09_backfill_requester_name.sql
-- Mengisi requester_name KOSONG di special_attendance_requests
-- dari app_users.full_name (untuk tampilan 'Nama (NIK)').
--
-- AMAN UNTUK PRODUKSI (web + Android/Flutter lama):
-- 1. HANYA mengisi baris yang requester_name-nya NULL/blank.
-- 2. TIDAK PERNAH menimpa requester_name yang sudah terisi.
-- 3. Tidak mengubah skema tabel / RPC / row shape.
-- 4. Idempotent: dijalankan ulang = 0 baris berubah.
--
-- CARA PAKAI: Supabase Dashboard -> SQL Editor -> paste -> RUN.
-- Bisa preview dulu (jalankan bagian 1 saja), lalu bagian 2-3.
-- ============================================================

-- 1) COUNT SEBELUM (jalankan dulu, catat hasilnya)
SELECT count(*) AS empty_before
FROM public.special_attendance_requests
WHERE requester_name IS NULL OR btrim(requester_name) = '';

-- 2) BACKFILL (UPDATE utama — idempotent, guarded)
UPDATE public.special_attendance_requests sar
SET requester_name = COALESCE(NULLIF(au.full_name, ''), sar.requester_identity)
FROM public.app_users au
WHERE (au.username = sar.requester_identity OR au.nik_nip = sar.requester_identity)
  AND (sar.requester_name IS NULL OR btrim(sar.requester_name) = '')
  AND NOT EXISTS (
    SELECT 1 FROM public.app_users au2
    WHERE au2.username = sar.requester_identity AND au2.username <> au.username
  );

-- 3) VERIFIKASI SESUDAH
SELECT count(*) AS empty_after
FROM public.special_attendance_requests
WHERE requester_name IS NULL OR btrim(requester_name) = '';

-- Sampel hasil (harus nama asli, bukan NIK):
SELECT requester_identity, requester_name
FROM public.special_attendance_requests
WHERE btrim(requester_name) <> ''
ORDER BY created_at DESC
LIMIT 5;

-- 4) UJI IDEMPOTENSI: jalankan bagian 2 SEKALI LAGI,
--    output UPDATE harus "0 rows affected".
