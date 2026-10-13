# Audio Playlist, Prayer Adzan, Timezone & Interactive Staff Move Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use godmode:task-runner to implement this plan task-by-task.

**Goal:** Menambahkan UI playlist audio DATS di kanan bawah (mini-player expand-on-click), pemutaran suara adzan otomatis saat waktu sholat, opsi zona waktu dan pemilih kota EQuran di pengaturan, kontrol navigasi kamera WASD, serta fitur klik staf/CEO untuk diarahkan berjalan ke titik lantai yang dipilih.

**Architecture:** 
1. `DatsAudioManager`: Modul pemutar audio buildless di `dist/audio-player.js` mengelola playlist latar belakang (`playlist sound/*.mp3`) dan prioritas playback suara adzan (`adzan/mecca_56_22.mp3`) dengan persistensi state dan penanganan kebijakan autoplay browser.
2. `DatsPrayerSettings`: Menambah dukungan multizona (WIB/WITA/WIT/dll) dan pemilih provinsi/kabkota dari endpoint EQuran di `dist/equran-prayer.js` & `dist/office-integrations.js`.
3. `OfficeCameraController` & `AgentNavigation`: Di `dist/viewer.js` dan `dist/assets/office.js`, menambahkan listener WASD untuk pan kamera dan mode interaksi "Pindahkan staf" dengan raycasting ground plane dan kalkulasi rute `office.walkTo(agentId, targetVector)`.
4. `dev-server.cjs` & `deploy-ct105.py`: Memastikan penyajian MIME `.mp3` di server lokal dan aturan pengemasan deploy menyertakan aset suara saat disetujui.

**Tech Stack:** Vanilla JavaScript (ES Module & browser globals), Three.js 0.128, HTML5 Audio API, Node.js test runner (`node:test`).

---

### Task 1: MIME Type dan Penyajian Audio di Dev-Server

**Files:**
- Modify: `scripts/dev-server.cjs`
- Test: `tests/dev-server-network.test.cjs`

**Step 1: Write the failing test**
Tambahkan pengujian di `tests/dev-server-network.test.cjs` yang memverifikasi bahwa dev-server menyajikan file audio dengan ekstensi `.mp3` menggunakan MIME `audio/mpeg` dan status 200.

**Step 2: Run test to verify failure**
Jalankan: `node tests/dev-server-network.test.cjs`
Expected: FAIL dengan missing MIME atau status penolakan `.mp3`.

**Step 3: Write minimal implementation**
Tambahkan `'.mp3': 'audio/mpeg'` ke kamus `mime` di `scripts/dev-server.cjs` serta izinkan pembacaan file audio dari folder aset.

**Step 4: Run test to verify it passes**
Jalankan: `node tests/dev-server-network.test.cjs`
Expected: PASS.

**Step 5: Commit**
Simpan perubahan file dev-server dan uji coba.

---

### Task 2: Modul Core Audio Playlist dan Adzan Priority (`dist/audio-player.js`)

**Files:**
- Create: `dist/audio-player.js`
- Test: `tests/audio-player.test.cjs`

**Step 1: Write the failing test**
Buat `tests/audio-player.test.cjs` untuk menguji:
- Inisialisasi daftar putar 2 lagu DATS (`Digimon Masters Online Soundtrack - DATS Center.mp3`, `Digimon Rumble Arena Soundtrack - Out in the Country.mp3`).
- Kontrol state: play, pause, next, prev, selectTrack, setVolume, toggleMute.
- Penanganan adzan: fungsi `playAdzan(url)` menjeda musik latar, memainkan audio adzan, dan setelah adzan selesai (atau distop) dapat mengembalikan musik latar.
- Persistensi volume dan pilihan lagu ke localStorage `dats-audio-state-v1`.

**Step 2: Run test to verify failure**
Jalankan: `node tests/audio-player.test.cjs`
Expected: FAIL (Cannot find module).

**Step 3: Write minimal implementation**
Buat `dist/audio-player.js` dengan arsitektur UMD/ESM yang aman untuk browser dan Node.js:
- Menyimpan antrean playlist dan track aktif.
- Memisahkan elemen audio musik dan elemen audio adzan.
- Menyediakan event listeners untuk update waktu dan status playback.

**Step 4: Run test to verify it passes**
Jalankan: `node tests/audio-player.test.cjs`
Expected: PASS.

---

### Task 3: Komponen UI Audio Player Kanan Bawah (`dist/index.html` & `dist/style.css`)

**Files:**
- Modify: `dist/index.html`
- Modify: `dist/style.css`
- Modify: `dist/app.js`
- Test: `tests/command-ui.test.cjs`

**Step 1: Write the failing test**
Tambahkan pengecekan elemen DOM player di `tests/command-ui.test.cjs`:
- Elemen `#audio-player` di sudut kanan bawah dengan status default compact (mini-player).
- Tombol play/pause, prev, next, volume bar, serta tombol expand untuk membuka daftar 2 lagu.
- Menu tracklist `#audio-playlist-drawer` yang dapat dibuka dan ditutup.

**Step 2: Run test to verify failure**
Jalankan: `node tests/command-ui.test.cjs`
Expected: FAIL (missing `#audio-player`).

**Step 3: Write minimal implementation**
- Sisipkan markup `#audio-player` di kanan bawah `#base-page` sebelum `#layout-panel`.
- Tambahkan styling di `dist/style.css` menggunakan token DATS dark theme (`--panel`, `--line`, `--cyan`, `--orange`, backdrop-filter blur).
- Kaitkan event click dan toggle expand di `dist/app.js`.

**Step 4: Run test to verify it passes**
Jalankan: `node tests/command-ui.test.cjs`
Expected: PASS.

---

