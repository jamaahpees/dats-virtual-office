-- ============================================================
-- DUMMY TEST DATA untuk Dispensasi & Fix Data
--
-- CARA PAKAI (DI DATABASE DEMO/DUMMY):
--   1. PASTIKAN dulu 01_all_rpcs.sql sudah dijalankan
--   2. Copy-paste file ini
--   3. Run
--   4. Pastikan tidak ada error
-- ============================================================

-- ╔════════════════════════════════════════════════════════════╗
-- ║  1) HAPUS data dummy sebelumnya (jika ada)                 ║
-- ╚════════════════════════════════════════════════════════════╝
-- Hanya jalankan jika ingin reset:
-- delete from public.attendance_daily where dispensation_applied_by = 'admin_demo';
-- delete from public.app_users where username like 'dummy_%';

-- ╔════════════════════════════════════════════════════════════╗
-- ║  2) Buat dummy admin & pegawai (5 user)                    ║
-- ╚════════════════════════════════════════════════════════════╝
-- Admin dummy
insert into public.app_users (
    username, full_name, role, password_hash,
    nik_nip, jabatan, status_pegawai, employee_type,
    identity_type, is_active, work_location,
    work_lat, work_lng, work_radius_meters, snvt
) values
    ('admin_demo', 'Admin Demo', 'admin',
     '$2a$10$dummy_hash_for_demo_not_secure',
     '0000000000000000', 'Admin Sistem', 'ASN', 'ASN',
     'NIP', true, 'Kantor Pusat',
     -8.409518, 115.188699, 500, 'BWS Kalimantan V')
on conflict (username) do nothing;

-- 5 pegawai dummy
insert into public.app_users (
    username, full_name, role, password_hash,
    nik_nip, jabatan, status_pegawai, employee_type,
    identity_type, is_active, work_location,
    work_lat, work_lng, work_radius_meters, snvt
) values
    ('dummy_001', 'Ahmad Fauzi', 'user',
     '$2a$10$dummy_hash_for_demo_not_secure',
     '3500000000000001', 'Staf Teknis', 'ASN', 'ASN',
     'NIP', true, 'Kantor Pusat',
     -8.409518, 115.188699, 500, 'BWS Kalimantan V'),
    ('dummy_002', 'Siti Nurhaliza', 'user',
     '$2a$10$dummy_hash_for_demo_not_secure',
     '3500000000000002', 'Staf Administrasi', 'ASN', 'ASN',
     'NIP', true, 'Kantor Pusat',
     -8.409518, 115.188699, 500, 'BWS Kalimantan V'),
    ('dummy_003', 'Budi Santoso', 'user',
     '$2a$10$dummy_hash_for_demo_not_secure',
     '3500000000000003', 'Staf Keuangan', 'Non ASN', 'Non ASN',
     'NIK', true, 'Gudang',
     -8.415000, 115.190000, 300, 'BWS Kalimantan V'),
    ('dummy_004', 'Dewi Lestari', 'user',
     '$2a$10$dummy_hash_for_demo_not_secure',
     '3500000000000004', 'Staf HRD', 'ASN', 'ASN',
     'NIP', true, 'Kantor Pusat',
     -8.409518, 115.188699, 500, 'BWS Kalimantan V'),
    ('dummy_005', 'Rudi Hartono', 'user',
     '$2a$10$dummy_hash_for_demo_not_secure',
     '3500000000000005', 'Staf Lapangan', 'Non ASN', 'Non ASN',
     'NIK', true, 'Lapangan',
     -8.420000, 115.195000, 200, 'BWS Kalimantan V')
