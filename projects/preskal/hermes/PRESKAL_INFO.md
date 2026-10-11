# MANUAL INFO APLIKASI PRESKAL
## Panduan Lengkap untuk Hermes Bot & User

---

## 📱 APA ITU PRESKAL?

**PresKal** adalah aplikasi absensi berbasis web untuk pegawai **Balai Wilayah Sungai (BWS) Kalimantan V**.

**Fitur Utama:**
- ✅ Absen masuk/pulang dengan selfie & GPS
- ✅ Mode offline (tanpa internet)
- ✅ Monitoring kehadiran real-time
- ✅ Pengajuan dispensasi/izin/cuti
- ✅ Riwayat absensi lengkap
- ✅ Dashboard admin untuk monitoring

**Akses Aplikasi:**
- URL: https://preskal.hanzserver.online
- Mobile-first (dioptimalkan untuk HP)
- Bisa di browser desktop juga
- Butuh HTTPS untuk kamera & GPS

---

## 🚀 CARA MENGGUNAKAN PRESKAL

### 1️⃣ LOGIN

**Username:** NIK/NIP Anda (contoh: 198901010001)  
**Password:** Password yang diberikan admin

**Langkah:**
1. Buka https://preskal.hanzserver.online
2. Masukkan NIK/NIP di kolom Username
3. Masukkan Password
4. Klik "Masuk"

**Jika Lupa Password:**
1. Klik "Lupa Password" di halaman login
2. Masukkan NIK/NIP Anda
3. Kode pemulihan dikirim ke WhatsApp terdaftar
4. Masukkan kode (berlaku 5 menit)
5. Buat password baru (minimal 8 karakter)

⚠️ **Keamanan:**
- Setelah 5x salah password → akun dikunci 15 menit
- Jangan share password ke orang lain
- Logout setelah selesai (jika HP bersama)

---

### 2️⃣ ABSEN MASUK

**Waktu:** 06:00 - 09:00 WITA (bisa beda per instansi)

**Langkah:**
1. Login ke aplikasi
2. Pastikan GPS aktif & izin lokasi diberikan
3. Klik tombol "Absen Masuk"
4. Tunggu kamera terbuka
5. Ambil selfie (wajah menghadap kamera, pencahayaan cukup)
6. Tunggu proses validasi
7. Selesai! Konfirmasi muncul

**Syarat Absen Berhasil:**
- ✅ Lokasi dalam radius kantor (default 200m)
- ✅ Wajah terdeteksi jelas
- ✅ Sesuai jam absen masuk
- ✅ Belum absen hari ini
- ✅ Profil lengkap

---

### 3️⃣ ABSEN PULANG

**Waktu:** 15:00 - 18:00 WITA (bisa beda per instansi)

**Langkah:**
1. Klik tombol "Absen Pulang"
2. Proses sama dengan absen masuk
3. Selfie + GPS otomatis

**Catatan:**
- Harus sudah absen masuk dulu
- Tidak bisa absen pulang sebelum jam yang ditentukan

---

### 4️⃣ MODE OFFLINE (Tanpa Internet)

**Kapan Dipakai:**
- Sinyal lemah/tidak stabil
- Kuota habis
- Jaringan kantor bermasalah

**Cara Aktifkan:**
1. Buka aplikasi PresKal (pastikan dashboard muncul)
2. **Matikan paket data / WiFi**
3. Lakukan absensi seperti biasa
4. Data tersimpan **lokal** di browser
5. Nyalakan kembali koneksi
6. Buka aplikasi → data **otomatis sinkron** ke server

**Keuntungan:**
- Absensi tetap tercatat meski offline
- Data tidak hilang
- GPS & kamera tetap berfungsi

**Batasan:**
- GPS harus aktif **sebelum** offline
- Maksimal 10 absensi pending sinkron
- Harus online untuk lihat riwayat lengkap

---

### 5️⃣ RIWAYAT MONITORING

**Cara Akses:**
1. Login ke aplikasi
2. Klik menu "Riwayat Monitoring" (di dashboard)
3. Lihat daftar absensi terakhir

**Info yang Ditampilkan:**
- Tanggal & jam absen
- Jenis (masuk/pulang/monitoring)
- Lokasi (alamat atau koordinat GPS)
- Nama & NIK
- SNVT (jika diisi)

**Catatan:**
- Data tersimpan lokal di browser
- Maksimal 50 riwayat terakhir

---

### 6️⃣ PROFIL PEGAWAI

**Cara Lihat:**
1. Login → klik menu "Profil Saya"
2. Lihat data pegawai lengkap

**Data Profil:**
- Nama lengkap
- Username (NIK/NIP)
- Jabatan
- Status pegawai
- Lokasi kerja
- Koordinat kerja
- Radius absen (meter)

