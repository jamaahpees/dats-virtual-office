# Melanjutkan DATS Office di Codex

Status orkestrasi terbaru: baca [HERMES-ORCHESTRATION.md](HERMES-ORCHESTRATION.md). Chat CEO sudah memakai Oracle nyata melalui backend lokal, 15 profil Hermes CT105, antrean tiga worker, checkpoint/recovery, dan eskalasi. Demo/scene kantor existing tetap simulasi; akses NOC lengkap, deployment, SSO dan draft PR otomatis belum aktif. Bagian fitur simulasi di bawah menjelaskan paket dasar sebelum integrasi ini.

## Membuka proyek

Ekstrak ZIP dan buka folder dats-office-v4 sebagai workspace. Pastikan package.json, AGENTS.md dan dist/ berada pada root folder.

Untuk seluruh pengujian, gunakan Node.js dengan range `^22.22.2 || ^24.15.0 || >=26.0.0`, sesuai jsdom 30.1.2 pada package.json. Paket diverifikasi menggunakan Node 24.19.0.

```bash
npm ci
npm run dev
```

Buka http://127.0.0.1:12801. Gunakan HTTP: file:// tidak cocok untuk fetch konfigurasi dan ES module. Jika port dipakai:

```bash
npm run dev -- --port 12802
```

Server lokal tidak memakai bundler/hot reload. Refresh browser setelah mengedit. Three.js/OrbitControls ada di dist/assets/vendor/, sehingga aplikasi tidak perlu CDN atau API key. Dependency npm dipakai pengujian.

## Verifikasi

```bash
npm test
npm run test:core
npm run test:scene
npm run test:ui
```

npm test menjalankan syntax/config check, 26 pengujian core, 11 pengujian koordinator, geometri/rute Three.js, quality profiles, dan workflow UI melalui jsdom. Test DOM tidak menjalankan GPU browser. Periksa tampilan, responsif, fullscreen dan performa pada browser Anda.

## Fitur yang sudah tersedia

Base layar penuh, menu atas, panel Tim/CEO, chat persona, rencana/delegasi CEO, pekerjaan/dependensi, approval manusia, hasil/laporan, staf naik ke CEO dan kembali, gathering/briefing/giliran bicara/notulen, jadwal WITA, Low/Mid/High, furniture/statue interaktif, balon, aktivitas idle, persistence dan ekspor JSON.

Semuanya masih simulasi berbasis aturan. Backend Python asli, LLM, market feed, berita internet dan eksekusi server belum terhubung. Paket ini berisi seluruh source dan aset yang dipakai dashboard V4 terakhir, bukan runtime backend atau model monster yang sudah dihapus.

## Data saat pindah ke komputer lokal

State browser tidak ikut di ZIP. Origin lokal berbeda dari situs sehingga workspace dimulai dari konfigurasi default. Jika perlu menyimpan state situs, gunakan avatar → Ekspor workspace sebelum pindah. Belum ada fitur impor JSON di UI; implementasikan impor dengan validasi schema/migrasi sebagai pekerjaan terpisah. Jangan menyalin approval simulasi menjadi approval live.

## Tahapan berikutnya

1. Review browser: desktop/mobile, kamera, balon, panel, fullscreen, tangga dan quality.
2. Rapikan source/UI tanpa mengubah state/safeguard; tambah test untuk perubahan perilaku penting.
3. Bila membutuhkan data live, rancang adapter backend, sesi/actor manusia, persistence, snapshot revision dan event stream. Endpoint/kredensial harus berasal dari konfigurasi nyata.
4. Hubungkan LLM setelah skill dan approval tetap menjadi gate engine. Respons LLM tidak langsung menjalankan shell atau melewati aturan Soul.
5. Verifikasi restart, cancellation, stale/offline, retry dan approval di staging sebelum produksi.

Paket tidak menyertakan .git, node_modules, credential Sites, atau identitas deployment aktif. Commit asal ada pada SOURCE-SNAPSHOT.json. Anda dapat membuat repository lokal:

```bash
git init
git add .
git commit -m "Import DATS Office V4"
```

Untuk static hosting, document root adalah dist/. Hosting/domain dan adapter backend adalah langkah terpisah. Jika melanjutkan melalui Sites, pilih atau buat proyek yang benar melalui workflow Sites; jangan menebak project_id.
