# Rancangan Peran Agent

## Struktur kendali

CEO menjadi koordinator utama tugas dan mendelegasikan pekerjaan ke agent spesialis sebagai rekan sejajar. Agent tidak menjadi atasan agent lain. Commander manusia tetap satu-satunya pihak yang menyetujui tindakan berisiko. Rancangan ini belum diaktifkan di dashboard.

## Agent spesialis

- **NOC/CVE VPS** — pusat akses dan pemantauan seluruh VPS, termasuk status, inventory, dan jalur SSH yang disafeguard. Agent aplikasi mengajukan kebutuhan infrastruktur melalui NOC; CEO tetap menerima laporan langsung dari setiap agent. NOC adalah broker akses, bukan atasan agent aplikasi.
- **PresKal** — memperbaiki dan menguji source aplikasi PresKal. Production web saat ini terverifikasi berjalan di Proxmox CT104; status dan akses servernya dikelola melalui NOC.
- **TrueNAS** — memantau kesehatan host, pool, kapasitas, disk, share, dan status backup. Mulai dari akses baca-saja; perubahan storage, permission, atau service memerlukan approval Commander.
- **Coding Fixer per repo** — sub-agent di bawah spesialis proyek terkait. PresKal Fixer hanya mengubah dan menguji repo PresKal; pola yang sama berlaku untuk Forex, Crypto, dan Store. Agent induk meninjau hasil dan melaporkannya ke CEO. CEO boleh mendelegasikan langsung pada fixer, tetapi scope repo dan batas aksesnya tetap sama.
- **Forex, Crypto, dan Store** — agent spesialis aplikasi masing-masing setelah source production dan safeguards dipetakan.

Integrasi agent di dashboard berstatus **rencana** sampai whitelist, schema parameter, batas eksekusi, approval, audit, dan koneksi runtime benar-benar diterapkan dan diuji. Fixer bekerja pada repo dan tes saja; deployment live tetap tugas terpisah yang perlu approval Commander. Kredensial dan inventory VPS tetap di backend/runtime NOC; jangan salin ke monorepo atau browser. Snapshot source di repo tidak memberikan izin untuk menjalankan aksi live.
