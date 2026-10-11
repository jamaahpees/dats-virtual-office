// ============================================================
// Hermes - Helpdesk Handler
// Automated responses for common user queries about PresKal app
// ============================================================

/**
 * Knowledge base untuk helpdesk otomatis.
 * Setiap entry punya:
 * - triggers: array kata kunci yang memicu respons ini
 * - response: teks respons
 * - priority: prioritas (higher = more specific match)
 */
const knowledgeBase = [
  {
    triggers: ['sinyal', 'sinyal lemah', 'sinyal buruk', 'koneksi', 'koneksi tidak stabil',
               'jaringan', 'internet', 'paket data', 'offline', 'mode offline',
               'sinyal hilang', 'sinyal jelek', 'jaringan lemah', 'jaringan buruk'],
    priority: 2,
    category: 'Koneksi',
    response: `📶 *PANDUAN MENGATASI KONEKSI TIDAK STABIL*

Terima kasih telah menghubungi kami. Berikut panduan untuk mengatasi masalah koneksi:

*Langkah 1: Cek Status Server*
Pastikan server PresKal sedang online. Jika Anda menerima pesan "Server Offline", harap tunggu atau laporkan ke admin.

*Langkah 2: Gunakan Fitur Mode Offline*
Jika koneksi internet Anda tidak stabil, Anda dapat menggunakan fitur offline:

1️⃣ Buka aplikasi PresKal hingga halaman dashboard muncul
2️⃣ *Matikan paket data atau WiFi Anda*
3️⃣ Lakukan proses absensi seperti biasa
4️⃣ Data akan tersimpan secara lokal di browser
5️⃣ Nyalakan kembali koneksi internet
6️⃣ Data akan otomatis tersinkronisasi ke server

*Informasi Penting:*
• GPS harus sudah aktif sebelum mematikan koneksi
• Kamera tetap dapat digunakan dalam mode offline
• Maksimal 10 absensi dapat menunggu sinkronisasi
• Pastikan kembali online agar data tersinkron

Jika masalah berlanjut, silakan laporkan dengan format laporan kendala.`,
  },

  // ─── Login ──────────────────────────────────────────────
  {
    triggers: ['login', 'masuk', 'log in', 'sign in', 'salah password', 'lupa password',
               'lupa kata sandi', 'lupa sandi', 'gagal login', 'tidak bisa login',
               'tidak bisa masuk', 'gagal masuk', 'password salah', 'username salah'],
    priority: 2,
    response: `🔐 *PANDUAN MENGATASI MASALAH LOGIN*

Terima kasih telah menghubungi kami. Berikut panduan untuk mengatasi masalah login:

*Langkah 1: Cek Status Server*
Pastikan server PresKal sedang online. Jika server offline, harap tunggu pemulihan atau laporkan ke admin.

*Langkah 2: Periksa Username dan Password*
• Username adalah *NIK/NIP* Anda (bukan nama)
• Pastikan tidak ada spasi di awal atau akhir
• Periksa tombol *Caps Lock* tidak aktif
• Contoh username yang benar: 198901010001

*Langkah 3: Lupa Password*
Jika Anda lupa password:
1️⃣ Klik tombol *"Lupa Password"* di halaman login
2️⃣ Masukkan *username* (NIK/NIP) Anda
3️⃣ *Kode pemulihan* akan dikirim ke WhatsApp terdaftar
4️⃣ Masukkan kode tersebut dan buat password baru (minimal 8 karakter)

*Informasi Keamanan:*
⚠️ Setelah 5 kali gagal login, akun akan dikunci selama 15 menit sebagai langkah keamanan.

Jika masih mengalami kendala, silakan hubungi admin atau kirim laporan kendala.`,
  },

  // ─── Kamera ───────────────────────────────────────────────
  {
    triggers: ['kamera', 'camera', 'selfie', 'foto', 'tidak ada kamera',
               'kamera tidak berfungsi', 'kamera error', 'kamera gelap',
               'kamera tidak muncul', 'kamera tidak bisa dipakai'],
    priority: 2,
    category: 'Kamera',
    response: `📷 *PANDUAN MENGATASI KAMERA TIDAK BERFUNGSI*

Terima kasih telah menghubungi kami. Berikut langkah-langkah penyelesaian:

*Langkah 1: Periksa Izin Kamera Browser*
• Buka *Settings > Privacy > Camera* di perangkat Anda
• Pastikan izin kamera untuk browser Anda dalam status *Aktif*
• Refresh halaman aplikasi PresKal setelah mengaktifkan

*Langkah 2: Pastikan Menggunakan HTTPS*
• URL yang benar: *https://preskal.hanzserver.online*
• Jika tanpa "https", kamera tidak akan berfungsi karena kebijakan keamanan browser

*Langkah 3: Bersihkan Cache Browser*
• Tekan *Ctrl+Shift+R* (Windows/Linux) atau *Cmd+Shift+R* (Mac) untuk hard refresh
• Atau buka aplikasi dalam mode *Incognito/Private browsing*

*Langkah 4: Coba Browser Lain*
Browser yang direkomendasikan:
• Google Chrome ✅ (paling stabil)
• Mozilla Firefox ✅
• Microsoft Edge ✅

*Langkah 5: Perangkat Mobile*
Pastikan tidak ada aplikasi kamera lain yang sedang aktif di latar belakang.

Jika masalah berlanjut, silakan kirim laporan kendala dengan menyertakan screenshot pesan error.`,
  },

  // ─── GPS ──────────────────────────────────────────────────
  {
    triggers: ['gps', 'lokasi', 'lokasi tidak akurat', 'posisi', 'koordinat',
               'maps', 'peta', 'lokasi salah', 'gps error', 'gps tidak berfungsi',
               'gps lemah', 'gps tidak akurat', 'mock location', 'fake gps'],
    priority: 2,
    category: 'GPS',
    response: `📍 *PANDUAN MENGATASI GPS TIDAK AKURAT*

Terima kasih telah menghubungi kami. Berikut langkah-langkah penyelesaian:

*Langkah 1: Aktifkan High Accuracy GPS*
• Android: Settings > Location > Mode > *High Accuracy*
• iPhone: Settings > Privacy > Location > *Precise Location ON*

*Langkah 2: Nonaktifkan GPS Palsu*
⚠️ Sistem akan otomatis mendeteksi dan menolak absensi jika menggunakan:
• Mock Location / Fake GPS apps
• GPS spoofing tools
Harap nonaktifkan semua aplikasi tersebut.

*Langkah 3: Posisi di Area Terbuka*
• GPS memerlukan sinyal satelit yang baik
• Akurasi akan menurun jika berada di dalam gedung atau area tertutup
• Cobalah mendekati jendela atau area terbuka

*Langkah 4: Izin Lokasi Browser*
• Pastikan browser memiliki izin *"Allow Location"*
• Pilih *"While using the app"* (bukan "Deny")
• Refresh halaman setelah mengaktifkan

*Langkah 5: Aktifkan WiFi Scanning*
Mengaktifkan WiFi (meski tidak terkoneksi internet) dapat membantu meningkatkan akurasi GPS di dalam ruangan.

*Informasi Radius Absen:*
• Radius default: 200 meter dari titik lokasi kerja
• Jika Anda berada di luar radius, absensi akan ditolak
• Untuk penyesuaian radius, silakan hubungi admin

Jika masalah berlanjut, silakan kirim laporan kendala.`,
  },

  // ─── Absen Ditolak ───────────────────────────────────────
  {
    triggers: ['ditolak', 'reject', 'gagal absen', 'tidak bisa absen',
               'absen ditolak', 'absen gagal', 'tidak bisa presensi',
               'absen tidak masuk', 'gagal presensi', 'presensi ditolak'],
    priority: 2,
    category: 'Absen',
    response: `⚠️ *PENYEBAB ABSEN DITOLAK DAN SOLUSINYA*

Terima kasih telah menghubungi kami. Berikut kemungkinan penyebab dan solusi:

*1. Lokasi di Luar Radius Kerja* ❌
   Jarak Anda melebihi radius absen yang diizinkan.
   ✅ Solusi: Pindah lebih dekat ke lokasi kerja atau hubungi admin untuk penyesuaian radius.

*2. Wajah Tidak Terdeteksi* ❌
   Sistem tidak dapat mendeteksi wajah Anda dengan jelas.
   ✅ Solusi:
   • Pastikan pencahayaan cukup terang
   • Posisikan wajah menghadap kamera dengan jelas
   • Lepas masker, kacamata hitam, atau topi
   • Ulangi proses selfie

*3. Di Luar Jam Absen* ❌
   Absensi dilakukan di luar jam yang ditentukan.
   ✅ Jadwal Absen (minimal jam kerja):
   
   *Absen Masuk:* 06:00 - 09:00 WITA
   *Absen Pulang:* 15:00 - 18:00 WITA
   
   ⚠️ Catatan: Jam dapat berbeda per instansi. Hubungi admin untuk informasi jam kerja spesifik Anda.
   
   Jika terlambat absen, silakan ajukan *dispensasi* melalui menu Pengajuan Khusus.

*4. Sudah Absen Hari Ini* ❌
   Sistem tidak mengizinkan duplikasi absensi.
   ✅ Solusi: Cek riwayat monitoring untuk memastikan status absen hari ini.

*5. Profil Belum Lengkap* ❌
   Data profil pegawai belum dilengkapi dengan benar.
   ✅ Solusi: Hubungi admin untuk melengkapi data profil (jabatan, lokasi kerja, dll).

*6. Menggunakan Fake GPS* ❌
   Sistem mendeteksi penggunaan GPS palsu.
   ✅ Solusi: Nonaktifkan semua aplikasi mock location atau GPS spoofing.

*Informasi Tambahan:*
Cek detail pesan error di notifikasi aplikasi untuk mengetahui penyebab spesifik. Jika masih bingung, silakan kirim screenshot error dengan format laporan kendala.`,
  },

  // ─── Info Jam Kerja ──────────────────────────────────────
  {
    triggers: ['jam kerja', 'jam absen', 'jam masuk', 'jam pulang', 'jadwal absen',
               'kapan absen', 'waktu absen', 'schedule'],
    priority: 2,
    category: 'JamKerja',
    response: `⏰ *INFORMASI JAM KERJA DAN ABSENSI*

Terima kasih telah menghubungi kami. Berikut informasi jadwal absensi:

*Jam Absen Masuk:*
📍 Rentang waktu: *06:00 - 09:00 WITA*
✅ Pastikan absen dalam rentang waktu ini

*Jam Absen Pulang:*
📍 Rentang waktu: *15:00 - 18:00 WITA*
✅ Pastikan absen dalam rentang waktu ini

*Minimal Jam Kerja:*
Sistem mencatat jam kerja Anda berdasarkan:
• Jam masuk (mon1)
• Jam istirahat keluar (mon2)
• Jam istirahat masuk (mon3)
• Jam pulang (mon4)

⚠️ *Catatan Penting:*
• Jadwal jam kerja dapat berbeda per instansi/unit kerja
• Untuk informasi jam kerja spesifik unit Anda, silakan hubungi admin atau bagian kepegawaian
• Jika terlambat atau perlu pulang lebih awal, ajukan *dispensasi* melalui menu Pengajuan Khusus

*Keterlambatan atau Keperluan Khusus:*
Jika Anda tidak dapat absen sesuai jadwal, gunakan fitur *Pengajuan Khusus* di aplikasi untuk:
• Dispensasi terlambat
• Izin pulang cepat
• Izin sakit
• Cuti

Pengajuan akan di-review oleh admin dan Anda akan menerima notifikasi status persetujuan.`,
  },

  // ─── Profil ─────────────────────────────────────────────
  {
    triggers: ['profil', 'profile', 'data pegawai', 'update profil',
               'ubah profil', 'edit profil', 'data diri', 'jabatan',
               'nik', 'nip', 'data tidak lengkap'],
    priority: 1,
    category: 'Profil',
    response: `👤 *INFORMASI PROFIL PEGAWAI*

Terima kasih telah menghubungi kami. Berikut informasi mengenai profil pegawai:

*Data Profil yang Diperlukan:*
• Nama lengkap
• NIK/NIP
• Jabatan
• Status pegawai
• Lokasi kerja
• Koordinat lokasi kerja
• Radius absen

*Cara Melihat Profil:*
1️⃣ Login ke aplikasi PresKal
2️⃣ Buka menu *"Profil Saya"* di dashboard
3️⃣ Periksa kelengkapan data Anda

*Cara Mengubah Data Profil:*
⚠️ Anda *tidak dapat* mengubah data profil sendiri.
✅ Untuk perubahan data profil, silakan hubungi *admin* atau bagian kepegawaian dengan menyampaikan:
• Data yang perlu diubah
• Alasan perubahan
• Dokumen pendukung (jika diperlukan)

*Dampak Profil Tidak Lengkap:*
❌ Absensi dapat ditolak sistem
❌ Akses fitur terbatas
❌ Data tidak tersinkronisasi dengan benar

Pastikan profil Anda lengkap agar sistem absensi berjalan lancar. Untuk bantuan lebih lanjut, hubungi admin: wa.me/6289613256502`,
  },
];

