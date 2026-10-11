# 🔐 SISTEM PRIVILEGE HERMES BOT

**Update:** 21 Juli 2026 02:42 WITA  
**Feature:** Admin Privilege Separation + Mandatory Report Flow

---

## 📋 DUA TIPE USER

### 1️⃣ **Privileged Admin** (6285246442982)

**Akses Penuh:**
- ✅ Semua perintah admin (`laporan preskal`, `status server`)
- ✅ Helpdesk assistance
- ✅ Tidak perlu submit laporan terlebih dahulu

**Commands:**
```
laporan preskal          # Statistik laporan
status server            # Status PresKal server
status bot               # Status bot
apa itu preskal          # Info aplikasi
sinyal tidak stabil      # Helpdesk
```

---

### 2️⃣ **Regular User** (Nomor WA lainnya)

**Flow Wajib:**

**A. Belum Submit Laporan:**
```
User → "sinyal tidak stabil"
Bot  → ❌ Template form wajib

"👋 Halo! Saya Hermes, asisten helpdesk PresKal.

Untuk menggunakan layanan helpdesk, silakan kirim 
laporan kendala terlebih dahulu dengan format berikut:

LAPORAN KENDALA APLIKASI
---------------------------------------
Kategori: Error / Permasalahan
Uraian Kendala: (jelaskan masalah Anda)

(Mohon tambahkan lampiran foto/screenshot jika perlu)"
```

**B. Setelah Submit Laporan:**
```
User → "LAPORAN KENDALA APLIKASI
        Kategori: Error
        Uraian: Tidak bisa login"
Bot  → ✅ Laporan diterima, ID: LK-20260721-001
       [User masuk ke cache]

User → "sinyal tidak stabil"
Bot  → ✅ Panduan mode offline (helpdesk aktif)
```

**Akses Setelah Laporan:**
- ✅ Helpdesk assistance (semua skenario)
- ✅ Info aplikasi (`apa itu preskal`)
- ❌ Admin commands (`laporan preskal`, `status server`)

---

## 🔧 KONFIGURASI

### Environment Variables

```env
# Admin yang dapat notifikasi
WA_ADMIN_NUMBER=6289613256502

# Admin dengan privilege penuh (akses semua command)
WA_PRIVILEGED_ADMIN=6285246442982
```

### In-Memory Cache

Bot menggunakan `Map()` untuk track user yang sudah submit laporan:

```javascript
userReportCache.set(senderNumber, {
  laporanId: 'LK-20260721-001',
  timestamp: Date.now()
});
```

**Karakteristik:**
- ✅ Cache di-reset saat bot restart
- ✅ User harus submit laporan ulang setelah bot restart
- ✅ Tidak perlu database tambahan

---

## 🎯 ALUR LENGKAP

### Skenario A: Admin Privileged

```
Admin (+6285246442982) → "laporan preskal"
                       ↓
         Check: isPrivilegedAdmin = TRUE
                       ↓
         Execute: Generate report
                       ↓
         Reply: Statistik lengkap
```

### Skenario B: User Baru (Belum Laporan)

```
User (+628123456789) → "sinyal tidak stabil"
                     ↓
       Check: isPrivilegedAdmin = FALSE
       Check: hasSubmittedReport = FALSE
                     ↓
       Reply: Template form wajib
       (Helpdesk BLOCKED)
```

### Skenario C: User Submit Laporan

```
User (+628123456789) → "LAPORAN KENDALA APLIKASI..."
                     ↓
       Parse & Save to DB
                     ↓
       Add to userReportCache
                     ↓
       Reply: Konfirmasi + ID
       Notify: Admin WA
```

### Skenario D: User Setelah Laporan

```
User (+628123456789) → "sinyal tidak stabil"
                     ↓
       Check: isPrivilegedAdmin = FALSE
       Check: hasSubmittedReport = TRUE ✅
                     ↓
       Execute: Helpdesk handler
                     ↓
       Reply: Panduan mode offline
```

### Skenario E: User Coba Admin Command

```
User (+628123456789) → "laporan preskal"
                     ↓
       Check: isPrivilegedAdmin = FALSE
                     ↓
       Reply: ⚠️ Perintah ini hanya untuk admin.
       (Command BLOCKED)
```

---

## 🧪 TESTING

### Test Admin Privilege

```bash
# Kirim dari +6285246442982
1. "status server" → ✅ Harus dapat status
2. "laporan preskal" → ✅ Harus dapat statistik
3. "sinyal lemah" → ✅ Harus dapat helpdesk
```

### Test User Flow

```bash
# Kirim dari +628123456789 (user baru)
1. "sinyal lemah" → ✅ Harus dapat form template
2. "LAPORAN KENDALA..." → ✅ Harus dapat ID laporan
3. "sinyal lemah" → ✅ Harus dapat helpdesk
4. "status server" → ✅ Harus blocked (admin only)
```

### Test Cache Persistence

```bash
# User submit laporan
1. Submit "LAPORAN KENDALA..." → ✅ Success

# Restart bot
pm2 restart hermes-bot

# User coba helpdesk
2. "sinyal lemah" → ✅ Harus dapat form template lagi
   (Cache reset, harus laporan ulang)
```

---

## 📊 COMPARISON

| Feature | Privileged Admin | Regular User (Belum Laporan) | Regular User (Sudah Laporan) |
|---------|------------------|------------------------------|------------------------------|
| Admin commands | ✅ | ❌ | ❌ |
| Helpdesk | ✅ | ❌ (form dulu) | ✅ |
| Info app | ✅ | ❌ (form dulu) | ✅ |
| Submit laporan | ✅ | ✅ | ✅ |
| Notif admin | ✅ (terima) | - | - |

---

## 🔒 SECURITY

### Privilege Validation

```javascript
const isPrivilegedAdmin = senderNumber === CONFIG.privilegedAdmin;
```

**Keamanan:**
- ✅ Validasi per pesan (tidak persist)
- ✅ Nomor WA exact match
- ✅ No bypass possible

### Cache Management

```javascript
userReportCache.set(senderNumber, { ... });
const hasSubmittedReport = userReportCache.has(senderNumber);
```

**Keamanan:**
- ✅ In-memory only (tidak exposed)
- ✅ Reset on restart (force re-report)
- ✅ No external manipulation

---

## 🚀 DEPLOYMENT

File yang diupdate:
- `src/bot.js` - Logic privilege + cache
- `.env.example` - Add WA_PRIVILEGED_ADMIN

**Deploy:**
```bash
cd /opt/hermes-bot
git pull origin main
nano .env  # Add WA_PRIVILEGED_ADMIN=6285246442982
pm2 restart hermes-bot
```

**Verify:**
```bash
pm2 logs hermes-bot
# Test dari kedua nomor
```

---

## 📞 CONTACTS

**Privileged Admin:** +6285246442982  
**Notification Admin:** +6289613256502  
**Support:** hanz.coolz83@gmail.com

---

**✅ Privilege system aktif sejak commit 6e2da83**
