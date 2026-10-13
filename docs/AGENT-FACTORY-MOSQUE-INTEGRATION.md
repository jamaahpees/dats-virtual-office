# Agent Factory dan Mosque Asset Kit

Catatan integrasi: 13 Oktober 2026. ZIP dan ekstraksi staging tetap berada di `update/`. Paket diperlakukan sebagai sumber data/aset, bukan pengganti source DATS. `AGENTS.md` tidak diubah.

## Agent Factory

Katalog 100 spesialis ada di `config/agent-factory/`. Template memuat identitas, SOUL, misi, kemampuan, batas scope, guard, tools, combo, kontrak input/output, dan eskalasi. Lima belas profil yang telah digunakan DATS diimpor sebagai karyawan; template lain tetap inert. Profil, runtime worker, dan avatar 3D adalah entitas berbeda. Katalog tidak memulai 100 proses atau request model.

Panel **Tim → Kelola profil Hermes** memakai API factory backend yang sama. Commander dapat membuat draft dari template, mengubah SOUL/instruksi/combo/hasil, meninjau kontrak dan guard, meminta usulan CEO, menyimpan kandidat berversi, mengevaluasi, lalu mengaktifkan. Aktivasi memerlukan kandidat yang lulus evaluasi dan aksi Commander ber-CSRF. Restore membuat kandidat baru dari versi lama. Disable menguras task aktif; arsip tidak menghapus histori. Profil CEO dilindungi. Tidak ada aksi UI untuk menghapus karyawan atau histori.

API yang dipakai:

- `GET /api/office/factory`, `GET /api/office/factory/employees/:id`
- `POST /api/office/factory/employees`, `PATCH /api/office/factory/employees/:id`
- `POST /api/office/factory/employees/:id/{evaluate,activate,disable,enable,archive,restore}`
- `POST /api/office/factory/employees/:id/ceo-proposal`

Nama combo dipertahankan persis: `dashboard-ceo-oracle` untuk CEO/review, `dashboard-low`, `dashboard-medium`, dan `dashboard-high`. Runtime worker memakai profil aktif dan hanya dijalankan saat delegasi; tools Hermes tetap dinonaktifkan pada factory. Eval kandidat adalah pemeriksaan kontrak fixture, bukan bukti pemanggilan model atau live. Backend worker/delegasi, batas retry, task version-pinning, review Oracle, dan eskalasi dijelaskan juga di `scripts/office-orchestrator.cjs` serta `tests/factory-integration.test.cjs`.

## Masjid lantai 2 di sisi CEO

`dist/viewer.js` memuat `dist/assets/mosque.js` di scene dan render loop Three.js existing. Loader memakai Three.js 0.128.0 lokal. Penempatan tersimpan di `dist/assets/mosque/config/placement-ceo-left.json`, berjangkar ke world position desk CEO dengan offset x=−12.5 di sisi kiri. Elevasi berasal dari desk CEO (4.88 pada geometri kantor sekarang), bukan angka UI. `createMosqueLanding()` membuat landing terlihat di elevasi tersebut dan menyediakan polygon yang dipakai untuk memvalidasi tapak GLB. Yaw +π/2 memutar pintu GLB dari +Z ke +X, menghadap CEO. Tapak hasil transformasi sekitar 12.325 × 15.3 unit, dengan clearance 0.7 unit pada landing. Kedua annex asli `BLD-008` tetap ada; landing berdiri di luar tapaknya. Tes memastikan landing satu level dengan desk CEO, pintu menghadap CEO, serta tidak bertabrakan dengan desk, gedung HQ, atau annex.

Tombol **Objek Base** membuka registry aset exterior, furnitur, patung, dan assembly masjid. Daftar mendukung pencarian nama/ID dan filter kategori. Aset terpilih bisa di-drag, dipindah dengan pad/keyboard atau koordinat X/Y/Z, dirotasi, dinaik-turunkan, disembunyikan/dipulihkan, direset, lalu disimpan lokal atau diekspor/impor sebagai JSON. `scene-layout.js` membungkus aset exterior dan patung agar animasi procedural yang ada tidak menimpa transformasi; masjid dan landing didaftarkan sebagai satu assembly setelah GLB selesai dimuat. Registry tidak mencakup transformasi bebas avatar karyawan; mereka tetap berpindah lewat kontrol lokasi visual agar animasi/rute runtime terjaga.

