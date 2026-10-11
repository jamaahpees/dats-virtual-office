-- =============================================================
-- FILE: 04_add_sa_type_column.sql
-- DESC: Tambah kolom sa_type ke attendance_daily
--       (diperlukan oleh RPC admin_set_attendance_sa)
-- =============================================================

-- 1. Tambah kolom sa_type (jika belum ada)
alter table public.attendance_daily
add column if not exists sa_type text;

comment on column public.attendance_daily.sa_type is 'Izin/Sakit/Cuti yang ditetapkan admin (Perbaikan Detail)';

-- 2. Verifikasi
select column_name, data_type, is_nullable
from information_schema.columns
where table_schema = 'public'
  and table_name = 'attendance_daily'
  and column_name = 'sa_type';
