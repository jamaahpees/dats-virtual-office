# Rancangan Peran Agent

## Struktur kendali

CEO menjadi koordinator utama tugas dan mendelegasikan pekerjaan ke agent spesialis sebagai rekan sejajar. Agent tidak menjadi atasan agent lain. Commander manusia tetap satu-satunya pihak yang menyetujui tindakan berisiko. Rancangan ini belum diaktifkan di dashboard.

## Agent spesialis

- **NOC/CVE VPS** — memantau kesehatan dan inventaris seluruh VPS serta menyiapkan temuan NOC/CVE. Agent aplikasi PresKal memakai VPS yang sama, tetapi tetap melapor langsung ke CEO.
- **PresKal** — memperbaiki dan menguji source aplikasi PresKal. Production web saat ini terverifikasi berjalan di Proxmox CT104; NOC memantau infrastrukturnya.
- **TrueNAS** — memantau kesehatan host, pool, kapasitas, disk, share, dan status backup. Mulai dari akses baca-saja; perubahan storage, permission, atau service memerlukan approval Commander.
- **Coding Fixer per repo** — menangani perbaikan source dan tes pada repository terkait, tanpa akses rahasia production. Deployment tetap tugas terpisah dengan approval Commander.
- **Forex, Crypto, dan Store** — agent spesialis aplikasi masing-masing setelah source production dan safeguards dipetakan.

Semua agent berstatus **rencana** sampai integrasi, whitelist, schema parameter, batas eksekusi, approval, audit, dan koneksi runtime benar-benar diterapkan dan diuji. Snapshot source di repo tidak memberikan izin untuk menjalankan aksi live.