✅ *Keuntungan:*
• Absensi tetap tercatat meski offline
• Data tidak hilang / hilang
• Sinkron otomatis saat online

⚠️ *Catatan Penting:*
• GPS harus aktif *sebelum* offline
• Kamera tetap berfungsi tanpa internet
• Maksimal 10x absen pending sinkronisasi
• Setelah online, buka aplikasi agar sinkron berjalan`,
  },

  // ─── Login ──────────────────────────────────────────────
  {
    triggers: ['login', 'masuk', 'log in', 'sign in', 'salah password', 'lupa password',
               'lupa kata sandi', 'lupa sandi', 'gagal login', 'tidak bisa login',
               'tidak bisa masuk', 'gagal masuk', 'password salah', 'username salah'],
    priority: 2,
    response: `🔐 *SOLUSI MASALAH LOGIN*

*Jika Username/Password Salah:*
1️⃣ Pastikan tidak ada *spasi* di awal/akhir
2️⃣ Cek *Caps Lock* tidak aktif
3️⃣ Username = *NIK/NIP* Anda (bukan nama)

*Jika Lupa Password:*
1️⃣ Klik *"Lupa Password"* di halaman login
2️⃣ Masukkan *username* (NIK/NIP)
3️⃣ *Kode pemulihan* dikirim ke WA terdaftar
4️⃣ Masukkan kode & buat *password baru*

