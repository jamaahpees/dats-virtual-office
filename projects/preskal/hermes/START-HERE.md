# 🎯 HERMES BOT - MULAI DARI SINI

**Status:** ✅ SIAP DEPLOY  
**Tanggal:** 21 Juli 2026 02:37 WITA  
**Server Target:** tencent-ubuntu (100.71.79.55)

---

## 📍 LOKASI FILE

### Windows (Development)
```
D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\hermes\
├── src/                  # Source code bot (6 files)
├── README.md             # GitHub README
├── README-HERMES.md      # Dokumentasi lengkap (650+ baris)
├── PRESKAL_INFO.md       # Manual aplikasi PresKal (800+ baris)
├── INSTRUKSI-WHATSAPP.md # Panduan setup via WA (file ini)
├── DEPLOY-VPS.md         # Dokumentasi deployment VPS
├── deploy-now.sh         # Script auto-deploy
└── package.json          # Dependencies

sql_dispensasi/
└── 07_create_table_laporan_kendala.sql
```

### Server (Setelah Deploy)
```
/opt/hermes-bot/          # Semua file akan ada di sini
```

---

## 🚀 CARA DEPLOY (PILIH SALAH SATU)

### OPSI A: Auto Deploy (Recommended)

**Di Git Bash / WSL Windows:**
```bash
cd "D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\hermes"
bash deploy-now.sh
```

Script akan otomatis:
- Copy semua file ke server via SCP
- Install dependencies (`npm install`)
- Setup PM2
- Start bot

### OPSI B: Manual Deploy (Copy-Paste)

**1. Copy files ke server:**
```powershell
# Di PowerShell Windows
scp -i C:/Users/hanzc/.ssh/id_rsa_natanetwork -r "D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\hermes\*" ubuntu@100.71.79.55:/tmp/hermes-bot/

scp -i C:/Users/hanzc/.ssh/id_rsa_natanetwork "D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\sql_dispensasi\07_create_table_laporan_kendala.sql" ubuntu@100.71.79.55:/tmp/
```

**2. SSH ke server:**
```bash
ssh -i C:/Users/hanzc/.ssh/id_rsa_natanetwork ubuntu@100.71.79.55
```

**3. Setup di server:**
```bash
sudo mkdir -p /opt/hermes-bot
sudo chown ubuntu:ubuntu /opt/hermes-bot
cp -r /tmp/hermes-bot/* /opt/hermes-bot/
cd /opt/hermes-bot
npm install --production
cp .env.example .env
nano .env
```

**4. Edit .env (WAJIB):**
```env
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_SERVICE_KEY=eyJ...
WA_ADMIN_NUMBER=6289613256502
BOT_NAME=Hermes
```
Save: Ctrl+O, Enter, Ctrl+X

**5. Start bot:**
```bash
pm2 start src/bot.js --name hermes-bot
pm2 save
pm2 startup
# Copy-paste command dari output pm2 startup
```

---

## 📱 SETELAH DEPLOY

### 1. Setup Database (WAJIB - Sekali Saja)

Buka Supabase Dashboard → SQL Editor:
- Upload file: `/tmp/07_create_table_laporan_kendala.sql`
- Run
- Verify tabel `laporan_kendala` created

### 2. Scan QR Code WhatsApp

```bash
pm2 logs hermes-bot
```

Akan muncul QR code. Scan dengan WhatsApp yang akan jadi bot.

### 3. Test Bot

Kirim pesan ke nomor WhatsApp yang sudah di-scan:

**Test 1: Info Aplikasi**
```
apa itu preskal
```
Harus balas dengan penjelasan aplikasi PresKal.

**Test 2: Status Server**
```
status server
```
Harus balas dengan status server PresKal (100.76.198.36).

**Test 3: Helpdesk**
```
sinyal tidak stabil
```
Harus balas dengan panduan mode offline.

**Test 4: Laporan (sebagai user)**
```
LAPORAN KENDALA APLIKASI
---------------------------------------
Kategori: Error
Uraian Kendala: Test laporan dari setup
```
Harus balas dengan ID laporan + admin dapat notifikasi WA.

**Test 5: Admin Command**
```
laporan preskal
```
Harus balas dengan statistik laporan (jika sudah ada data).

---

## 📊 MONITORING

### View Logs
```bash
pm2 logs hermes-bot           # Real-time
pm2 logs hermes-bot --lines 50   # Last 50 lines
```

### Check Status
```bash
pm2 status
pm2 monit                     # Resource monitor
```

### Restart/Stop
```bash
pm2 restart hermes-bot
pm2 stop hermes-bot
```

---