Menu **Base → Tampilan** mengatur mode Utuh, Transparan, Interior, serta detail Standard/Low. Navigasi masjid memakai 24 anchor saf dan imam, world-space transform, akses dari spine tangga `STR-104`, reservasi saf, dan route/return staf. Adegan hanya memproyeksikan aktivitas; task backend tidak menunggu animasi. Aset GLB tidak memuat clip karakter. Avatar dapat mengambil pose berdiri, membungkuk, lutut, dan sujud secara procedural untuk simulasi; clip karakter authored tetap belum tersedia.

Dispose viewer menghentikan observer, listener, antrean event, loader, renderer, geometry, material, dan texture. `prefers-reduced-motion` mengurangi animasi; perubahan pilihan motion saat runtime ikut diterapkan. Unit test memuat GLB asli dengan image decoder/renderer stub; ini memverifikasi geometri dan disposal, bukan tampilan GPU.

## EQuran dan event visual

Sumber jadwal adalah dokumentasi EQuran: <https://equran.id/apidev/shalat>. `dist/equran-prayer.js` mengambil provinsi, kota, lalu bulan berjalan melalui rute `/api/v2/shalat/provinsi`, `/api/v2/shalat/kabkota`, dan `/api/v2/shalat`. Adapter hanya meminta `Kalimantan Utara` → `Kota Tarakan`, memvalidasi semua tanggal dan lima waktu, lalu menyimpan kalender bertanggal beserta sumber dan lokasi. Read-only smoke langsung pada 12 Oktober 2026 mendapat HTTP 200 pada ketiga endpoint dan 31 baris bulan Oktober; adapter mengembalikan Subuh 04:40, Zuhur 12:00, Asar 15:14, Magrib 18:01, Isya 19:09 WITA untuk tanggal itu. Ini membuktikan fetch langsung dari lingkungan pengembangan, bukan CORS di browser.

**Ambil jadwal EQuran · Tarakan** mengimpor data dengan `enabled:false`. Pemicu otomatis tetap mati sampai Commander mencentang **Aktifkan pemicu otomatis**. Jadwal disimpan pada localStorage key `dats-prayer-schedule-v1`, timezone `Asia/Makassar`; tidak ada jam sholat hard-coded. Jadwal tanggal yang tidak tersedia, tanggal ganda, respons API rusak, atau waktu invalid gagal tertutup. Test memakai fixture; perlu konektivitas/CORS provider untuk menguji impor eksternal langsung.

`dist/visual-events.js` membatasi antrean, pemrosesan per frame, umur event, concurrency, deduplikasi dan urutan event. Snapshot reconnect membuang backlog lama; tab tersembunyi membersihkan antrean dan saat kembali membuat rekonsiliasi tanpa memutar ulang histori. Callback antrean hanya memengaruhi gerak avatar. Prayer hanya memilih staf idle dan dibatalkan saat snapshot menandai staf sibuk. OfficeCore tetap sumber status task. Saat ini scene lokal tidak menerima event runtime Hermes secara live; `updateDesk(...visualEvents)` dan `runtimeSnapshot(...)` menerima event/snapshot terverifikasi jika backend mengirimkannya. Tidak ada status runtime fiktif yang dihasilkan antrean.

## Verifikasi dan menjalankan

`npm test` menjalankan syntax/config check, backend/API/integrasi/DOM Factory, adapter Python, GLB/geometri/navigasi/disposal, prayer office/schedule/EQuran fixture, UI integrasi, dan visual queue. Smoke langsung EQuran terpisah dari suite. Hasil tes tidak mencakup rendering GPU atau invocation combo provider. Tes paket dan UI sekarang didaftarkan di `scripts/test.cjs`.

```powershell
npm ci
npm test
npm run dev
```

Buka `http://127.0.0.1:12801`. Kelola profil dari **Tim**, atur scene melalui **Base → Tampilan**. Jadwal memerlukan koneksi EQuran pada saat impor. Siapkan Hermes/9Router hanya pada backend tepercaya; jangan menaruh secret di browser, prompt, log, atau contoh konfigurasi. Tidak ada perubahan deploy produksi.