*Masih gagal?*
Hubungi admin: wa.me/6289613256502

⚠️ *Keamanan:*
Setelah 5x gagal login, akun dikunci 15 menit untuk mencegah brute force.`,
  },

  // ─── Pemulihan Password ─────────────────────────────────
  {
    triggers: ['reset password', 'ganti password', 'ubah password', 'recovery',
               'kode pemulihan', 'reset sandi', 'lupa akun', 'tidak bisa masuk'],
    priority: 1,
    response: `🔑 *PEMULIHAN PASSWORD*

Ikuti langkah berikut:

1️⃣ Buka https://preskal.hanzserver.online
2️⃣ Klik *"Lupa Password"*
3️⃣ Masukkan *username* (NIK/NIP Anda)
4️⃣ Cek WhatsApp untuk kode pemulihan
5️⃣ Masukkan kode di aplikasi
6️⃣ Buat *password baru* (min. 8 karakter)

✅ Selesai! Login dengan password baru.

⏱️ Kode berlaku 5 menit.
❌ Jika kode kadaluarsa, ulangi langkah 2-3.`,
  },

  // ─── Kamera ───────────────────────────────────────────────
  {
    triggers: ['kamera', 'camera', 'selfie', 'foto', 'tidak ada kamera',
               'kamera tidak berfungsi', 'kamera error', 'kamera gelap',
               'kamera tidak muncul', 'kamera tidak bisa dipakai'],
    priority: 2,
    response: `📷 *SOLUSI KAMERA TIDAK BERFUNGSI*