## 🎯 FITUR YANG BERJALAN

### User → Bot
1. **Helpdesk Otomatis**
   - Sinyal lemah → panduan mode offline
   - Login gagal → panduan recovery password
   - Kamera error → troubleshoot izin browser
   - GPS tidak akurat → setting high accuracy
   - Absen ditolak → 6 penyebab + solusi
   - Profil tidak lengkap → hubungi admin

2. **Info Aplikasi**
   - "apa itu preskal" → penjelasan lengkap

3. **Laporan Kendala**
   - Format: `LAPORAN KENDALA APLIKASI`
   - Auto-save ke database
   - Auto-ID: LK-YYYYMMDD-NNN

### Bot → Admin (WhatsApp)
1. **Notifikasi Laporan Baru**
   - Real-time via WA
   - Detail: ID, pengirim, kategori, uraian

2. **Eskalasi Otomatis**
   - User: "masih belum bisa"
   - Bot notify admin: user butuh bantuan

3. **Server Down Alert**
   - User: "tidak bisa login"
   - Bot cek server → jika offline → notify admin

### Admin → Bot
1. **`laporan preskal`**
   - Statistik lengkap
   - Total, pending, resolved
   - Trending issue
   - Completion rate

2. **`status server`** / **`status bot`**
   - Bot uptime
   - Database connection
   - **Server PresKal status** (online/offline)
   - Response time

---

## 🔍 MONITORING SERVER PRESKAL

Bot otomatis monitor server PresKal:
- **Tailscale IP:** 100.76.198.36:22999
- **Public URL:** https://preskal.hanzserver.online
- **Trigger:** Saat user lapor masalah koneksi (login, timeout, dll)
- **Action:** Ping server → jika down → notify user + admin

---

## 📚 DOKUMENTASI LENGKAP

Semua ada di folder `hermes/`:

| File | Isi |
|------|-----|
| `README-HERMES.md` | Dokumentasi bot lengkap (650+ baris) |
| `PRESKAL_INFO.md` | Manual aplikasi PresKal (800+ baris) |
| `SETUP-COMPLETE.md` | Summary teknis setup |
| `DEPLOY-VPS.md` | Panduan deployment detail |
| `INSTRUKSI-WHATSAPP.md` | Panduan step-by-step |

---

## ⚠️ TROUBLESHOOTING

### QR Code tidak muncul
```bash
pm2 restart hermes-bot
pm2 logs hermes-bot --lines 50
```

### Database error
```bash
cat /opt/hermes-bot/.env
# Pastikan SUPABASE_SERVICE_KEY (bukan anon key)
```

### WhatsApp disconnected
```bash
rm -rf /opt/hermes-bot/sessions/*
pm2 restart hermes-bot
pm2 logs hermes-bot
```

### Bot tidak response
```bash
pm2 status
pm2 logs hermes-bot --err
pm2 restart hermes-bot
```

---

## 🎉 CHECKLIST DEPLOYMENT

- [ ] File ter-copy ke server (`/opt/hermes-bot`)
- [ ] Dependencies installed (`npm install`)
- [ ] `.env` configured (SUPABASE_URL, SERVICE_KEY, ADMIN_NUMBER)
- [ ] Database migration run (tabel `laporan_kendala` exists)
- [ ] PM2 started (`pm2 start`)
- [ ] QR code scanned (WhatsApp connected)
- [ ] Test 1: "apa itu preskal" → ✅ balas OK
- [ ] Test 2: "status server" → ✅ balas OK
- [ ] Test 3: Laporan format → ✅ dapat ID laporan
- [ ] Test 4: Admin dapat notifikasi → ✅ WA masuk
- [ ] Test 5: "laporan preskal" → ✅ statistik muncul
- [ ] PM2 startup configured (auto-start on reboot)
- [ ] Documentation updated (`07-tencent-ubuntu.md`)

---

## 📞 SUPPORT

**Admin WA:** wa.me/6289613256502  
**Email:** hanz.coolz83@gmail.com

**Server:** tencent-ubuntu (100.71.79.55)  
**Location:** D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\hermes\  
**Docs:** D:\coding\vps_manajemen\data_vps_detail\07-tencent-ubuntu.md

---

## 🚀 NEXT STEP: DEPLOY SEKARANG!

**Jalankan:**
```bash
cd "D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\hermes"
bash deploy-now.sh
```

Atau ikuti manual deploy di atas.

**Setelah deploy:**
1. Edit .env
2. Run SQL migration
3. Scan QR code
4. Test 5 skenario
5. ✅ DONE!

---

**Hermes Bot siap melayani 24/7!** 🎉
