# Source proyek terintegrasi

Setiap folder di sini adalah salinan kerja yang terpisah dari sumber aslinya. Untuk komponen yang berjalan di production, VPS adalah sumber acuan; snapshot lokal hanya menjadi pembanding. Hasil pemeriksaan tidak menyatakan source lulus produksi.

Folder `preskal/production-web/` adalah snapshot read-only dari VPS production. Salinan workspace lokal tetap dipertahankan di `preskal/`. Folder asal dan server tidak ditimpa otomatis.

| Folder | Source | Status awal |
|---|---|---|
| `forex/` | `D:\coding\BOT_TRADING` | Snapshot workspace; `.env`, database, build, data pasar, dan log dikecualikan. `reports/trial_log.csv` dipertahankan sebagai bukti riset. Snapshot production belum diambil. |
| `crypto/` | `D:\coding\BOT_CYRPTO` | Snapshot workspace dan konfigurasi contoh; API key, wallet key, database, dan data operasional dikecualikan. Snapshot production belum diambil. |
| `vps/` | NOC production Tencent; dokumentasi di `D:\coding\vps_manajemen\data_vps_detail` | NOC menjadi pusat akses seluruh VPS. Source production disalin ke `vps/noc-production/`; inventory runtime, credential, key, database, backup, dan log tetap di server. |
| `store/` | `D:\coding\store.hanzserver.online` | Snapshot workspace source Go dan tes; binary, database, upload, dan konfigurasi rahasia dikecualikan. Snapshot production belum diambil. |
| `preskal/production-web/` | CT104, `/opt/preskal/web` | Snapshot source production disalin read-only melalui Proxmox pada 2026-10-11. Kredensial, environment, dependencies, build, data, backup, dan log dikecualikan. Lihat `SOURCE-PROVENANCE.md`. |
| `preskal/` | `D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi` | Snapshot workspace lokal terpisah; credential, sertifikat, build, cache, data, sesi, dan workflow operasional dikecualikan. Gunakan `production-web/` sebagai acuan source web yang live. |
| `truenas/` | Dokumentasi TrueNAS di luar repo | Scope agent direncanakan sebagai spesialis storage; belum ada source atau akses runtime yang disalin. |

Perubahan di monorepo tidak otomatis disinkronkan ke workspace sumber atau VPS. Semua pembaruan production perlu ditinjau dan diuji sebelum deployment terpisah.
