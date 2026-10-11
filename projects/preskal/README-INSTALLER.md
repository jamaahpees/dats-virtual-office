# PresKal Web — Panduan Install & Update di Server

Panduan ini berisi langkah-langkah **install pertama kali** dan **update rutin** PresKal Web di server Linux dengan PM2.

> **Penting:** Selalu gunakan mode production (`npm run build` + `npm run serve`). Jangan jalankan `npm run dev` di server.

---

## Daftar Isi

1. [Install Pertama Kali](#1-install-pertama-kali)
2. [Update Rutin dari GitHub](#2-update-rutin-dari-github)
3. [Verifikasi Setelah Install / Update](#3-verifikasi-setelah-install--update)
4. [Setup Nginx](#4-setup-nginx)
5. [Troubleshooting](#5-troubleshooting)
6. [Alur Singkat (Copy-Paste)](#6-alur-singkat-copy-paste)

---

## 1. Install Pertama Kali

Jalankan satu per satu, tunggu selesai sebelum lanjut.

### Langkah 1 — Clone repo

```bash
cd /root
git clone https://github.com/bokirbeling/preskal-web-fix.git
cd preskal-web-fix
```

### Langkah 2 — Pull kode terbaru

```bash
git fetch --all --prune
git checkout main
git pull --ff-only origin main
```

Cek commit terbaru:

```bash
git log -3 --oneline
```

### Langkah 3 — Masuk ke folder web

```bash
cd /root/preskal-web-fix/web
```

### Langkah 4 — Buat file `.env`

```bash
cp .env.example .env
nano .env
```

Isi semua nilai wajib:

```env
VITE_N8N_ATTENDANCE_WEBHOOK_URL=https://n8n-anda.com/webhook/preskalv-attendance
VITE_N8N_LOGIN_WEBHOOK_URL=https://n8n-anda.com/webhook/auth-login
VITE_N8N_LOGIN_BASIC_AUTH_USERNAME=username_n8n
VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD=password_n8n
VITE_SUPABASE_URL=https://xxx.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=eyJhbGciOi...
```

> Jangan pernah commit file `.env` ke GitHub.

### Langkah 5 — Install dependensi

```bash
npm install
```

### Langkah 6 — Build production

```bash
npm run build
```

Kalau berhasil akan muncul:
```
✓ built in X.XXs
```

### Langkah 7 — Jalankan dengan PM2

```bash
pm2 delete preskal-web 2>/dev/null || true
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
```

Agar otomatis jalan saat server reboot:

```bash
pm2 startup
# ikuti instruksi yang muncul
```

### Langkah 8 — Verifikasi

```bash
pm2 list
pm2 logs preskal-web --lines 20
curl -I http://127.0.0.1:22999
```

**Yang diharapkan:**
- PM2 status: `online`
- Log ada tulisan: `Accepting connections at http://localhost:22999`
- curl balas: `HTTP/1.1 200 OK`

Cek asset bundle sudah terbaru:

```bash
curl -s http://127.0.0.1:22999/ | grep index-
```

### Langkah 9 — Test di browser HP

1. Buka `https://preskal.hanzserver.online` di browser HP
2. **Buka mode Incognito** (agar cache lama tidak mengganggu)
3. Coba login
4. Coba absensi

---

## 2. Update Rutin dari GitHub

Setiap kali ada perubahan kode baru, jalankan urutan ini:

```bash
# Langkah 1 — masuk ke repo
cd /root/preskal-web-fix

# Langkah 2 — pull kode terbaru
git fetch --all --prune
git checkout main
git pull --ff-only origin main

# Langkah 3 — masuk ke folder web
cd web

# Langkah 4 — install dependency (jika ada yang berubah)
npm install

# Langkah 5 — build ulang
npm run build

# Langkah 6 — restart PM2
pm2 restart preskal-web
pm2 save

# Langkah 7 — cek log
pm2 logs preskal-web --lines 20
```

Setelah update, minta pengguna **buka Incognito** atau **hard refresh** (`Ctrl+Shift+R`) di browser.

---

## 3. Verifikasi Setelah Install / Update

```bash
# Status proses
pm2 list
pm2 describe preskal-web

# Log real-time
pm2 logs preskal-web --lines 30

# Cek HTTP dari server
curl -I http://127.0.0.1:22999

# Cek versi bundle yang aktif
curl -s http://127.0.0.1:22999/ | grep index-
```

---

## 4. Setup Nginx

Agar bisa diakses dari internet lewat domain:

```nginx
server {
    listen 80;
    server_name preskal.hanzserver.online;

    location / {
        proxy_pass http://127.0.0.1:22999;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }
}
```

Simpan, lalu aktifkan:

```bash
nginx -t && systemctl reload nginx
```

> **HTTPS wajib** agar kamera dan GPS browser bisa berfungsi di HP.
> Pasang SSL: `certbot --nginx -d preskal.hanzserver.online`

---

## 5. Troubleshooting

### Tampilan masih versi lama

```bash
git log -1 --oneline                          # cek commit di server
curl -s http://127.0.0.1:22999/ | grep index- # cek hash bundle
pm2 describe preskal-web                       # cek path yang dijalankan
```

Kemungkinan penyebab:
- Belum `git pull`
- Belum `npm run build`
- PM2 belum di-restart
- Browser cache — solusi: buka Incognito

### PM2 status `errored`

```bash
pm2 logs preskal-web --lines 50
```

Kemungkinan:
- File `.env` belum ada atau ada nilai kosong
- Folder `dist/` belum ada (belum `npm run build`)
- Port 22999 sudah dipakai proses lain: `lsof -i :22999`

### Salah mode: `npm run dev` di production

```bash
npm run build
pm2 delete preskal-web
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
```

### Login error / RPC Supabase bermasalah

Ini masalah backend, bukan web bundle. Jalankan di Supabase SQL Editor:

```sql
-- Cek fungsi yang ada
SELECT n.nspname, p.proname
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public'
  AND p.proname IN (
    'app_create_admin_session',
    'app_change_own_password',
    'app_get_face_validation_settings',
    'admin_update_face_validation_settings_by_session'
  );

-- Reload schema setelah apply SQL
NOTIFY pgrst, 'reload schema';
```

File migrasi SQL ada di:
- `supabase/migrations/20260509030009_admin_session_tokens.sql`
- `supabase/migrations/20260510014048_fix_face_validation_rpcs.sql`

### Kamera / GPS tidak berfungsi di HP

Pastikan HTTPS aktif. Browser memblokir akses kamera dan GPS di halaman HTTP biasa.

---

## 6. Alur Singkat (Copy-Paste)

### Install pertama kali

```bash
cd /root
git clone https://github.com/bokirbeling/preskal-web-fix.git
cd preskal-web-fix/web
cp .env.example .env
nano .env
npm install
npm run build
pm2 delete preskal-web 2>/dev/null || true
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
curl -I http://127.0.0.1:22999
```

### Update rutin

```bash
cd /root/preskal-web-fix
git pull --ff-only origin main
cd web
npm install
npm run build
pm2 restart preskal-web
pm2 logs preskal-web --lines 20
curl -I http://127.0.0.1:22999
```

---

## File Terkait

| File | Keterangan |
|---|---|
| `web/.env.example` | Template variabel environment |
| `web/README.md` | Dokumentasi teknis dan konfigurasi |
| `web/README-SERVER-UPDATE.md` | Panduan update server (detail) |
| `docs/supabase_setup_complete.sql` | SQL lengkap untuk setup database dari awal |
| `supabase/migrations/` | File migrasi database per fitur |

---

## Ringkasan Alur Install

```
Clone repo → Isi .env → npm install → npm run build → PM2 start
```

---

## Prasyarat

```bash
git --version    # minimal 2.x
node --version   # minimal 18.x
npm --version    # minimal 9.x
pm2 --version    # untuk menjalankan di background
```

Install PM2 jika belum ada:

```bash
npm install -g pm2
```

---

## Install Pertama Kali

### 1. Clone repository

```bash
cd /root
git clone https://github.com/bokirbeling/preskal-web-fix.git
cd preskal-web-fix/web
```

### 2. Buat file `.env`

```bash
cp .env.example .env
nano .env
```

Isi nilai-nilai wajib berikut (ganti sesuai konfigurasi Anda):

```env
VITE_N8N_ATTENDANCE_WEBHOOK_URL=https://n8n-anda.com/webhook/preskalv-attendance
VITE_N8N_LOGIN_WEBHOOK_URL=https://n8n-anda.com/webhook/auth-login
VITE_N8N_LOGIN_BASIC_AUTH_USERNAME=username_n8n
VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD=password_n8n
VITE_SUPABASE_URL=https://xxx.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=eyJhbGciOi...
```

> **Penting:** Jangan pernah commit file `.env` ke GitHub.

### 3. Install dependensi

```bash
npm install
```

### 4. Build aplikasi

```bash
npm run build
```

Proses ini membutuhkan 1–3 menit. Jika berhasil, akan muncul folder `dist/`.

### 5. Jalankan dengan PM2

```bash
pm2 delete preskal-web 2>/dev/null || true
pm2 start npm --name "preskal-web" --cwd /root/preskal-web-fix/web -- run serve
pm2 save
```

Agar otomatis jalan saat server reboot:

```bash
pm2 startup
# ikuti instruksi yang muncul (biasanya ada satu command sudo yang harus dijalankan)
```

### 6. Verifikasi

```bash
# Cek status proses
pm2 list

# Cek log
pm2 logs preskal-web --lines 20

# Cek port
curl -I http://127.0.0.1:22999
```

Output log yang normal:
```
INFO Accepting connections at http://localhost:22999
```

Kalau `curl` balas `HTTP/1.1 200 OK`, instalasi berhasil.

---

## Setup Nginx (disarankan)

Agar bisa diakses dari internet lewat domain:

```nginx
server {
    listen 80;
    server_name nama-domain-anda.com;

    location / {
        proxy_pass http://127.0.0.1:22999;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_cache_bypass $http_upgrade;
    }
}
```

Simpan di `/etc/nginx/sites-available/preskal-web`, lalu:

```bash
ln -s /etc/nginx/sites-available/preskal-web /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
```

> Untuk HTTPS, gunakan Certbot: `certbot --nginx -d nama-domain-anda.com`
> HTTPS **wajib** agar fitur kamera dan GPS browser berfungsi di HP.

---

## Penjelasan Variabel `.env`

### Wajib diisi

| Variabel | Penjelasan |
|---|---|
| `VITE_N8N_ATTENDANCE_WEBHOOK_URL` | URL endpoint n8n untuk upload data absensi + foto selfie |
| `VITE_N8N_LOGIN_WEBHOOK_URL` | URL endpoint n8n untuk proses login |
| `VITE_N8N_LOGIN_BASIC_AUTH_USERNAME` | Username Basic Auth webhook n8n |
| `VITE_N8N_LOGIN_BASIC_AUTH_PASSWORD` | Password Basic Auth webhook n8n |
| `VITE_SUPABASE_URL` | URL project Supabase (dari dashboard Supabase > Settings > API) |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | Anon key Supabase (dari dashboard Supabase > Settings > API) |

### Opsional

| Variabel | Penjelasan |
|---|---|
| `VITE_N8N_ATTENDANCE_BASIC_AUTH_USERNAME` | Isi hanya jika attendance webhook pakai kredensial berbeda dari login |
| `VITE_N8N_ATTENDANCE_BASIC_AUTH_PASSWORD` | Sama seperti di atas |
| `VITE_TURNSTILE_SITE_KEY` | Site key Cloudflare Turnstile (untuk CAPTCHA setelah login gagal berulang) |
| `VITE_N8N_RECOVERY_REQUEST_WEBHOOK_URL` | Endpoint untuk request kode reset password |
| `VITE_N8N_RECOVERY_VERIFY_WEBHOOK_URL` | Endpoint untuk verifikasi kode reset password |

---

## Update Setelah Install

Setiap ada perubahan kode di GitHub:

```bash
cd /root/preskal-web-fix
git pull --ff-only origin main

cd web
npm install
npm run build
pm2 restart preskal-web
```

Panduan update lengkap: [`README-SERVER-UPDATE.md`](./README-SERVER-UPDATE.md)

---

## Troubleshooting

### PM2 menampilkan status `errored`

```bash
pm2 logs preskal-web --lines 50
```

Kemungkinan penyebab:
- `.env` belum dibuat atau ada nilai yang kosong
- Belum menjalankan `npm run build` (folder `dist/` belum ada)
- Port 22999 sudah dipakai proses lain: `lsof -i :22999`

### Login error / webhook tidak merespons

1. Pastikan URL di `.env` bisa diakses dari browser HP langsung (bukan hanya dari server)
2. Cek apakah n8n sedang berjalan
3. Cek Basic Auth di n8n sudah cocok dengan isi `.env`

### Kamera atau GPS tidak berfungsi di HP

Ini biasanya karena **tidak menggunakan HTTPS**. Browser memblokir akses kamera dan GPS di halaman HTTP biasa (bukan `localhost`). Solusi: pasang SSL dengan Certbot seperti di bagian Nginx di atas.

### Error Supabase saat login admin

Jalankan SQL migrasi di Supabase SQL Editor. File migrasi ada di:
- `supabase/migrations/20260509030009_admin_session_tokens.sql`
- `supabase/migrations/20260510014048_fix_face_validation_rpcs.sql`

Setelah itu:
```sql
NOTIFY pgrst, 'reload schema';
```

---

## Installer Otomatis (alternatif)

Jika ingin menggunakan installer script (untuk dev/testing):

```bash
# Linux/macOS
curl -fsSL https://raw.githubusercontent.com/bokirbeling/PreskalV/main/web/install-preskal-web.sh | bash

# Windows PowerShell
iwr -useb https://raw.githubusercontent.com/bokirbeling/PreskalV/main/web/install-preskal-web.ps1 | iex
```

> Catatan: installer script default menjalankan mode dev (`npm run dev`), **bukan** production build.
> Untuk production, ikuti langkah manual di atas.

---

## File Referensi

| File | Keterangan |
|---|---|
| `web/.env.example` | Template semua variabel environment |
| `web/README.md` | Dokumentasi teknis dan panduan konfigurasi |
| `web/README-SERVER-UPDATE.md` | Panduan update di server yang sudah berjalan |
| `docs/supabase_setup_complete.sql` | SQL lengkap untuk setup database Supabase dari awal |
| `supabase/migrations/` | File migrasi database per fitur |
