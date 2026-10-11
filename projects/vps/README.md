# VPS / NOC / CVE

Peta akses VPS dan dokumentasi operasional berasal dari `D:\coding\vps_manajemen\data_vps_detail`. Folder itu memuat konfigurasi dan kredensial SSH/API dalam teks biasa, sehingga file asli, key, backup, log, dan skrip task tidak disalin ke repo.

Snapshot lokal di proyek lain tetap dipisahkan dari source production. Untuk PresKal web, source acuan sudah disalin read-only dari CT104 (`/opt/preskal/web`) ke `projects/preskal/production-web/`. Source aplikasi NOC/CVE belum ditemukan di workspace lokal dan belum disalin dari production.

Dokumentasi menginventarisasi 14 node yang digunakan sebagai jaringan NOC/SOC serta arsitektur dashboard lokal Next.js/Express/Socket.IO dengan modul SSH. Status dan inventory perlu direvalidasi saat runtime; dokumen mencatat sebagian data sebagai historis. Source aplikasi NOC sendiri belum ditemukan di workspace lokal.

NOC dan CVE direncanakan sebagai preset pada satu agen VPS. Jalur koneksi worker menggunakan Python Paramiko dari mesin lokal dan dokumentasi Tailscale. Aplikasi hanya boleh membaca konfigurasi akses dari lokasi asal di luar repository. Repo tidak berisi kredensial atau daftar host.

Pemeriksaan live yang dilakukan terbatas pada koneksi SSH ke Proxmox dan pembacaan source PresKal CT104. Tidak ada pemindaian host, perubahan konfigurasi, restart service, atau deployment.