*Langkah-langkah:*

1️⃣ *Izin Browser*
   • Settings > Privacy > Camera
   • Aktifkan izin untuk browser Anda
   • Refresh halaman PresKal

2️⃣ *HTTPS Diperlukan*
   • Pastikan URL: *https://preskal.hanzserver.online*
   • HTTP (tanpa S) *tidak bisa* akses kamera

3️⃣ *Clear Cache*
   • Tekan *Ctrl+Shift+R* (hard refresh)
   • Atau buka di mode *Incognito/Private*

4️⃣ *Coba Browser Lain*
   • Chrome ✅ (recommended)
   • Firefox ✅
   • Edge ✅

5️⃣ *Perangkat HP*
   • Pastikan tidak ada app kamera lain yang aktif

Masih bermasalah? Kirim laporan dengan format:
LAPORAN KENDALA APLIKASI`,
  },

  // ─── GPS ──────────────────────────────────────────────────
  {
    triggers: ['gps', 'lokasi', 'lokasi tidak akurat', 'posisi', 'koordinat',
               'maps', 'peta', 'lokasi salah', 'gps error', 'gps tidak berfungsi',
               'gps lemah', 'gps tidak akurat', 'mock location', 'fake gps'],
    priority: 2,
    response: `📍 *SOLUSI GPS TIDAK AKURAT*

