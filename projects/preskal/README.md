# PresKal Web — Aplikasi Absensi Pegawai BWS Kalimantan V

Versi web dari aplikasi absensi PresKal. Bisa dibuka di browser HP (mobile-first) maupun desktop. Menggunakan kamera depan untuk selfie absensi dan GPS browser untuk lokasi otomatis, mengikuti alur yang sama dengan aplikasi Android.

---

## Daftar Isi

1. [Prasyarat](#1-prasyarat)
2. [Cara Install Cepat (Server Linux)](#2-cara-install-cepat-server-linux)
3. [Konfigurasi `.env`](#3-konfigurasi-env)
4. [Build & Jalankan di Production](#4-build--jalankan-di-production)
5. [Update dari GitHub](#5-update-dari-github)
6. [Menjalankan Secara Lokal (Dev)](#6-menjalankan-secara-lokal-dev)
7. [Troubleshooting](#7-troubleshooting)
8. [Catatan Keamanan](#8-catatan-keamanan)

---

## 1. Prasyarat

Pastikan sudah terpasang di server:

```bash
git --version    # minimal 2.x
node --version   # minimal 18.x
npm --version    # minimal 9.x
pm2 --version    # untuk menjalankan di background
```

Kalau PM2 belum ada:

```bash
npm install -g pm2
```

---

## 2. Cara Install Cepat (Server Linux)

### Langkah 1 — Clone repo

```bash
cd /root
git clone https://github.com/bokirbeling/preskal-web-fix.git
cd preskal-web-fix/web
```

### Langkah 2 — Buat file `.env`

```bash
cp .env.example .env
nano .env
```

Isi semua nilai wajib (lihat bagian [Konfigurasi `.env`](#3-konfigurasi-env)).

### Langkah 3 — Install dependensi

```bash
npm install
```

### Langkah 4 — Build production

```bash
npm run build
```

### Langkah 5 — Jalankan dengan PM2

```bash
pm2 delete preskal-web 2>/dev/null || true
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
pm2 startup   # agar otomatis start saat server reboot
```

### Langkah 6 — Verifikasi

```bash
pm2 list
pm2 logs preskal-web --lines 20
curl -I http://127.0.0.1:22999
```

Kalau `curl` balas `200 OK`, aplikasi sudah berjalan.

### Langkah 7 — Setup Nginx (opsional tapi disarankan)

```nginx
server {
    listen 80;
    server_name preskal.hanzserver.online;

    location / {
        proxy_pass http://127.0.0.1:22999;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_cache_bypass $http_upgrade;
    }
}
```

Reload Nginx:

```bash
nginx -t && systemctl reload nginx
```

---

## 3. Konfigurasi `.env`

Salin dari contoh:

```bash
cp web/.env.example web/.env
```

### Nilai Wajib (harus diisi)

| Variabel | Keterangan |
|---|---|
| `VITE_N8N_ATTENDANCE_WEBHOOK_URL` | URL webhook n8n untuk upload absensi |
| `VITE_N8N_LOGIN_WEBHOOK_URL` | URL webhook n8n untuk login |
| `VITE_N8N_LOGIN_BASIC_AUTH_USERNAME` | Username Basic Auth webhook login |
| `VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD` | Password Basic Auth webhook login |
| `VITE_SUPABASE_URL` | URL project Supabase, contoh: `https://xxx.supabase.co` |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | Anon/publishable key Supabase |

### Nilai Opsional

| Variabel | Keterangan |
|---|---|
| `VITE_N8N_ATTENDANCE_BASIC_AUTH_USERNAME` | Override Basic Auth khusus untuk attendance webhook (jika berbeda dari login) |
| `VITE_N8N_ATTENDANCE_BASIC_AUTH_PASSWORD` | Override password Basic Auth attendance |
| `VITE_TURNSTILE_SITE_KEY` | Aktifkan Cloudflare Turnstile untuk CAPTCHA login (opsional) |
| `VITE_N8N_RECOVERY_REQUEST_WEBHOOK_URL` | Endpoint backend untuk kirim kode pemulihan password |
| `VITE_N8N_RECOVERY_VERIFY_WEBHOOK_URL` | Endpoint backend untuk verifikasi kode pemulihan |

> **Catatan:** Jika attendance webhook memakai Basic Auth yang sama dengan login, dua variabel attendance opsional boleh dikosongkan — aplikasi akan memakai kredensial login sebagai fallback.

> **Jangan pernah commit file `.env` ke GitHub.**

### Contoh `.env` minimal

```env
VITE_N8N_ATTENDANCE_WEBHOOK_URL=https://n8n.example.com/webhook/preskalv-attendance
VITE_N8N_LOGIN_WEBHOOK_URL=https://n8n.example.com/webhook/auth-login
VITE_N8N_LOGIN_BASIC_AUTH_USERNAME=admin
VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD=password123
VITE_SUPABASE_URL=https://abcdefg.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=eyJhbGciOi...
```

---

## 4. Build & Jalankan di Production

**Wajib pakai mode ini di server. Jangan pakai `npm run dev` di production.**

```bash
# Build
cd /root/preskal-web-fix/web
npm run build

# Jalankan
pm2 restart preskal-web
# atau jika belum ada:
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
```

Aplikasi akan melayani file statis dari folder `dist/` di port `22999`.

---

## 5. Update dari GitHub

Setiap kali ada update kode baru:

```bash
cd /root/preskal-web-fix
git fetch --all --prune
git checkout main
git pull --ff-only origin main

cd web
npm install
npm run build

pm2 restart preskal-web
pm2 logs preskal-web --lines 20
```

Verifikasi versi bundle yang aktif:

```bash
curl -s http://127.0.0.1:22999/ | grep index-
```

Hash file JS di output harus cocok dengan yang ada di `web/dist/assets/`.

Setelah update, minta pengguna **hard refresh** di browser (Ctrl+Shift+R atau buka di mode Incognito) agar cache lama tidak mengganggu.

> Panduan update lengkap ada di: [`web/README-SERVER-UPDATE.md`](./README-SERVER-UPDATE.md)

---

## 6. Menjalankan Secara Lokal (Dev)

Untuk pengembangan/testing di mesin lokal:

```bash
cd web
npm install
npm run dev
```

Buka di browser: `http://127.0.0.1:22999`

> Dev server menggunakan `strictPort`, jadi port 22999 harus kosong.

### Skrip yang tersedia

```bash
npm run dev          # dev server dengan hot-reload
npm run build        # build production ke dist/
npm run serve        # serve dist/ secara statis (mode production lokal)
npm run lint         # ESLint
npm run typecheck    # TypeScript type check
npm run test         # semua unit test
npm run check        # lint + typecheck + build + test (semua sekaligus)
```

---

## 7. Troubleshooting

### App tidak bisa dibuka di browser

1. Cek PM2: `pm2 list` — pastikan `preskal-web` statusnya `online`
2. Cek port: `curl -I http://127.0.0.1:22999`
3. Cek log: `pm2 logs preskal-web --lines 30`
4. Pastikan tidak menggunakan `npm run dev` — harus `npm run serve`

### Login gagal / error `id must be a string`

- Pastikan URL webhook n8n di `.env` sudah benar dan bisa diakses dari browser
- Pastikan Basic Auth username & password sudah cocok dengan setting di n8n
- Coba buka URL webhook langsung di browser untuk cek aksesibilitasnya

### Error RPC Supabase (`PGRST202` / `404`)

Berarti fungsi database belum terpasang. Jalankan SQL migrasi di Supabase SQL Editor:

```sql
-- Lihat file: supabase/migrations/20260509030009_admin_session_tokens.sql
-- Lihat file: supabase/migrations/20260510014048_fix_face_validation_rpcs.sql
```

Setelah itu reload schema:

```sql
NOTIFY pgrst, 'reload schema';
```

### Halaman masih tampil versi lama setelah update

Ini karena browser cache. Solusi:
1. Hard refresh: `Ctrl+Shift+R` (Windows/Linux) atau `Cmd+Shift+R` (Mac)
2. Atau buka di mode Incognito/Private
3. Atau clear cache browser manual

### `.env` tidak terbaca

```bash
cat web/.env   # pastikan file ada dan isinya benar
npm run build  # rebuild setelah mengubah .env
pm2 restart preskal-web
```

---

## 8. Catatan Keamanan

- **Jangan commit `.env`** ke GitHub
- Gunakan **HTTPS** di production (wajib untuk kamera dan GPS browser)
- Aplikasi sudah punya perlindungan brute-force: login dikunci sementara setelah 5 kegagalan beruntun
- Jika menggunakan Cloudflare Turnstile, isi `VITE_TURNSTILE_SITE_KEY` dan pastikan validasi server-side aktif di backend
- Rate limiting dan WAF adalah tanggung jawab Cloudflare/Nginx/backend, **bukan** frontend ini

### Integrasi Database preskal_new

Sejak Agustus 2026, web admin sudah dimigrasikan ke schema `preskal_new` agar integrasi database sama dengan aplikasi Android. Semua RPC web kini memakai prefix `pn_*` (contoh: `pn_admin_list_users`, `pn_admin_create_session`) dan wajib menyertakan header `Content-Profile: preskal_new` di setiap request. Migrasi ini mencakup 3 fungsi baru untuk date range support dan perbaikan 2 bug pre-existing di database. Detail lengkap ada di [`README-SERVER-UPDATE.md` section 11](./README-SERVER-UPDATE.md#11-migrasi-ke-schema-preskal_new) dan `.omo/notepads/web-admin-menu-migration-preskal-new/learnings.md`.

---

## File Terkait

| File | Keterangan |
|---|---|
| `web/.env.example` | Template variabel environment |
| `web/README-SERVER-UPDATE.md` | Panduan update di server production |
| `web/README-INSTALLER.md` | Panduan installer otomatis via curl |
| `web/install-preskal-web.sh` | Script installer Linux/macOS |
| `web/install-preskal-web.ps1` | Script installer Windows PowerShell |
| `supabase/migrations/` | SQL migrasi database Supabase |
| `docs/supabase_setup_complete.sql` | SQL lengkap untuk setup database dari awal |
