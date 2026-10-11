# 📝 FORMAL RESPONSE UPDATE - HERMES BOT

**Update:** 21 Juli 2026 02:48 WITA  
**Commit:** 84c2282

---

## 🎯 PERUBAHAN TONE & STRUKTUR

### Before (Casual)
```
📶 SOLUSI KONEKSI TIDAK STABIL

Gunakan Mode Offline untuk tetap absen:
1. Buka aplikasi PresKal
2. Matikan paket data
...
```

### After (Formal)
```
📶 PANDUAN MENGATASI KONEKSI TIDAK STABIL

Terima kasih telah menghubungi kami. Berikut panduan untuk mengatasi masalah koneksi:

Langkah 1: Cek Status Server
Pastikan server PresKal sedang online...

Langkah 2: Gunakan Fitur Mode Offline
Jika koneksi internet Anda tidak stabil...
```

---

## ✨ FITUR BARU

### 1. **Jam Kerja Absensi**

Ditambahkan di semua response yang relevan:
```
Absen Masuk: 06:00 - 09:00 WITA
Absen Pulang: 15:00 - 18:00 WITA
```

Plus informasi jam kerja minimal (mon1, mon2, mon3, mon4).

### 2. **Cek Server Terlebih Dahulu**

Setiap response untuk masalah koneksi/login:
```
Langkah 1: Cek Status Server
Pastikan server PresKal sedang online. 
Jika server offline, harap tunggu atau laporkan ke admin.
```

### 3. **Trigger Baru: "Jam Kerja"**

Query baru yang dikenali:
- "jam kerja"
- "jam absen"
- "jam masuk"
- "jam pulang"
- "jadwal absen"
- "kapan absen"
- "waktu absen"
- "schedule"

Response dedicated untuk informasi jadwal lengkap.

---

## 📋 RESPONSE YANG DIUPDATE

### 1. Sinyal/Koneksi Tidak Stabil
✅ Formal greeting  
✅ Cek server dulu  
✅ Step-by-step dengan numbering  
✅ Informasi penting di akhir

### 2. Login Gagal
✅ Cek server dulu  
✅ Panduan username/password  
✅ Panduan recovery password  
✅ Info keamanan (5x failed = locked 15 min)

### 3. Kamera Tidak Berfungsi
✅ 5 langkah troubleshooting  
✅ Browser recommendation  
✅ HTTPS requirement explanation

### 4. GPS Tidak Akurat
✅ 5 langkah troubleshooting  
✅ Warning GPS palsu  
✅ Info radius absen (default 200m)

### 5. Absen Ditolak
✅ 6 penyebab umum  
✅ **Info jam absen dengan jelas**  
✅ Penjelasan dispensasi  
✅ Minimal jam kerja (mon1-mon4)

### 6. Jam Kerja (NEW)
✅ Info lengkap jam masuk/pulang  
✅ Penjelasan minimal jam kerja  
✅ Panduan dispensasi  
✅ Contact admin untuk info spesifik unit

### 7. Profil Pegawai
✅ Info data yang diperlukan  
✅ Cara lihat profil  
✅ Cara mengubah (via admin)  
✅ Dampak profil tidak lengkap

### 8. Info Aplikasi
✅ Formal introduction  
✅ **Jam kerja ditambahkan**  
✅ **Panduan gangguan (cek server + offline mode)**  
✅ URL dan cara akses

### 9. Format Laporan
✅ Formal greeting  
✅ Template jelas dengan pembatas  
✅ Contoh konkret  
✅ Penjelasan ID laporan

---

## 🔍 SERVER CHECK FIRST

Setiap response untuk masalah berikut, bot SELALU menyuruh cek server dulu:
- Login gagal
- Koneksi tidak stabil
- Timeout
- Error 500/502/503
- Aplikasi tidak bisa dibuka

Plus, bot sudah otomatis cek server di `bot.js` sebelum kirim response (jika terdeteksi server issue).

---

## 📊 JAM KERJA INFO

### Detail di Response
```
Absen Masuk: 06:00 - 09:00 WITA
Absen Pulang: 15:00 - 18:00 WITA

Minimal Jam Kerja:
• Jam masuk (mon1)
• Jam istirahat keluar (mon2)  
• Jam istirahat masuk (mon3)
• Jam pulang (mon4)
```

### Disclaimer
```
⚠️ Catatan: Jadwal jam kerja dapat berbeda per instansi/unit kerja. 
Untuk informasi jam kerja spesifik unit Anda, silakan hubungi admin.
```

---

## 📱 SEMUA INTERAKSI TEREKAM

### Via Pino Logger (bot.js)
```javascript
logger.info(`📩 Pesan dari ${sender} (${senderName}): ${incoming.slice(0, 100)}`);
logger.info('  → Rute: Laporan Kendala');
logger.info('  → Rute: Helpdesk Otomatis');
```

### Via Database (laporan)
Semua laporan formal tersimpan di tabel `laporan_kendala`:
- ID laporan
- Sender number
- Kategori
- Uraian
- Timestamp
- Status

### Via userReportCache
Track user yang sudah submit laporan (in-memory):
```javascript
userReportCache.set(senderNumber, {
  laporanId: 'LK-20260721-001',
  timestamp: Date.now()
});
```

---

## ✅ TESTING SCENARIOS

### Test Formal Response
```
User: "sinyal tidak stabil"
Bot:  "📶 PANDUAN MENGATASI KONEKSI TIDAK STABIL
       Terima kasih telah menghubungi kami..."
```

### Test Jam Kerja
```
User: "jam kerja"
Bot:  "⏰ INFORMASI JAM KERJA DAN ABSENSI
       Terima kasih telah menghubungi kami...
       Absen Masuk: 06:00 - 09:00 WITA..."
```

### Test Server Check Mention
```
User: "tidak bisa login"
Bot:  "🔐 PANDUAN MENGATASI MASALAH LOGIN
       Langkah 1: Cek Status Server
       Pastikan server PresKal sedang online..."
```

### Test Info App
```
User: "apa itu preskal"
Bot:  "📱 TENTANG APLIKASI PRESKAL
       ...
       Jam Kerja Absensi:
       • Absen Masuk: 06:00 - 09:00 WITA
       ...
       Gangguan Absensi?
       1️⃣ Cek status server terlebih dahulu..."
```

---

## 📦 FILES UPDATED

- `src/helpdeskHandler.js` (301 insertions, 30 deletions)
  - 7 existing responses updated
  - 1 new response (jam kerja)
  - Formal tone across all

---

## 🚀 DEPLOYMENT

```bash
cd /opt/hermes-bot
git pull origin main
pm2 restart hermes-bot
pm2 logs hermes-bot
```

Test dari user biasa untuk verifikasi tone formal.

---

## 🎯 SUMMARY

**Before:**
- Casual tone
- Direct to solution
- No server check mention
- No jam kerja info

**After:**
- ✅ Formal professional tone
- ✅ "Terima kasih telah menghubungi kami"
- ✅ Structured steps (Langkah 1, Langkah 2...)
- ✅ Server check first for relevant issues
- ✅ Jam kerja absensi (06:00-09:00, 15:00-18:00)
- ✅ Mon1-mon4 concept explained
- ✅ Disclaimer per instansi
- ✅ All interactions logged/tracked

**User Experience:**
- Lebih profesional
- Panduan lebih terstruktur
- Informasi jam kerja jelas
- Server check awareness
- Lebih mudah dipahami step-by-step

---

**✅ Formal response system aktif sejak commit 84c2282**
