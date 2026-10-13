# Agent Factory 0.4.0 — reset profil lokal

## Tujuan dan batas

Permintaan Commander: commit/push checkpoint dahulu, lalu reset CEO dan karyawan memakai `DATS-Agent-Factory-100 (1).zip`. Integrasi tetap pada aplikasi buildless existing. Tidak melakukan deployment atau menimpa direktori Hermes CT105.

## Langkah

1. Checkpoint perubahan existing dan push branch: selesai, `11c0d22`, `feat/crypto-safeguard-paper`. `npm test` lulus sebelum checkpoint.
2. Ekstrak paket ke staging terpisah, audit schema dan isi. Manifest upstream masih 0.3.1 dengan 208 hash kedaluwarsa; simpan SHA256 ZIP dan receipt hash aktual. Instal 100 SOUL/kontrak, konfigurasi governance dan schema tanpa mengganti executor aplikasi.
3. Pin kontrak pada setiap versi profil. Tambahkan reset lokal dengan backup eksklusif, lock proses, pemeriksaan task berjalan, 100 template, versi baru CEO, arsip seluruh staf lama, dan 14 instance operasional baru bernama dari template; 85 spesialis lain tetap katalog. Pertahankan versi lama, kandidat lama dalam backup, serta task/chat/history; arsipkan instance tambahan. Invalidate proposal yang belum dikonfirmasi. Reset yang sama idempotent.
4. Pakai identitas baru pada planner, chat dan worker; CEO eskalasi ke Commander, spesialis ke CEO. Referensi gate paket selalu `execute:false`; tidak memberi tools atau otorisasi produksi. UI menampilkan versi paket serta rantai komando.
5. Tambahkan level 1–999/XP berbukti, pilihan kompleksitas per task, dan rekomendasi perkembangan Oracle tanpa memperluas tools. Jika staf tidak cocok, CEO melaporkan kebutuhan perekrutan; nama boleh dari Commander atau usulan CEO.
6. Verifikasi reset/persistence, busy/lock refusal, histori, versi kontrak, input palsu, combo, identitas adapter, suite lengkap, HTTP smoke. Dokumentasikan batas tes fixture vs live.

## Penerimaan

- CEO memakai `dashboard-ceo-oracle`; tiga combo staf existing dipertahankan.
- Semua 100 template memiliki SOUL dan kontrak 1.1.0; tidak membuat 100 proses/model request.
- Reset eksplisit menghasilkan backup, versi baru CEO dan instance baru dari template; tidak memotong task yang sedang berjalan atau menghapus histori.
- Kontrak/SOUL lama dapat ditinjau dan restore; restore tidak mengubah guard/otorisasi secara diam-diam.
- Konfigurasi live, secret, data aplikasi, scene/layout, dan layanan produksi tidak ditimpa.

## Verifikasi

`node --test tests/factory-reset.test.cjs`, `node tests/factory-backend.test.cjs`, `node --test tests/factory-integration.test.cjs`, `npm test`, `git diff --check`. Tes adapter memakai transport fixture; klaim runtime nyata membutuhkan invocation terpisah.
