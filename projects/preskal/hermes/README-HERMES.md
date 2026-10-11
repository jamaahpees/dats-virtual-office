# Hermes — AI Chatbot Assistant untuk PresKal

Bot WhatsApp otomatis untuk helpdesk dan customer support aplikasi absensi PresKal BWS Kalimantan V.

---

## Daftar Isi

1. [Tentang Hermes](#tentang-hermes)
2. [Fitur Utama](#fitur-utama)
3. [Arsitektur Sistem](#arsitektur-sistem)
4. [Instalasi & Setup](#instalasi--setup)
5. [Format Pesan](#format-pesan)
6. [Perintah Admin](#perintah-admin)
7. [Skenario Helpdesk](#skenario-helpdesk)
8. [Database Schema](#database-schema)
9. [Troubleshooting](#troubleshooting)

---

## Tentang Hermes

**Hermes** adalah asisten AI berbasis WhatsApp yang bertugas sebagai admin customer service untuk aplikasi PresKal. Bot ini:

- Menerima laporan kendala dari pengguna aplikasi
- Menyimpan laporan ke database Supabase
- Memberikan solusi otomatis untuk masalah umum
- Mengirim ringkasan laporan ke admin melalui WhatsApp

**Nama:** Hermes (dewa Yunani yang bertugas sebagai messenger/kurir)  
**Platform:** WhatsApp Business API / whatsapp-web.js  
**Database:** Supabase PostgreSQL  
**Runtime:** Node.js 18+

---

## Fitur Utama

### 1. Penerimaan Laporan Kendala

Bot mendeteksi pesan dengan format:

```
LAPORAN KENDALA APLIKASI
---------------------------------------
Kategori: Error / Permasalahan
Uraian Kendala: Izin menyampaikan, ada kendala pada ............eror ndak mau masuk absennya....................

(Mohon tambahkan lampiran foto/screenshot jika perlu)
```

**Aksi Bot:**
- Parse kategori dan uraian kendala
- Simpan ke tabel `laporan_kendala` dengan timestamp, nomor WA pengirim
- Balas konfirmasi: "✅ Laporan kendala Anda sudah diterima dengan ID: LK-20260721-001. Tim kami akan segera menindaklanjuti."
- Jika ada foto/screenshot, simpan URL media

### 2. Helpdesk Otomatis

Bot memberikan solusi instan untuk masalah umum:

**Contoh:**

| Kata Kunci | Respons Bot |
|---|---|
| "sinyal lemah", "koneksi buruk", "internet lambat" | "📶 Jika sinyal tidak stabil, gunakan **Mode Offline** dengan mematikan paket data setelah membuka aplikasi. Data absensi akan tersimpan lokal dan otomatis sinkron saat koneksi kembali." |
| "tidak bisa login", "salah password" | "🔐 Pastikan username dan password benar. Jika lupa password, gunakan fitur **Pemulihan Password** di halaman login atau hubungi admin." |
| "kamera tidak berfungsi" | "📷 Pastikan browser sudah memberikan izin kamera. Buka **Settings > Privacy > Camera** dan aktifkan akses untuk browser Anda." |
| "GPS tidak akurat" | "📍 Aktifkan **High Accuracy GPS** di pengaturan lokasi perangkat. Pastikan tidak menggunakan GPS palsu atau mock location." |
| "absen ditolak" | "⚠️ Absen ditolak karena: lokasi di luar radius kerja, wajah tidak terdeteksi, atau di luar jam absen. Cek notifikasi di aplikasi untuk detail." |

### 3. Monitoring Status Server PresKal

Bot otomatis mengecek ketersediaan server PresKal saat user melaporkan kendala terkait koneksi server (login gagal, timeout, aplikasi tidak bisa dibuka, dll).

**Cek via Tailscale IP:** `100.76.198.36:22999`  
**Cek via Public URL:** `https://preskal.hanzserver.online`

**Alur:**
1. User melapor: "tidak bisa login", "error 502", "timeout"
2. Bot cek status server via public URL (fallback ke Tailscale IP)
3. Jika server **OFFLINE**:
   - Bot langsung informasikan ke user: "🔴 Server PresKal sedang offline"
   - Eskalasi notifikasi ke admin via WhatsApp
4. Jika server **ONLINE**:
   - Bot lanjutkan helpdesk normal (panduan login, dll)

**Perintah admin:**
```
status server
```
Menampilkan status server, response time, dan metode cek.

### 4. Perintah Admin

Admin dapat mengirim perintah khusus:

```
laporan preskal
status server
status bot
```

**Aksi Bot `laporan preskal`:**
- Query database untuk semua laporan hari ini atau 7 hari terakhir
- Generate ringkasan:
  - Total laporan
  - Kategori paling banyak
  - Status (pending/ditindaklanjuti/selesai)
  - Trending masalah
  - Tindakan yang diperlukan
- Kirim via WhatsApp dengan format detail

**Contoh output:**

```
📊 LAPORAN KENDALA PRESKAL
Periode: 14 - 21 Juli 2026

Total Laporan: 12
Pending: 3
Selesai: 9

Kategori:
- Error Login: 5
- Kamera: 3
- GPS: 2
- Lain-lain: 2

Detail laporan tersedia di: https://preskal.hanzserver.online/admin/reports
```

---

## Arsitektur Sistem

```
┌─────────────────┐
│  User WhatsApp  │
└────────┬────────┘
         │
         ▼
┌─────────────────────────┐
│  Hermes Bot (Node.js)   │
│  - whatsapp-web.js      │
│  - Message Router       │
│  - Laporan Handler      │
│  - Helpdesk Handler     │
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│  Supabase PostgreSQL    │
│  Table: laporan_kendala │
└─────────────────────────┘
         │
         ▼
┌─────────────────────────┐
│  Admin Dashboard (Web)  │
│  preskal.hanzserver     │
└─────────────────────────┘
```

---

## Instalasi & Setup

### Prasyarat

```bash
node --version   # minimal 18.x
npm --version    # minimal 9.x
```

### Langkah 1 — Clone & Install

```bash
cd "D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\hermes"
npm install
```

### Langkah 2 — Konfigurasi Environment

```bash
cp .env.example .env
nano .env
```

Isi variabel wajib (lihat [Database Schema](#database-schema)):

```env
# Supabase
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_SERVICE_KEY=eyJhbGciOi...   # SERVICE KEY, bukan anon key

# WhatsApp
WA_ADMIN_NUMBER=6289613256502         # Nomor admin untuk laporan

# Bot Config
BOT_NAME=Hermes
BOT_SESSION_PATH=./sessions
```

> **PENTING:** `SUPABASE_SERVICE_KEY` diperlukan untuk write access ke tabel `laporan_kendala`. Jangan gunakan publishable key.

### Langkah 3 — Migrasi Database

Jalankan SQL migration untuk membuat tabel:

```bash
# Buka Supabase Dashboard → SQL Editor
# Copy-paste isi file: sql_dispensasi/07_create_table_laporan_kendala.sql
# Run
```

### Langkah 4 — Jalankan Bot

**Development:**

```bash
npm run dev
```

**Production (PM2):**

```bash
pm2 start src/bot.js --name hermes-bot
pm2 save
pm2 startup
```

### Langkah 5 — Scan QR Code

Saat pertama kali dijalankan, bot akan menampilkan QR code di terminal. Scan dengan WhatsApp yang akan digunakan sebagai bot.

```
[Hermes] Waiting for QR code...
[Hermes] Scan this QR code with WhatsApp:

█████████████████████████████
█████████████████████████████
███ QR CODE HERE ████████████
█████████████████████████████
█████████████████████████████

[Hermes] Authenticated! Bot is ready.
```

Session tersimpan di `./sessions` dan akan otomatis login di restart berikutnya.

---

## Format Pesan

### 1. Laporan Kendala (Format Ketat)

Bot hanya memproses pesan dengan header **"LAPORAN KENDALA APLIKASI"** (case-insensitive).

**Format wajib:**

```
LAPORAN KENDALA APLIKASI
---------------------------------------
Kategori: [Error / Permasalahan / Saran / Lainnya]
Uraian Kendala: [Deskripsi detail masalah]

(Mohon tambahkan lampiran foto/screenshot jika perlu)
```

**Validasi:**
- Header "LAPORAN KENDALA APLIKASI" harus ada
- Field "Kategori" dan "Uraian Kendala" wajib diisi
- Kategori valid: Error, Permasalahan, Saran, Lainnya (fleksibel, tidak case-sensitive)

**Respons sukses:**

```
✅ Terima kasih! Laporan kendala Anda sudah diterima.

📋 ID Laporan: LK-20260721-001
📂 Kategori: Error
📝 Uraian: eror ndak mau masuk absennya
⏰ Waktu: 21 Jul 2026, 09:13 WITA

Tim teknis kami akan segera menindaklanjuti. Anda akan menerima update melalui WhatsApp ini.
```

**Respons gagal (format salah):**

```
❌ Format laporan tidak valid.

Gunakan format berikut:

LAPORAN KENDALA APLIKASI
---------------------------------------
Kategori: Error / Permasalahan
Uraian Kendala: (jelaskan masalah Anda)

Contoh: ketik "cara lapor" untuk melihat contoh lengkap.
```

### 2. Helpdesk Query (Natural Language)

User bisa bertanya dengan bahasa natural:

**Contoh 1:**
```
User: sinyal saya tidak stabil, absen sering gagal
Bot: 📶 Jika sinyal tidak stabil, gunakan **Mode Offline**:
1. Buka aplikasi PresKal
2. Matikan paket data/WiFi
3. Lakukan absensi (data tersimpan lokal)
4. Nyalakan kembali koneksi
5. Data otomatis sinkron ke server

Mode offline memastikan absensi tetap tercatat meski koneksi buruk.
```

**Contoh 2:**
```
User: lupa password
Bot: 🔐 Untuk reset password:
1. Buka https://preskal.hanzserver.online
2. Klik "Lupa Password" di halaman login
3. Masukkan username Anda
4. Kode pemulihan akan dikirim ke nomor WA terdaftar
5. Masukkan kode dan buat password baru

Atau hubungi admin: wa.me/6289613256502
```

### 3. Admin Command

Admin mengirim perintah tanpa parameter tambahan:

```
laporan preskal
```

Bot langsung generate report hari ini atau 7 hari terakhir (konfigurasi bisa diubah).

---

## Perintah Admin

### `laporan preskal`

Generate ringkasan laporan kendala dengan detail status server.

**Parameter (opsional, via text parsing):**

```
laporan preskal 7 hari
laporan preskal hari ini
laporan preskal pending
```

**Output:**

```
📊 LAPORAN KENDALA PRESKAL
Periode: 14 - 21 Juli 2026 (7 hari)

📈 Statistik:
Total: 12 laporan
Pending: 3
Selesai: 9

📂 Kategori:
- Error: 5 (42%)
- Permasalahan: 3 (25%)
- Saran: 2 (17%)
- Lainnya: 2 (17%)

⏰ Rata-rata waktu penyelesaian: 4.2 jam

🔗 Detail lengkap: https://preskal.hanzserver.online/admin/reports

---
Top 3 Masalah:
1. Error login (5 laporan)
2. Kamera tidak berfungsi (3)
3. GPS tidak akurat (2)
```

### `status bot` / `status server`

Cek status bot, koneksi database, dan status server PresKal (online/offline, response time, Tailscale IP).

**Output:**

```
🤖 HERMES BOT STATUS

✅ Bot: Online
✅ WhatsApp: Connected
✅ Database: Connected
✅ Uptime: 2d 14h 32m

Terakhir di-restart: 19 Jul 2026, 08:00 WITA

━━━━━━━━━━━━━━━━━━━━━━

🟢 Server PresKal: ONLINE

URL: https://preskal.hanzserver.online
Tailscale IP: 100.76.198.36:22999
Response Time: 234ms
Check Method: public-url
```

---

## Skenario Helpdesk

### Skenario 1: Sinyal Tidak Stabil

**Trigger:** "sinyal", "koneksi", "internet lambat", "jaringan buruk"

**Respons:**

```
📶 SOLUSI KONEKSI TIDAK STABIL

Gunakan Mode Offline:
1. Buka aplikasi PresKal
2. Matikan paket data setelah halaman dashboard muncul
3. Lakukan absensi seperti biasa
4. Data tersimpan lokal di browser
5. Nyalakan kembali koneksi
6. Aplikasi otomatis sinkron ke server

✅ Keuntungan:
- Absensi tetap tercatat meski offline
- Data tidak hilang
- Sinkron otomatis saat online

⚠️ Catatan:
- GPS harus sudah aktif sebelum offline
- Kamera tetap bisa digunakan tanpa internet
- Maksimal 10 absensi pending sinkronisasi
```

### Skenario 2: Tidak Bisa Login

**Trigger:** "tidak bisa login", "salah password", "lupa password"

**Respons:**

```
🔐 SOLUSI MASALAH LOGIN

Jika Username/Password Salah:
1. Pastikan tidak ada spasi di awal/akhir
2. Cek Caps Lock tidak aktif
3. Username = NIK/NIP Anda

Jika Lupa Password:
1. Klik "Lupa Password" di login
2. Masukkan username
3. Kode dikirim ke WA terdaftar
4. Masukkan kode & buat password baru

Masih gagal?
Hubungi admin: https://wa.me/6289613256502

⚠️ Setelah 5x gagal login, akun dikunci 15 menit.
```

### Skenario 3: Kamera Tidak Berfungsi

**Trigger:** "kamera", "camera", "selfie", "foto"

**Respons:**

```
📷 SOLUSI KAMERA TIDAK BERFUNGSI

Langkah troubleshooting:

1. Izin Browser:
   - Buka Settings > Privacy > Camera
   - Aktifkan izin untuk browser Anda
   - Refresh halaman PresKal

2. HTTPS Diperlukan:
   - Pastikan URL: https://preskal.hanzserver.online
   - HTTP (tanpa S) tidak bisa akses kamera

3. Clear Cache:
   - Tekan Ctrl+Shift+R (hard refresh)
   - Atau buka di mode Incognito

4. Coba Browser Lain:
   - Chrome (recommended)
   - Firefox
   - Edge

Masih bermasalah?
Kirim screenshot error dengan format laporan.
```

### Skenario 4: GPS Tidak Akurat

**Trigger:** "gps", "lokasi", "posisi", "koordinat"

**Respons:**

```
📍 SOLUSI GPS TIDAK AKURAT

Pastikan:

1. High Accuracy GPS:
   Android: Settings > Location > Mode > High Accuracy
   iOS: Settings > Privacy > Location > Precise Location ON

2. Tidak Menggunakan GPS Palsu:
   - Nonaktifkan Mock Location
   - Nonaktifkan Fake GPS apps
   - Sistem akan mendeteksi & tolak absen

3. Di Area Terbuka:
   - GPS butuh sinyal satelit
   - Akurasi turun di dalam gedung

4. Izin Lokasi Browser:
   - Aktifkan "Allow Location" di browser
   - Refresh halaman

⚠️ Toleransi Radius:
- Default: 200m dari titik kerja
- Admin bisa mengubah per pegawai
```

### Skenario 5: Absen Ditolak

**Trigger:** "ditolak", "reject", "gagal absen"

**Respons:**

```
⚠️ ALASAN ABSEN DITOLAK

Kemungkinan penyebab:

1. ❌ Lokasi di Luar Radius
   Jarak Anda > radius absen yang diizinkan

2. ❌ Wajah Tidak Terdeteksi
   - Pastikan pencahayaan cukup
   - Wajah menghadap kamera
   - Tidak pakai masker/kacamata hitam

3. ❌ Diluar Jam Absen
   - Absen masuk: 06:00 - 09:00
   - Absen pulang: 15:00 - 18:00
   (jam bisa berbeda per instansi)

4. ❌ Sudah Absen Hari Ini
   Sistem tidak mengizinkan duplikat

5. ❌ Profil Belum Lengkap
   Lengkapi data di halaman profil

Cek detail error di notifikasi aplikasi.
Jika masih bingung, kirim screenshot error.
```

---

## Database Schema

### Tabel: `laporan_kendala`

```sql
CREATE TABLE public.laporan_kendala (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  laporan_id text UNIQUE NOT NULL,           -- LK-20260721-001
  wa_number text NOT NULL,                    -- 6289xxxxxxxxx
  sender_name text,                           -- Nama kontak WA
  kategori text NOT NULL,                     -- Error/Permasalahan/Saran/Lainnya
  uraian text NOT NULL,                       -- Deskripsi kendala
  media_url text,                             -- URL foto/screenshot (opsional)
  status text DEFAULT 'pending',              -- pending/in_progress/resolved
  admin_notes text,                           -- Catatan admin
  created_at timestamptz DEFAULT now(),
  updated_at timestamptz DEFAULT now(),
  resolved_at timestamptz
);

CREATE INDEX idx_laporan_wa_number ON public.laporan_kendala(wa_number);
CREATE INDEX idx_laporan_status ON public.laporan_kendala(status);
CREATE INDEX idx_laporan_created ON public.laporan_kendala(created_at DESC);
```

### RLS Policy (Supabase)

```sql
-- Admin bisa baca semua
CREATE POLICY "Admin read all" ON public.laporan_kendala
  FOR SELECT
  USING (
    EXISTS (
      SELECT 1 FROM public.app_users
      WHERE username = auth.jwt() ->> 'sub'
        AND role = 'admin'
    )
  );

-- Service role bisa write (bot)
ALTER TABLE public.laporan_kendala ENABLE ROW LEVEL SECURITY;
```

---

## Troubleshooting

### Bot tidak merespons

1. Cek status PM2: `pm2 list`
2. Cek log: `pm2 logs hermes-bot --lines 50`
3. Pastikan session WA valid: hapus folder `sessions/` dan scan QR ulang

### Database error

1. Cek `SUPABASE_SERVICE_KEY` (bukan anon key)
2. Pastikan tabel `laporan_kendala` sudah di-migrate
3. Cek RLS policy di Supabase Dashboard

### Pesan tidak ter-parse

1. Cek format pesan sesuai template
2. Lihat log parsing: `pm2 logs hermes-bot | grep "PARSE"`
3. Test dengan contoh pesan di README ini

### QR Code tidak muncul

1. Pastikan port 3000 tidak dipakai
2. Hapus folder `sessions/` yang corrupt
3. Install ulang dependencies: `npm ci`

---

## File Terkait

| File | Keterangan |
|---|---|
| `hermes/package.json` | Dependencies bot (whatsapp-web.js, @supabase/supabase-js) |
| `hermes/.env.example` | Template environment variables |
| `hermes/src/bot.js` | Entry point bot & message router |
| `hermes/src/laporanHandler.js` | Parser & saver laporan kendala |
| `hermes/src/helpdeskHandler.js` | Automated helpdesk responses + escalation |
| `hermes/src/reportGenerator.js` | Generate laporan untuk admin |
| `hermes/src/serverHealthCheck.js` | Monitoring status server via Tailscale IP |
| `hermes/src/supabaseClient.js` | Supabase CRUD operations |
| `hermes/PRESKAL_INFO.md` | Manual info aplikasi untuk referensi bot |
| `sql_dispensasi/07_create_table_laporan_kendala.sql` | Database migration |

---

## Roadmap

- [ ] Integrasi dengan n8n untuk notifikasi admin otomatis
- [ ] Dashboard web untuk view laporan (admin panel)
- [ ] AI sentiment analysis untuk prioritas laporan
- [ ] Multi-language support (English, Javanese)
- [ ] Voice note transcription untuk laporan suara
- [ ] Auto-close laporan yang sudah lama resolved

---

## Kontak

**Developer:** [Your Name]  
**Support:** wa.me/6289613256502  
**Dokumentasi:** https://github.com/bokirbeling/preskal-web-fix

---

**Hermes Bot** — Asisten AI yang selalu siap membantu 24/7 🚀
