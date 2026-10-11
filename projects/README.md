# Source proyek terintegrasi

Setiap folder di sini adalah salinan kerja yang terpisah dari folder sumber aslinya. Hasil pemeriksaan tidak menyatakan source lulus produksi.

Salinan yang ada saat repo awal dibuat berasal dari workspace lokal. VPS production menjadi sumber kebenaran untuk source yang memang berjalan di server; sinkronisasi production masih menunggu pemilihan host dan salinan read-only yang aman. Folder asal dan repo GitHub tidak ditimpa otomatis.

| Folder | Source | Status awal |
|---|---|---|
| `forex/` | `D:\coding\BOT_TRADING` | Source dan tes disalin; `.env`, database, build, data pasar, dan log dikecualikan. `reports/trial_log.csv` dipertahankan sebagai bukti riset. |
| `crypto/` | `D:\coding\BOT_CYRPTO` | Source dan konfigurasi contoh; API key, wallet key, database, dan data operasional dikecualikan. |
| `vps/` | `D:\coding\vps_manajemen\data_vps_detail` | Folder akses memuat dokumen, skrip diagnostik, kredensial, key, backup, dan hasil pemeriksaan. Hanya ringkasan dokumentasi yang disalin; akses dan secret tetap di luar repo. |
| `store/` | `D:\coding\store.hanzserver.online` | Source Go dan tes; binary, database, upload, dan konfigurasi rahasia dikecualikan. |
| `preskal/` | `D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi` | Source dan tes dari working tree lokal; credential, sertifikat, build, cache, data, sesi, dan workflow operasional dikecualikan. |

Source PresKal mencakup pekerjaan yang belum di-commit pada folder asal saat salinan dibuat. Perubahan yang dibuat dalam monorepo selanjutnya tidak otomatis disinkronkan ke folder sumber.