**Cara Ubah Profil:**
- **TIDAK BISA** diubah sendiri
- Hubungi **admin** untuk perubahan data
- Admin akan update di sistem

⚠️ **Profil tidak lengkap** → absen bisa ditolak!

---

### 7️⃣ PENGAJUAN KHUSUS (Dispensasi/Izin/Cuti)

**Jenis Pengajuan:**
- Dispensasi (terlambat, pulang cepat)
- Izin (sakit, urusan keluarga)
- Cuti (tahunan, besar, dll)

**Cara Ajukan:**
1. Login → menu "Pengajuan Khusus"
2. Pilih jenis pengajuan
3. Isi formulir:
   - Tanggal mulai
   - Tanggal selesai (jika lebih dari 1 hari)
   - Alasan detail
   - Upload bukti (opsional: surat dokter, dll)
4. Submit
5. Tunggu review admin

**Status Pengajuan:**
- **Pending** → menunggu review admin
- **Approved** → disetujui, bisa absen khusus
- **Rejected** → ditolak, ada alasan dari admin

**Notifikasi:**
- Update status dikirim via WhatsApp (jika tersedia)
- Atau cek di menu "Status Pengajuan"

---

## 🔧 TROUBLESHOOTING - MASALAH UMUM

### ❌ TIDAK BISA LOGIN

**Penyebab & Solusi:**

1. **Username salah**
   - Pastikan pakai NIK/NIP (bukan nama)
   - Tidak ada spasi di awal/akhir
   - Contoh benar: `198901010001`

2. **Password salah**
   - Cek Caps Lock tidak aktif
   - Tidak ada spasi di awal/akhir
   - Jika lupa → klik "Lupa Password"

3. **Akun dikunci (5x salah)**
   - Tunggu 15 menit
   - Atau hubungi admin untuk unlock

4. **Koneksi internet bermasalah**
   - Cek sinyal/WiFi
   - Refresh halaman (Ctrl+R)
   - Coba browser lain

---

### 📷 KAMERA TIDAK BERFUNGSI

**Penyebab & Solusi:**

1. **Izin kamera belum diberikan**
   - Android: Settings → Apps → Browser → Permissions → Camera → Allow
   - iOS: Settings → Privacy → Camera → Browser → Enable
   - Desktop: Browser muncul popup "Allow camera" → klik Allow

2. **HTTPS tidak aktif**
   - Pastikan URL: **https://**preskal.hanzserver.online
   - HTTP (tanpa S) → kamera tidak bisa diakses browser

3. **Browser cache masalah**
   - Hard refresh: **Ctrl+Shift+R** (Windows/Linux)
   - Atau buka mode Incognito/Private

4. **Kamera dipakai aplikasi lain**
   - Tutup aplikasi kamera lain
   - Restart browser

5. **Browser tidak support**
   - Gunakan Chrome ✅ (paling recommended)
   - Firefox ✅
   - Edge ✅
   - Safari (iOS) ⚠️ (kadang bermasalah)

---

### 📍 GPS TIDAK AKURAT / LOKASI SALAH

**Penyebab & Solusi:**

1. **GPS mode tidak High Accuracy**
   - Android: Settings → Location → Mode → **High Accuracy**
   - iOS: Settings → Privacy → Location Services → **ON**
   - iOS: App → Settings → Location → **Precise Location ON**

2. **Menggunakan GPS palsu (Fake GPS)**
   - Nonaktifkan semua app **Mock Location**
   - Sistem otomatis deteksi → **absen ditolak**
   - Uninstall app Fake GPS

3. **Di dalam gedung / beton tebal**
   - GPS butuh sinyal satelit
   - Pindah ke area lebih terbuka (dekat jendela)
   - Atau keluar sebentar

4. **Izin lokasi browser belum diberikan**
   - Browser muncul popup "Allow location" → klik **Allow**
   - Atau cek Settings → Privacy → Location

5. **WiFi scanning OFF**
   - Aktifkan WiFi (meski tidak connect internet)
   - WiFi scanning bantu akurasi GPS di dalam ruangan

---

### ⚠️ ABSEN DITOLAK

**Kemungkinan Penyebab:**

1. **❌ Lokasi di luar radius**
   - Jarak Anda > radius absen yang diizinkan (default 200m)
   - Solusi: Pindah lebih dekat ke lokasi kerja
   - Atau hubungi admin untuk perluas radius

2. **❌ Wajah tidak terdeteksi**
   - Pencahayaan kurang → cari tempat lebih terang
   - Wajah tidak menghadap kamera → posisi ulang
   - Pakai masker/kacamata hitam/topi → lepas
   - Solusi: Ulangi selfie dengan kondisi lebih baik

