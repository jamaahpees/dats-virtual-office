# VPS / NOC / CVE

Peta akses VPS dan dokumentasi operasional berasal dari `D:\coding\vps_manajemen\data_vps_detail`. Folder itu memuat konfigurasi dan kredensial SSH/API dalam teks biasa, sehingga file asli, key, backup, log, dan skrip task tidak disalin ke repo.

Source di proyek lain yang saat ini tersalin berasal dari workspace lokal. Untuk komponen yang hidup di VPS production, snapshot source production menjadi referensi utama setelah hostname dan direktori aplikasi ditetapkan.

Dokumentasi menginventarisasi 14 node yang digunakan sebagai jaringan NOC/SOC serta arsitektur dashboard lokal Next.js/Express/Socket.IO dengan modul SSH. Status dan inventory perlu direvalidasi saat runtime; dokumen mencatat sebagian data sebagai historis. Source aplikasi NOC sendiri belum ditemukan di workspace lokal.

NOC dan CVE direncanakan sebagai preset pada satu agen VPS. Jalur koneksi worker menggunakan Python Paramiko dari mesin lokal dan dokumentasi Tailscale. Aplikasi hanya boleh membaca konfigurasi akses dari lokasi asal di luar repository. Repo tidak berisi kredensial atau daftar host.

Tahap mapping saat ini hanya menggunakan ringkasan dokumentasi. Task eksplisit selanjutnya diperlukan sebelum pemeriksaan live; tidak ada SSH, pemindaian host, atau perubahan server yang dijalankan saat menyusun repository.