*Pastikan:*

1️⃣ *High Accuracy GPS*
   Android: Settings > Location > Mode > *High Accuracy*
   iPhone: Settings > Privacy > Location > *Precise Location* ON

2️⃣ *Tidak Menggunakan GPS Palsu*
   • Nonaktifkan *Mock Location* / *Fake GPS*
   • Sistem otomatis deteksi & *tolak* absen

3️⃣ *Di Area Terbuka*
   • GPS butuh sinyal satelit
   • Akurasi turun di dalam gedung/beton

4️⃣ *Izin Lokasi Browser*
   • Aktifkan *"Allow Location"*
   • Pilih *"While using the app"* (bukan "Deny")

5️⃣ *Aktifkan WiFi (meski tanpa internet)*
   • WiFi scanning membantu akurasi GPS di dalam ruangan

⚠️ *Radius Absen:*
• Default: 200m dari titik kerja
• Admin bisa mengubah radius per pegawai`,
  },

  // ─── Absen Ditolak ───────────────────────────────────────
  {
    triggers: ['ditolak', 'reject', 'gagal absen', 'tidak bisa absen',
               'absen ditolak', 'absen gagal', 'tidak bisa presensi',
               'absen tidak masuk', 'gagal presensi', 'presensi ditolak'],
    priority: 2,
    response: `⚠️ *PENYEBAB ABSEN DITOLAK*

*Kemungkinan penyebab & solusi:*

1️⃣ ❌ *Lokasi di Luar Radius*
   Jarak Anda > radius absen
   ✅ Pindah ke lokasi kerja / hubungi admin

2️⃣ ❌ *Wajah Tidak Terdeteksi*
   ✅ Cukup pencahayaan, hadap kamera
   ✅ Lepas masker/kacamata hitam/topi