3. **❌ Di luar jam absen**
   - Absen masuk: 06:00 - 09:00 WITA
   - Absen pulang: 15:00 - 18:00 WITA
   - (Jam bisa beda per instansi)
   - Solusi: Tunggu sampai jam yang ditentukan
   - Jika terlambat → ajukan dispensasi

4. **❌ Sudah absen hari ini**
   - Sistem tidak izinkan duplikat
   - Cek riwayat monitoring
   - Jika belum absen tapi dibilang sudah → hubungi admin

5. **❌ Profil belum lengkap**
   - Cek menu "Profil Saya"
   - Jika ada yang kosong (jabatan, lokasi, dll)
   - Hubungi admin untuk melengkapi

6. **❌ Menggunakan Fake GPS**
   - Sistem deteksi mock location
   - Nonaktifkan semua app GPS palsu

---

### 📶 KONEKSI TIDAK STABIL

**Solusi:**

1. **Gunakan Mode Offline** (lihat panduan di atas)
2. Pindah ke area sinyal lebih baik
3. Ganti ke WiFi kantor (jika tersedia)
4. Tutup aplikasi lain yang pakai bandwidth
5. Restart HP jika koneksi benar-benar mati

---

### 🔄 APLIKASI LEMOT / FREEZE

**Solusi:**

1. **Clear cache browser**
   - Chrome: Settings → Privacy → Clear browsing data
   - Pilih "Cached images and files"
   - Time range: "All time"
   - Clear

2. **Hard refresh**
   - **Ctrl+Shift+R** (Windows/Linux)
   - **Cmd+Shift+R** (Mac)

3. **Restart browser**
   - Tutup semua tab
   - Buka ulang browser

4. **Update browser**
   - Pastikan pakai versi terbaru
   - Chrome/Firefox auto-update biasanya

5. **Restart HP**
   - Jika masih lemot setelah semua cara

---

### 🕐 ABSEN TIDAK MUNCUL DI RIWAYAT

**Penyebab & Solusi:**

1. **Masih pending sinkron**
   - Cek "Sinkronisasi tertunda" di dashboard
   - Pastikan koneksi internet aktif
   - Buka aplikasi → tunggu 1-2 menit

2. **Absen gagal (tidak ada konfirmasi sukses)**
   - Cek notifikasi di aplikasi
   - Jika tidak ada konfirmasi → absen belum tercatat
   - Ulangi absensi

3. **Cache browser**
   - Hard refresh: **Ctrl+Shift+R**
   - Atau buka mode Incognito

4. **Database delay**
   - Tunggu 5-10 menit
   - Refresh halaman riwayat

5. **Bug sistem**
   - Screenshot bukti absen (jika ada)
   - Lapor ke admin dengan format laporan

---

## 🔐 KEAMANAN & PRIVASI

### Data yang Dikumpulkan:
- Foto selfie (untuk validasi wajah)
- Koordinat GPS (untuk validasi lokasi)
- Waktu absen (timestamp server)
- Informasi perangkat (browser, OS)

### Keamanan:
- ✅ Komunikasi terenkripsi (HTTPS)
- ✅ Password di-hash (tidak tersimpan plaintext)
- ✅ Session token expire otomatis
- ✅ Brute-force protection (lock setelah 5x salah)

### Privasi:
- Data hanya diakses admin & pegawai terkait
- Tidak dibagikan ke pihak ketiga
- Foto selfie tersimpan aman di server internal

---

## 👥 FITUR KHUSUS ADMIN

### Dashboard Admin:
- Monitoring kehadiran real-time
- Lihat status semua pegawai
- Review pengajuan khusus
- Kelola data pegawai
- Export laporan absensi
- Pengaturan institusi (jam kerja, radius, dll)

### Approval Pengajuan:
- Review dispensasi/izin/cuti
- Approve atau reject dengan alasan
- Notifikasi otomatis ke pemohon

### Manajemen User:
- Tambah/edit/hapus pegawai
- Reset password user
- Ubah profil pegawai
- Set koordinat & radius kerja per pegawai

---

## 📞 HUBUNGI ADMIN

**Jika masalah tidak bisa diselesaikan sendiri:**

1. **WhatsApp Admin:** wa.me/6289613256502
2. **Lapor via Bot Hermes** (WhatsApp ini)
   - Gunakan format laporan:
   ```
   LAPORAN KENDALA APLIKASI
   ---------------------------------------
   Kategori: Error / Permasalahan
   Uraian Kendala: (jelaskan detail masalah)
   ```
3. **Screenshot error** sangat membantu admin troubleshoot

---

