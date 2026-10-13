# Hasil validasi paket

Pengujian lokal pada 12 Oktober 2026, Node.js v24.19.0 dan Python 3.12.14.

- 100 ID katalog unik; 15 existing + 85 baru.
- 100 file SOUL rinci dan 100 kontrak role cocok dengan katalog.
- 20 spesialis sosial media.
- Combo: 1 Oracle, 36 High, 53 Medium, 10 Low.
- 122 jenis event dengan target yang cocok; seluruh event default nonaktif.
- 16 tes Node lulus: katalog, lifecycle, perubahan scope, versi, evaluasi, worker limit,
  draining, retirement, proteksi CEO, routing combo, context, budget, event freshness,
  deduplikasi, sumber tidak tepercaya dan batas kedalaman event.
- 6 tes Python lulus: selector, 100 persona tersedia, preview tanpa CLI, preservasi profil lama,
  create dengan CLI tiruan dan pelaporan kegagalan.
- Preview `--all` menghasilkan 100 proposal profil tanpa memanggil Hermes.
- Demo lifecycle berjalan lokal; laporan evaluasinya fixture.

Perintah pengujian:

```bash
npm test
python3 -m unittest discover -s tests -p 'test_*.py'
python3 create_profiles.py --all
npm run demo
```

Tidak dilakukan: pemanggilan Hermes nyata, akses CT105, probe 9Router, tes integrasi repository
DATS, QA UI browser, akses akun sosial media, pemasangan schedule atau posting eksternal.
Lulusnya tes referensi tidak membuktikan production siap; baca panduan integrasi sebelum memakai.

## Tambahan v0.3.0 — animasi dan jam WITA

Delapan tes Node tambahan lulus untuk waktu Makassar dan pergantian tanggal, estimasi clock server,
task selesai sebelum gesture selesai, deduplikasi/coalescing/kapasitas queue, stale event,
hidden tab, error renderer dan reduced motion. Dijalankan dengan:

```bash
node --test tests/animation.test.cjs
```

Paket sekarang memiliki 24 tes Node dan 6 tes Python. Suite sebelumnya lulus pada v0.2.0;
perubahan v0.3.0 menambah modul terpisah dan delapan tes terkait tanpa mengubah modul sebelumnya.
Belum dilakukan QA Three.js/GPU atau pengukuran latensi pada aplikasi asli.

## Tambahan v0.3.1 — perintah masjid dan salat

Menambahkan spesifikasi masjid lantai dua sisi kanan, aset bergaya Arab, mode transparansi,
jadwal salat berdasarkan lokasi dan aktivitas visual tanpa menghambat task. README dan panduan
Codex ditautkan ke dokumen baru. Modul executable tidak diubah, sehingga tes runtime tidak diulang.
Isi ZIP, versi dan checksum manifest diperiksa saat pengemasan. Aset 3D dan fitur salat belum dibuat.
