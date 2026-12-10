# Melanjutkan DATS Office di Codex

Checkpoint lokal terbaru 2026-10-14: [status implementasi](hermes-ecosystem/IMPLEMENTATION-STATUS.md) dan [tracking 80 HEP](hermes-ecosystem/tracking.json) menjadi sumber status. `npm ci`, `npm test`, smoke server lokal, dan focused migration tests lulus pada E24; migration freeze kini menolak dispatch/planning saat freeze atau runtime gagal, sementara GET diagnostik tidak menginisialisasi scheduler. HEP-031 dan HEP-079 mempunyai bukti triase/baseline parsial E21/E23. Tracking: 2 verified, 9 implemented, 59 in-progress, 3 planned, 7 blocked. Task/queue tetap milik DATS Node; belum commit/push/deploy/cutover.

Checkpoint ekosistem Hermes: [IMPLEMENTATION-STATUS.md](hermes-ecosystem/IMPLEMENTATION-STATUS.md), [FINAL-HANDOFF.md](hermes-ecosystem/FINAL-HANDOFF.md), dan [tracking.json](hermes-ecosystem/tracking.json) menjadi acuan migrasi terbaru. Hermes development LAN dan API Tailscale sudah aktif; empat combo 9Router lulus canary inference. Task/queue/checkpoint tetap milik DATS Node. Baca [setup LAN](hermes-ecosystem/LAN-HERMES-SETUP.md). Collector, validator kontrak/ledger, dan gateway capability read-only sudah tersedia. Ini bukan cutover selesai atau tujuh skill terinstal. Instal `python -m pip install -r requirements-hermes-validation.txt` sebelum `npm test`.

Pembaruan 2026-10-13: [Agent Factory reset dan level](AGENT-FACTORY-RESET-AND-LEVELS.md) menjadi acuan roster terbaru. Katalog 100 template, CEO berversi, instance staf baru, nama/persona, XP level 1–999 dan rekomendasi perkembangan Oracle. Karyawan lama diarsipkan bersama histori. Reset maintenance lokal memakai backup/lock; tidak deploy ke CT105.

Status orkestrasi terbaru: baca [HERMES-ORCHESTRATION.md](HERMES-ORCHESTRATION.md). Chat CEO sudah memakai Oracle nyata melalui backend lokal, 15 profil Hermes (pengganti development LAN sudah diverifikasi), antrean tiga worker, checkpoint/recovery, dan eskalasi. Demo/scene kantor existing tetap simulasi; akses NOC lengkap, deployment, SSO dan draft PR otomatis belum aktif. Bagian fitur simulasi di bawah menjelaskan paket dasar sebelum integrasi ini.

## Membuka proyek

Workspace pengembangan ini berada di `D:\coding\DASHBOARD_VIRTUAL_OFFICE`. Pastikan package.json, AGENTS.md dan dist/ berada pada root folder. Paket Agent Factory dan Mosque ada di `update/`; dokumentasi integrasi aktif ada di [AGENT-FACTORY-MOSQUE-INTEGRATION.md](AGENT-FACTORY-MOSQUE-INTEGRATION.md).

Untuk seluruh pengujian, gunakan Node.js dengan range `^22.22.2 || ^24.15.0 || >=26.0.0`, sesuai jsdom 30.1.2 pada package.json. Paket diverifikasi menggunakan Node 24.19.0.

```bash
npm ci
npm run dev
```

Buka `http://127.0.0.1:12801` untuk lokal. Akses antarperangkat hanya lewat Tailscale; bind pada IP Tailscale perangkat dengan `npm run dev -- --host 100.98.48.33 --port 12801`. Server menolak host publik dan tidak boleh bind ke `0.0.0.0`. Gunakan HTTP; `file://` tidak cocok untuk fetch konfigurasi dan ES module. Jika port dipakai:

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

npm test menjalankan syntax/config check, backend/UI Agent Factory, menu pencarian/filter/koordinat objek Base, registry aset scene, GLB masjid dengan renderer stub, geometri dan navigasi saf, adapter EQuran memakai fixture, jadwal WITA serta event visual. Tes ini tidak menguji provider EQuran live atau performa GPU. Smoke headless Chrome memeriksa startup scene, canvas, status GLB, dan kontrol tata letak; interaksi menu otomatis diuji lewat jsdom.

## Fitur yang sudah tersedia

Base layar penuh, menu atas, panel Tim/CEO, chat persona, rencana/delegasi CEO, pekerjaan/dependensi, approval manusia, hasil/laporan, staf naik ke CEO dan kembali, gathering/briefing/giliran bicara/notulen, jadwal WITA, Low/Mid/High, furniture/statue interaktif, balon, aktivitas idle, persistence dan ekspor JSON. Tombol **Objek Base** membuka katalog pencarian/filter aset exterior, furnitur, patung, dan masjid; pilih aset untuk drag, koordinat X/Y/Z, rotasi, skala seragam, naik/turun, hide/restore, reset, save, import, atau export. Layout disimpan lokal di browser dan masjid masuk daftar setelah GLB selesai dimuat. File GLB 2.0 buatan pengguna dapat ditambahkan langsung; batas 20 MB, URI eksternal ditolak, file tersimpan di IndexedDB browser dan transformasi layout di localStorage. Kamera memakai W/↑ maju, S/↓ mundur, akselerasi/pan bertahap, dan orbit damping.

Scene kantor, penghuni avatar, dan Soul Core tetap simulasi lokal. Panel Agent Factory tersambung ke backend untuk katalog dan lifecycle karyawan; eksekusi hanya terjadi saat worker Hermes dan profil aktif tersedia. GLB masjid dirender melalui viewer existing. EQuran membutuhkan akses browser/CORS saat impor, dan jadwal tetap opt-in. Tidak ada deployment produksi atau transaksi live dari fitur ini.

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