## 📋 FAQ (Pertanyaan Sering Ditanya)

**Q: Bisa pakai aplikasi Android?**  
A: PresKal adalah web app, buka di browser HP. Tidak perlu install dari Play Store.

**Q: Bisa absen dari desktop/laptop?**  
A: Bisa, tapi pastikan ada webcam untuk selfie & browser support GPS.

**Q: Absen pulang lupa, bisa absen keesokan harinya?**  
A: Tidak bisa. Ajukan dispensasi ke admin jika lupa absen.

**Q: Bisa absen untuk orang lain?**  
A: Tidak. Setiap pegawai harus absen sendiri (selfie + GPS).

**Q: Data absen hilang setelah ganti HP?**  
A: Riwayat lokal hilang, tapi data di server tetap aman. Login ulang di HP baru.

**Q: Bisa ubah koordinat kerja sendiri?**  
A: Tidak. Hanya admin yang bisa ubah koordinat & radius kerja.

**Q: Lupa username (NIK/NIP)?**  
A: Hubungi admin atau cek kartu pegawai/SK.

**Q: Aplikasi butuh update?**  
A: Web app auto-update. Refresh browser (Ctrl+Shift+R) untuk versi terbaru.

**Q: Bisa pakai tanpa kamera (absen tanpa selfie)?**  
A: Tidak. Selfie wajib untuk validasi kehadiran.

**Q: Bisa pakai tanpa GPS?**  
A: Tidak. GPS wajib untuk validasi lokasi.

**Q: Absen di luar kantor (WFH / dinas luar)?**  
A: Ajukan pengajuan khusus ke admin terlebih dahulu.

---

## 🆘 KODE ERROR UMUM

| Kode | Arti | Solusi |
|------|------|--------|
| `AUTH_001` | Session expired | Login ulang |
| `AUTH_002` | Invalid credentials | Cek username & password |
| `AUTH_003` | Account locked | Tunggu 15 menit atau hubungi admin |
| `GPS_001` | Location unavailable | Aktifkan GPS & izin lokasi |
| `GPS_002` | Mock location detected | Nonaktifkan Fake GPS |
| `GPS_003` | Out of radius | Pindah lebih dekat ke kantor |
| `CAMERA_001` | Camera permission denied | Berikan izin kamera di browser |
| `CAMERA_002` | Camera unavailable | Cek kamera tidak dipakai app lain |
| `FACE_001` | Face not detected | Ulangi selfie dengan pencahayaan lebih baik |
| `TIME_001` | Outside attendance hours | Absen sesuai jam kerja |
| `DUP_001` | Already attended today | Sudah absen hari ini |
| `PROFILE_001` | Incomplete profile | Hubungi admin untuk lengkapi profil |
| `DB_001` | Database error | Coba lagi atau hubungi admin |
| `NET_001` | Network error | Cek koneksi internet |

---

## 📚 ISTILAH PENTING

- **NIK/NIP:** Nomor Induk Karyawan/Pegawai (username untuk login)
- **SNVT:** Satuan Non Vertikal Tertentu
- **BWS:** Balai Wilayah Sungai
- **GPS:** Global Positioning System (sistem lokasi satelit)
- **Mock Location:** GPS palsu/simulasi lokasi
- **Session:** Sesi login (expire otomatis setelah beberapa waktu)
- **Radius Absen:** Jarak maksimal dari titik kantor untuk bisa absen
- **Dispensasi:** Izin khusus (terlambat, pulang cepat, dll)
- **RLS:** Row Level Security (keamanan database)
- **HTTPS:** Secure HTTP (komunikasi terenkripsi)

---

## 🔄 UPDATE & VERSI

**Versi Terbaru:** 2.0.0  
**Tanggal:** 21 Juli 2026  
**Platform:** Web (Browser)  
**Server:** https://preskal.hanzserver.online  
**Port:** 22999 (internal)

**Changelog:**
- ✅ Mode offline support
- ✅ Face detection validation
- ✅ GPS accuracy improvement
- ✅ Admin dashboard enhancement
- ✅ Special attendance request flow
- ✅ WhatsApp bot integration (Hermes)

---

## 📖 KESIMPULAN

**PresKal** adalah sistem absensi modern berbasis web yang:
- ✅ Mudah digunakan (akses via browser HP)
- ✅ Aman (selfie + GPS validation)
- ✅ Fleksibel (mode offline support)
- ✅ Transparan (riwayat lengkap)

**Jika ada masalah:**
1. Cek troubleshooting guide di atas
2. Tanya bot Hermes (WhatsApp ini)
3. Lapor ke admin jika masih belum selesai

---

**Hermes Bot siap membantu 24/7!** 🤖
