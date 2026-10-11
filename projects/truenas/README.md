# Agent TrueNAS

TrueNAS dipetakan sebagai agent spesialis tersendiri di bawah CEO, sejajar dengan NOC/CVE dan agent aplikasi. NOC menangani visibilitas infrastruktur VPS; agent TrueNAS menangani kesehatan dan kapasitas NAS.

## Scope yang direncanakan

- Baca status host, storage pool, kapasitas, disk/SMART, share, dan status backup.
- Laporkan temuan dan rekomendasi ke CEO; jangan mengubah dataset, permission, pool, disk, service, atau backup tanpa approval Commander.
- Ambil konfigurasi akses hanya dari `D:\coding\vps_manajemen\data_vps_detail`, di luar repository.

## Status source

Dokumentasi TrueNAS tersedia di folder akses eksternal. Source aplikasi/konfigurasi operasional belum disalin ke repo, dan koneksi runtime tidak dilakukan pada tahap pemetaan ini. Jangan menaruh database, key, password, backup, snapshot, atau isi dataset TrueNAS ke repository.