on conflict (username) do nothing;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  3) Buat dummy attendance_daily (3 hari terakhir)           ║
-- ║  - dummy_001 & dummy_002: data lengkap                      ║
-- ║  - dummy_003: jam_pulang null (butuh fix)                   ║
-- ║  - dummy_004: jam_masuk null (butuh fix)                    ║
-- ║  - dummy_005: tidak ada data (testing dispensasi)           ║
-- ╚════════════════════════════════════════════════════════════╝
insert into public.attendance_daily (
    nik_nip, tanggal, nama, jam_masuk, jam_pulang,
    jam_mon1, jam_mon2, jam_mon3, jam_mon4,
    type_terakhir, lokasi_terakhir
)
select
    '3500000000000001', d::date, 'Ahmad Fauzi',
    '07:30:00'::time, '16:00:00'::time,
    '07:30:00'::time, '10:00:00'::time,
    '13:00:00'::time, '15:30:00'::time,
    'masuk', 'Kantor Pusat'
from generate_series(current_date - 3, current_date - 1, '1 day'::interval) d
on conflict (nik_nip, tanggal) do nothing;

insert into public.attendance_daily (
    nik_nip, tanggal, nama, jam_masuk, jam_pulang,
    jam_mon1, jam_mon2, jam_mon3, jam_mon4,
    type_terakhir, lokasi_terakhir
)
select
    '3500000000000002', d::date, 'Siti Nurhaliza',
    '08:00:00'::time, '16:30:00'::time,
    '08:00:00'::time, '10:30:00'::time,
    '13:00:00'::time, '16:00:00'::time,
    'masuk', 'Kantor Pusat'
from generate_series(current_date - 3, current_date - 1, '1 day'::interval) d
on conflict (nik_nip, tanggal) do nothing;

-- dummy_003: jam_pulang null (butuh Fix Data)
insert into public.attendance_daily (
    nik_nip, tanggal, nama, jam_masuk, jam_pulang,
    jam_mon1, jam_mon2, jam_mon3, jam_mon4,
    type_terakhir, lokasi_terakhir
)
select
    '3500000000000003', d::date, 'Budi Santoso',
    '07:45:00'::time, null,
    '07:45:00'::time, '10:15:00'::time,
    '13:00:00'::time, '15:15:00'::time,
    'masuk', 'Gudang'
from generate_series(current_date - 3, current_date - 1, '1 day'::interval) d
on conflict (nik_nip, tanggal) do nothing;

-- dummy_004: jam_masuk null, jam_pulang null (butuh Fix Data)
insert into public.attendance_daily (
    nik_nip, tanggal, nama, jam_masuk, jam_pulang,
    jam_mon1, jam_mon2, jam_mon3, jam_mon4,
    type_terakhir, lokasi_terakhir
)
select
    '3500000000000004', d::date, 'Dewi Lestari',
    null, null,
    '08:15:00'::time, '10:30:00'::time,
    '13:15:00'::time, '15:45:00'::time,
    'monitoring', 'Kantor Pusat'
from generate_series(current_date - 3, current_date - 1, '1 day'::interval) d
on conflict (nik_nip, tanggal) do nothing;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  4) Buat 1 izin approved untuk dummy_002 (test cleaner)    ║
-- ╚════════════════════════════════════════════════════════════╝
insert into public.special_attendance_requests (
    requester_identity, requester_name, type,
    selected_date, end_date, attendance_time, keterangan,
    review_status, reviewed_by, reviewed_at,
    created_at
) values (
    '3500000000000002', 'Siti Nurhaliza', 'izin',
    current_date - 1, current_date - 1, '08:00',
    'Izin demo test',
    'approved', 'admin_demo', now(), now()
) on conflict (requester_identity, type, selected_date)
do nothing;

-- ╔════════════════════════════════════════════════════════════╗
-- ║  5) VERIFICATION                                           ║
-- ╚════════════════════════════════════════════════════════════╝
-- SELECT count(*) as total_users FROM public.app_users WHERE username LIKE 'dummy_%';
-- SELECT count(*) as total_attendance FROM public.attendance_daily WHERE nik_nip LIKE '3500000000%';
-- SELECT * FROM public.special_attendance_requests WHERE requester_identity LIKE '3500000000%';
--
-- ============================================================
-- DONE. Data dummy siap. Lanjut testing menu di web.
-- ============================================================