3️⃣ ❌ *Di Luar Jam Absen*
   ✅ Absen masuk: 06:00 - 09:00
   ✅ Absen pulang: 15:00 - 18:00
   (bisa berbeda per instansi)

4️⃣ ❌ *Sudah Absen Hari Ini*
   ✅ Sistem tidak mengizinkan duplikat

5️⃣ ❌ *Profil Belum Lengkap*
   ✅ Hubungi admin untuk melengkapi data

6️⃣ ❌ *Menggunakan Fake GPS*
   ✅ Nonaktifkan mock location

📱 Cek notifikasi di aplikasi untuk detail error.
Jika masih bingung, kirim screenshot dengan format laporan.`,
  },

  // ─── Profil ─────────────────────────────────────────────
  {
    triggers: ['profil', 'profile', 'data pegawai', 'update profil',
               'ubah profil', 'edit profil', 'data diri', 'jabatan',
               'nik', 'nip', 'data tidak lengkap'],
    priority: 1,
    response: `👤 *PROFIL PEGAWAI*

*Data yang perlu dilengkapi:*
• Nama lengkap
• NIK/NIP
• Jabatan
• Status pegawai
• Lokasi kerja
• Radius absen

*Cara update:*
1️⃣ Buka menu *Profil* di aplikasi
2️⃣ Cek data yang masih kosong
3️⃣ Hubungi *admin* untuk perubahan data
4️⃣ Admin akan update di sistem

⚠️ *Profil tidak lengkap* bisa menyebabkan:
• Absen ditolak
• Fitur terbatas
• Data tidak sinkron

Hubungi admin: wa.me/6289613256502`,
  },
];

/**
 * Normalize text for matching: lowercase, remove extra spaces.
 * @param {string} text
 * @returns {string}
 */
function normalize(text) {
  return text.toLowerCase().replace(/\s+/g, ' ').trim();
}

/**
 * Check if a trigger keyword matches the incoming message.
 * @param {string} message - Normalized user message
 * @param {string} trigger - Trigger keyword/phrase
 * @returns {boolean}
 */
function matchTrigger(message, trigger) {
  const normTrigger = normalize(trigger);
  // Exact match or contained in message
  if (message === normTrigger) return true;
  if (message.includes(normTrigger)) return true;
  return false;
}

/**
 * Main helpdesk handler - finds best matching response for user query.
 *
 * @param {string} message - Raw user message from WhatsApp
 * @param {string} sender - Sender WhatsApp ID
 * @param {string} senderName - Sender display name
 * @returns {Promise<{ reply: string, escalate: boolean }|null>}
 */
export async function helpdeskHandler(message, sender, senderName) {
  const normalized = normalize(message);

  const escalationTriggers = [
    'masih belum bisa', 'tetap tidak bisa', 'tidak berhasil', 'gagal terus',
    'sudah coba', 'sudah dicoba', 'masih error', 'masih gagal',
    'tidak membantu', 'tidak solve', 'tidak terselesaikan',
    'butuh bantuan admin', 'tolong hubungi admin', 'minta bantuan langsung',
  ];

  const shouldEscalate = escalationTriggers.some(trigger => normalized.includes(trigger));

  // ─── Cara Lapor ──────────────────────────────────────────
  if (normalized.includes('cara lapor') || normalized.includes('format laporan')
      || normalized.includes('contoh laporan') || normalized.includes('template')) {
    return {
      reply: `📋 *PANDUAN FORMAT LAPORAN KENDALA*

Terima kasih telah menghubungi Helpdesk PresKal.

Silakan gunakan format berikut untuk melaporkan kendala. Copy dan isi dengan masalah yang Anda alami:

━━━━━━━━━━━━━━━━━━━━━━
LAPORAN KENDALA APLIKASI
---------------------------------------
Kategori: Error / Permasalahan / Saran / Lainnya
Uraian Kendala: Izin menyampaikan, ada kendala pada (jelaskan masalah Anda dengan detail)

