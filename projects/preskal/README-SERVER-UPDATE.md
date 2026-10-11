# PresKal Web - Panduan Memperbarui di Server

Panduan ini dipakai untuk **update deployment web production** di server setelah GitHub sudah terbarui.

> Fokus panduan ini adalah mode **production static build** dengan PM2 + `npm run serve`.
> **Jangan** jalankan `npm run dev` di server production.

## 1) Asumsi server

- Repo sudah ada di server, misalnya di: `/root/preskal-web-fix`
- Folder web ada di: `/root/preskal-web-fix/web`
- PM2 dipakai untuk menjalankan web
- Port web production: `22999`
- Reverse proxy (mis. Nginx) mengarah ke `127.0.0.1:22999`

Kalau path repo Anda berbeda, tinggal ganti path command di bawah.

---

## 2) Update source code dari GitHub

Dari root repo di server:

```bash
cd /root/preskal-web-fix
git fetch --all --prune
git checkout main
git pull --ff-only origin main
```

Verifikasi cepat commit terbaru:

```bash
git log -3 --oneline
```

---

## 3) Masuk ke folder web

```bash
cd /root/preskal-web-fix/web
```

---

## 4) Cek file `.env`

Pastikan `.env` production masih ada dan nilainya benar.

Contoh cek cepat:

```bash
ls -la .env
```

Kalau perlu edit:

```bash
nano .env
```

Minimal pastikan env penting ini benar:

- `VITE_N8N_ATTENDANCE_WEBHOOK_URL`
- `VITE_N8N_LOGIN_WEBHOOK_URL`
- `VITE_N8N_LOGIN_BASIC_AUTH_USERNAME`
- `VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD`
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_PUBLISHABLE_KEY`

---

## 5) Install dependency terbaru

```bash
npm install
```

---

## 6) Build production terbaru

```bash
npm run build
```

Build hasilnya akan masuk ke folder:

```text
/root/preskal-web-fix/web/dist
```

---

## 7) Jalankan / restart PM2 production

### Jika proses `preskal-web` sudah ada

```bash
pm2 restart preskal-web
```

### Jika proses belum ada atau ingin start ulang dengan path yang pasti

```bash
pm2 delete preskal-web
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
```

> Command di atas akan menjalankan `npx -y serve dist -l 22999 -s` sesuai `package.json`.

---

## 8) Verifikasi web sudah melayani build terbaru

### Cek proses PM2

```bash
pm2 list
pm2 describe preskal-web
```

### Cek log PM2

```bash
pm2 logs preskal-web --lines 30
```

### Cek HTTP lokal dari server

```bash
curl -I http://127.0.0.1:22999
```

Kalau sehat, biasanya akan balas `HTTP/1.1 200 OK`.

### Cek asset hash build yang sedang dilayani

```bash
curl -s http://127.0.0.1:22999/ | grep index-
```

Bandingkan hash asset ini dengan `web/dist/index.html` bila perlu.

---

## 9) Jika pakai Nginx reverse proxy

Contoh upstream yang benar:

```nginx
location / {
    proxy_pass http://127.0.0.1:22999;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Sesudah ubah config:

```bash
nginx -t
systemctl reload nginx
```

---

## 10) Jika update ini juga menyentuh SQL / Supabase

Kalau commit terbaru berisi perubahan migration SQL atau RPC Supabase, **update server web saja tidak cukup**.

Lakukan juga:

1. apply SQL/migration di Supabase
2. reload schema cache PostgREST

Command reload schema:

```sql
NOTIFY pgrst, 'reload schema';
```

> Ini penting terutama kalau update terbaru menambah atau memperbaiki function RPC.

---

## 11) Migrasi ke Schema preskal_new

Sejak Agustus 2026, web admin menu sudah dimigrasikan dari schema `public` ke `preskal_new` agar integrasi database sama dengan aplikasi Android. Migrasi ini mencakup rename RPC, penambahan 3 fungsi baru, dan perbaikan 2 bug pre-existing.

### Kenapa migrasi ini perlu?

- Schema `public` = database lama (tidak disentuh lagi)
- Schema `preskal_new` = database aktif yang dipakai Android
- Web harus pakai fungsi yang sama (`pn_*` prefix) agar konsisten dengan Android

### Langkah SQL yang wajib dijalankan

Jika update kode mencakup migrasi preskal_new, jalankan SQL berikut di Supabase SQL Editor:

#### 1. Tiga fungsi baru untuk web (date range support)

```sql
-- Migration: preskal_new_web_date_range_functions
-- Fungsi:
--   - pn_admin_preview_users(text, date, date, text, boolean)
--   - pn_admin_cleaner_preview_range(text, date, date, text)
--   - pn_admin_cleaner_execute_range(text, date, date, text)
```

Cari file migration ini di folder `supabase/migrations/` dan jalankan isinya.

#### 2. Dua bug fix pre-existing

```sql
-- Migration: fix_pn_admin_upsert_location_radius_preset_ambiguity
-- Migration: fix_pn_admin_upsert_user_work_location_constraint_name
```

Kedua bug ini ada di `preskal_new` sejak awal, bukan regresi dari migrasi web.

#### 3. Reload schema cache PostgREST

Setelah semua SQL dijalankan, wajib reload schema:

```sql
NOTIFY pgrst, 'reload schema';
```

### Fungsi DB baru yang ditambahkan

| Fungsi | Keterangan |
|--------|------------|
| `pn_admin_preview_users` | Preview dampak operasi bulk pada user dalam rentang tanggal |
| `pn_admin_cleaner_preview_range` | Preview data attendance yang akan dibersihkan (date range) |
| `pn_admin_cleaner_execute_range` | Eksekusi pembersihan attendance (date range) |

Ketiga fungsi ini tidak menimpa fungsi Android yang sudah ada (suffix `_range` dipakai untuk membedakan signature).

### Bug pre-existing yang diperbaiki

1. **`pn_admin_upsert_location_radius_preset`**: error `42702 column "preset_name" is ambiguous` diperbaiki dengan constraint eksplisit.
2. **`pn_admin_upsert_user_work_location`**: referensi constraint salah nama diperbaiki.

### Rename RPC web (public → preskal_new)

Semua RPC web admin direname dari `admin_*_by_session` ke `pn_admin_*`. Header `Content-Profile: preskal_new` wajib ada di semua request RPC.

Contoh rename:
- `admin_list_users_by_session` → `pn_admin_list_users`
- `admin_create_user_by_session` → `pn_admin_create_user`
- `admin_cleaner_preview_v1` → `pn_admin_cleaner_preview_range`
- `app_create_admin_session` → `pn_admin_create_session`
- `get_institution_settings` → `pn_get_institution_settings`

Daftar lengkap ada di `.omo/notepads/web-admin-menu-migration-preskal-new/learnings.md`.

### Kompatibilitas dengan Android

Fungsi Android **tidak ditimpa**:
- `pn_admin_cleaner_preview(text, integer)` tetap ada.
- `pn_admin_cleaner_execute(text, integer, boolean)` tetap ada.

Versi web pakai suffix `_range` dan signature berbeda (date range vs integer offset).

---

## 12) Hard refresh browser setelah update

Karena web memakai asset hash build, sesudah deploy sebaiknya:

- buka ulang tab browser, atau
- hard refresh (`Ctrl+Shift+R` / `Cmd+Shift+R`), atau
- gunakan mode incognito untuk cek versi terbaru

---

## 13) Alur singkat paling aman

Kalau ingin versi singkat, ini urutan yang paling aman:

```bash
cd /root/preskal-web-fix
git fetch --all --prune
git checkout main
git pull --ff-only origin main
cd /root/preskal-web-fix/web
npm install
npm run build
pm2 restart preskal-web
pm2 save
curl -I http://127.0.0.1:22999
pm2 logs preskal-web --lines 20
```

---

## 14) Troubleshooting

### A. Masih tampil versi lama

Penyebab paling sering:

- server belum `git pull`
- belum `npm run build`
- PM2 masih menjalankan proses lama
- browser cache belum refresh

Checklist cepat:

```bash
git log -1 --oneline
curl -s http://127.0.0.1:22999/ | grep index-
pm2 describe preskal-web
```

### B. Salah mode: `npm run dev`

Kalau production dijalankan dengan `npm run dev`, bisa muncul error host Vite / behavior dev server.

Solusinya: gunakan build + serve:

```bash
npm run build
pm2 delete preskal-web
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
```

### C. Build gagal

Jalankan manual untuk melihat error detail:

```bash
npm run typecheck
npm run build
```

Kalau perlu verifikasi suite:

```bash
npm test
```

### D. RPC / login masih error padahal web sudah update

Berarti masalahnya kemungkinan di backend/Supabase, bukan di static web bundle.

Cek:

- migration SQL sudah diterapkan atau belum
- function RPC ada atau belum
- schema cache PostgREST sudah di-reload atau belum

---

## 15) File terkait

- `web/package.json`
- `web/README.md`
- `web/README-INSTALLER.md`
- `web/install-preskal-web.sh`

Kalau ingin, panduan ini bisa dipakai sebagai SOP update rutin operator server.
