# VPS / NOC / CVE

Peta akses VPS dan dokumentasi operasional berasal dari `D:\coding\vps_manajemen\data_vps_detail`. Folder itu memuat konfigurasi dan kredensial SSH/API dalam teks biasa, sehingga file asli, key, backup, log, dan skrip task tidak disalin ke repo.

NOC yang memantau dan menyimpan jalur akses seluruh VPS berjalan di Tencent. Source production Rust aktif disalin secara read-only dari `/home/ubuntu/noc-rust/` ke `noc-production/`; snapshot lokal hanya menjadi pembanding. NOC adalah broker akses infrastruktur di bawah kendali CEO, bukan parent untuk agent aplikasi. Agent aplikasi meminta akses server melalui safeguard NOC.

Dokumentasi eksternal menginventarisasi node dan kredensial, serta sebagian isinya sudah kedaluwarsa. Pemeriksaan live read-only menemukan proses `noc-rust` aktif di Tencent; source di production menjadi acuan. Database, inventory host, credentials/jalur akses, konfigurasi environment, dan data runtime NOC tetap di server dan tidak disimpan dalam repo.

NOC dan CVE direncanakan sebagai preset pada satu agen VPS. Jalur koneksi worker menggunakan Python Paramiko dari mesin lokal dan dokumentasi Tailscale. Aplikasi hanya boleh membaca konfigurasi akses dari lokasi asal di luar repository. Repo tidak berisi kredensial atau daftar host.

Pemeriksaan live terbatas pada SSH ke Proxmox untuk membaca status source CT101/CT104 dan menyalin source PresKal CT104, serta SSH Tailscale Tencent untuk membaca source NOC aktif. CT101 saat ini memperlihatkan container `9router` dan `10router`; PresKal web ada di CT104 (`preskal-web`, HTTP 200 lokal). Tidak ada pemindaian fleet, pengambilan inventory/runtime data, perubahan konfigurasi, restart service, atau deployment. Jika angka 101 merujuk ID node NOC, bukan Proxmox VMID 101, pemetaan ID tersebut masih perlu dicocokkan.