(Mohon tambahkan lampiran foto/screenshot jika perlu)
━━━━━━━━━━━━━━━━━━━━━━

*Contoh Laporan:*
━━━━━━━━━━━━━━━━━━━━━━
LAPORAN KENDALA APLIKASI
---------------------------------------
Kategori: Error
Uraian Kendala: Izin menyampaikan, ada kendala pada saat absen masuk, setelah scan wajah muncul notifikasi "wajah tidak terdeteksi"

(Mohon tambahkan lampiran foto/screenshot jika perlu)
━━━━━━━━━━━━━━━━━━━━━━

Setelah mengirim laporan, Anda akan mendapatkan ID laporan sebagai bukti bahwa laporan telah kami terima dan akan segera ditindaklanjuti oleh tim teknis.

Atau Anda dapat langsung bertanya mengenai kendala yang dialami.`,
      escalate: false,
      category: 'FormatLaporan',
    };
  }

  if (normalized.includes('apa itu preskal') || normalized.includes('tentang preskal')
      || normalized.includes('info preskal') || normalized.includes('preskal itu apa')
      || (normalized.includes('aplikasi') && normalized.includes('ini'))) {
    return {
      reply: `📱 *TENTANG APLIKASI PRESKAL*

Terima kasih telah menghubungi Helpdesk PresKal.

PresKal adalah aplikasi absensi berbasis web untuk pegawai *Balai Wilayah Sungai (BWS) Kalimantan V*.

*Fitur Utama Aplikasi:*
✅ Absen masuk dan pulang dengan selfie dan GPS
✅ Mode offline (tanpa internet)
✅ Monitoring kehadiran secara real-time
✅ Pengajuan dispensasi, izin, dan cuti
✅ Riwayat absensi lengkap
✅ Dashboard admin untuk monitoring

*Jam Kerja Absensi:*
• Absen Masuk: 06:00 - 09:00 WITA
• Absen Pulang: 15:00 - 18:00 WITA
(Catatan: Jam kerja dapat berbeda per instansi)

*Cara Akses:*
🌐 https://preskal.hanzserver.online
📱 Buka melalui browser HP (mobile-first)
💻 Dapat diakses dari desktop dengan webcam

*Informasi Login:*
Username: NIK/NIP Anda
Password: Diberikan oleh admin

*Gangguan Absensi?*
Jika Anda mengalami kendala absensi:
1️⃣ Cek status server PresKal terlebih dahulu
2️⃣ Jika server online, coba gunakan *Mode Offline* dengan mematikan paket data
3️⃣ Data akan tersimpan lokal dan sinkron otomatis saat koneksi kembali

Apakah ada yang dapat saya bantu terkait aplikasi PresKal?`,
      escalate: false,
      category: 'InfoApp',
    };
  }

  if (normalized.match(/^(halo|hai|hi|hey|siang|pagi|malam|test|tes|bot|assalamualaikum|assalam)/i)
      && normalized.split(/\s+/).length <= 3) {
    return null;
  }

  let bestMatch = null;
  let bestPriority = -1;
  let matchCount = 0;

  for (const entry of knowledgeBase) {
    for (const trigger of entry.triggers) {
      if (matchTrigger(normalized, trigger)) {
        matchCount++;
        if (entry.priority > bestPriority) {
          bestPriority = entry.priority;
          bestMatch = entry;
        }
        break;
      }
    }
  }

  if (bestMatch) {
    let reply = bestMatch.response;

    if (shouldEscalate) {
      reply += `\n\n⚠️ *Masih mengalami kendala?*\n\nSaya akan laporkan ke admin untuk bantuan lebih lanjut. Admin akan segera menghubungi Anda.`;
    }

    return { 
      reply, 
      escalate: shouldEscalate,
      category: bestMatch.category || 'Lainnya',
    };
  }

  return null;
}
