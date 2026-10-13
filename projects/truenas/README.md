# Agent TrueNAS

TrueNAS dipetakan sebagai agent spesialis tersendiri di bawah CEO, sejajar dengan NOC/CVE dan agent aplikasi. NOC menangani visibilitas infrastruktur VPS; agent TrueNAS menangani kesehatan dan kapasitas NAS.

## Scope yang direncanakan

- Baca status host, storage pool, kapasitas, disk/SMART, share, dan status backup.
- Laporkan temuan dan rekomendasi ke CEO; jangan mengubah dataset, permission, pool, disk, service, atau backup tanpa approval Commander.
- Ambil konfigurasi akses hanya dari `D:\coding\vps_manajemen\data_vps_detail`, di luar repository.

## Perbaikan tunnel otomatis terbatas

Permintaan eksplisit perbaikan tunnel memakai `infra_repair` dengan `target: "truenas"` dan `connector: "nas"`, `"docker"`, atau `"all"`. Setelah **Konfirmasi delegasi** Commander, agent menginspeksi bukti, Oracle memilih `start`/`restart`/`none`, backend memvalidasi tindakan, lalu agent memverifikasi dan melaporkan hasil. Hanya dua container tunnel existing yang diizinkan; container sehat tidak diubah. Lihat [runbook](../../docs/TRUENAS-REPAIR-RUNBOOK.md).

Jeda/lanjutkan mempertahankan scope persetujuan dan checkpoint. Batal menghentikan langkah berikutnya; operasi yang sudah terkirim tidak dapat ditarik kembali. Receipt disimpan sebelum pengiriman. Hasil tidak pasti diperiksa tanpa replay; batas satu start dan satu restart per connector per insiden serta cooldown sepuluh menit berlaku lintas tugas. Hambatan langsung dikembalikan ke Commander.

Tidak ada instalasi/recreation, perubahan credential/DNS, data, storage, database, container aplikasi, atau SMB. Akses wajib SSH Tailscale dengan pin host key; secret hanya diselesaikan backend. Kemampuan ini tidak mengaktifkan coding/deployment production umum.

## Status source

Dokumentasi TrueNAS tersedia di folder akses eksternal. Source aplikasi/konfigurasi operasional belum disalin ke repo. Observer read-only saat ini terhubung ke host melalui Tailscale dan memeriksa Nextcloud, PostgreSQL, Redis, dua konektor Cloudflare Tunnel, log terbatas, dan port layanan. Lihat `docs/specs/TRUENAS-NEXTCLOUD-TUNNEL.md` untuk bukti serta batas pemeriksaan.

Pada pemeriksaan historis 12 Oktober 2026, kedua konektor tunnel berjalan tanpa restart, masing-masing melaporkan empat koneksi terdaftar, dan Nextcloud memberi HTTP 200 secara lokal. Tidak ada dataset, container aplikasi, database, share SMB, atau konfigurasi Tailscale yang diubah/dihapus. SMB tetap di luar scope. Pemeriksaan ini tidak membuktikan route publik/domain karena kebijakan akses proyek mengharuskan jalur Tailscale. Worker saat itu hanya menganalisis; instalasi konektor terpisah mengikuti instruksi Commander. Penyebab awal tunnel berhenti belum terbukti.

Jangan menaruh database, key, password, token, backup, snapshot, atau isi dataset TrueNAS ke repository. Credential runtime tetap di `.env.local`/host dengan izin terbatas.