### Task 4: Integrasi Suara Adzan Otomatis dengan Jadwal Sholat

**Files:**
- Modify: `dist/office-integrations.js`
- Modify: `dist/prayer-schedule.js`
- Test: `tests/office-integrations.test.cjs`

**Step 1: Write the failing test**
Di `tests/office-integrations.test.cjs`, verifikasi bahwa saat event `prayer.started` diterima dari jadwal:
- `DatsAudioManager.playAdzan('adzan/mecca_56_22.mp3')` dipanggil.
- Status audio adzan ditampilkan di toast atau indikator status viewer.

**Step 2: Run test to verify failure**
Jalankan: `node tests/office-integrations.test.cjs`
Expected: FAIL (playAdzan tidak terpanggil saat event sholat).

**Step 3: Write minimal implementation**
Perbarui `dist/office-integrations.js` agar pada tick jadwal sholat yang memicu pergerakan agen ke masjid, memutar suara adzan via audio manager jika interaksi browser telah terbuka dan otomasi aktif.

**Step 4: Run test to verify it passes**
Jalankan: `node tests/office-integrations.test.cjs`
Expected: PASS.

---

### Task 5: Pengaturan Zona Waktu Fleksibel dan Pemilih Wilayah EQuran

**Files:**
- Modify: `dist/prayer-schedule.js`
- Modify: `dist/equran-prayer.js`
- Modify: `dist/office-integrations.js`
- Modify: `dist/index.html`
- Test: `tests/prayer-schedule.test.cjs`
- Test: `tests/equran-prayer.test.cjs`

**Step 1: Write the failing test**
Tulis tes di `tests/prayer-schedule.test.cjs` dan `tests/equran-prayer.test.cjs`:
- `PrayerSchedule` mendukung parameter zona waktu dinamis (misal: `Asia/Jakarta`, `Asia/Makassar`, `Asia/Jayapura`, `UTC`, dsb.), default `Asia/Makassar`.
- `DatsEquranPrayer.fetchSchedule({provinsi, kabkota, timezone, now})` mengambil jadwal kota pilihan dan memformatnya sesuai zona waktu terpilih.

**Step 2: Run test to verify failure**
Jalankan: `node tests/prayer-schedule.test.cjs`
Expected: FAIL (zona waktu masih hardcoded `Asia/Makassar`).

**Step 3: Write minimal implementation**
- Buat pemilih zona waktu (`<select id="timezone-select">`) di menu pengaturan tampilan viewer.
- Tambahkan dropdown pilihan provinsi dan kota atau dialog impor EQuran kustom.
- Sinkronkan jam kantor, jam masjid, dan pemicu sholat dengan zona waktu aktif.

**Step 4: Run test to verify it passes**
Jalankan: `node tests/prayer-schedule.test.cjs && node tests/equran-prayer.test.cjs`
Expected: PASS.

---

### Task 6: Kontrol Kamera Keyboard WASD

**Files:**
- Modify: `dist/viewer.js`
- Test: `tests/exterior-office.test.cjs`

**Step 1: Write the failing test**
Tambahkan tes di `tests/exterior-office.test.cjs` untuk memvalidasi metode `viewer.moveCamera(dx, dz)` atau event listener keydown W, A, S, D yang menggeser posisi kamera dan target OrbitControls secara mulus.

**Step 2: Run test to verify failure**
Jalankan: `node tests/exterior-office.test.cjs`
Expected: FAIL (WASD handlers not found).

**Step 3: Write minimal implementation**
Di `dist/viewer.js`:
- Tambahkan listener `keydown` dan `keyup` untuk tombol W, A, S, D (dan tombol panah).
- Hitung vektor arah kamera di bidang horizontal (XZ) dan geser `camera.position` serta `controls.target` secara proporsional saat tidak sedang mengetik di input/textarea/chat.

**Step 4: Run test to verify it passes**
Jalankan: `node tests/exterior-office.test.cjs`
Expected: PASS.

---

### Task 7: Interaksi Klik Staf / CEO dan Perintah "Pindahkan ke Titik" (Move-To)

**Files:**
- Modify: `dist/assets/office.js`
- Modify: `dist/viewer.js`
- Modify: `dist/app.js`
- Test: `tests/prayer-office.test.cjs`

**Step 1: Write the failing test**
Tambahkan pengujian rute kustom staf di `tests/prayer-office.test.cjs`:
- Fungsi `office.walkAgentTo(agentId, destinationVector)` merutekan staf atau CEO dari posisi sekarang ke koordinat target lantai menggunakan algoritma `route()` kantor.
- Agen berpindah status menjadi berjalan dan kembali idle setelah sampai di tujuan.

**Step 2: Run test to verify failure**
Jalankan: `node tests/prayer-office.test.cjs`
Expected: FAIL (walkAgentTo is not a function).

**Step 3: Write minimal implementation**
- Di `dist/assets/office.js`: implementasikan fungsi `walkAgentTo(agentId, target)` yang membuat pathing dinamis.
- Di `dist/viewer.js`: tambahkan mode `setAgentDestinationMode(agentId)` yang saat aktif, klik berikutnya pada lantai (`planePoint`) memerintahkan agen tersebut berjalan ke titik itu.
- Di `dist/app.js`: tambahkan opsi tombol "Pindahkan ke..." pada dialog/popover agen atau saat agen dipilih.

**Step 4: Run test to verify it passes**
Jalankan: `node tests/prayer-office.test.cjs`
Expected: PASS.

---

### Task 8: Pengujian Menyeluruh (Full Suite Regression)

**Files:**
- Test: `scripts/test.cjs`

**Step 1: Run complete test suite**
Jalankan: `node scripts/test.cjs`
Expected: Semua pengujian Python dan CJS lulus (`PASS all DATS Office tests`).
