# DATS Virtual Office V4 — paket source untuk Codex

Source lengkap dashboard terakhir (Site version 8): Base layar penuh, komunikasi CEO, Soul Core, staf manusia, statue Digimon, furniture futuristik dan simulasi kantor. Source aplikasi dari commit asal tidak diubah; paket menambahkan tooling lokal, test DOM portable dan panduan Codex.

## Jalankan

Gunakan Node.js sesuai engines package.json: `^22.22.2 || ^24.15.0 || >=26.0.0` untuk seluruh pengujian. Paket diverifikasi menggunakan Node 24.19.0.

```bash
npm ci
npm run dev
```

Buka http://127.0.0.1:12801. Tidak ada build step. Edit HTML/CSS/JavaScript pada dist/, lalu refresh browser.

```bash
npm test
```

Untuk membuka aplikasi statis tanpa dependency pengujian, layani dist/ dengan HTTP server yang mendukung JavaScript modules. Aplikasi memakai vendor Three.js lokal dan tidak membutuhkan API key.

## Isi paket

| Folder/file | Fungsi |
| --- | --- |
| dist/ | Source aplikasi, aset 3D prosedural, Soul config dan vendor Three.js |
| tests/ | Engine, CEO/delegasi/laporan, geometri/rute, quality dan DOM UI |
| scripts/ | Server lokal, syntax check dan test runner |
| AGENTS.md | Arahan dan keputusan produk untuk Codex |
| PROMPT-CODEX.md | Prompt siap disalin untuk melanjutkan coding |
| docs/LANJUTKAN-DI-CODEX.md | Setup, verifikasi, data browser dan tahapan lanjutan |
| docs/REVIEW-STRUKTUR-MENU.md | Menu dan alur komando V4 |
| docs/DATS-OFFICE-BLUEPRINT.md | Riwayat V2–V4; bagian 16 adalah keputusan terbaru |
| SOURCE-SNAPSHOT.json | Versi dan commit source asal |
| FILES.sha256 | Daftar checksum isi paket |

Mode saat ini: dummy lokal dengan respons berbasis aturan. Backend Python asli, LLM dan layanan eksternal belum terhubung. State browser pengguna tidak ikut diekspor; perpindahan data dijelaskan pada panduan.

Dokumentasi implementasi sebelumnya ada di docs/README-SNAPSHOT-V4.md. LICENSE.original dan lisensi vendor Three.js dipertahankan.
