# DATS Command Center

Monorepo lokal untuk dashboard Virtual Office dan source proyek yang akan dipetakan serta diperbaiki bertahap. Kantor dan agent lama tetap simulasi; panel NOC mempunyai relay lokal serta adapter CEO Hermes CT105 yang memerlukan login NOC Commander.

## Struktur

- `dist/` — source dashboard DATS Virtual Office.
- `projects/forex/` — bot Forex MetaTrader 5, dashboard, backtest, dan tes.
- `projects/crypto/` — bot Solana/Crypto dan dashboard.
- `projects/vps/` — peta akses dan snapshot source production NOC Tencent di `noc-production/`.
- `projects/store/` — aplikasi toko Go.
- `projects/preskal/` — snapshot workspace PresKal; `projects/preskal/production-web/` adalah source web yang disalin read-only dari CT104 production.
- `projects/truenas/` — peta scope agent TrueNAS; belum berisi source atau koneksi runtime.
- `docs/AGENT-ROLES.md` — rancangan peran agent di bawah CEO.
- `docs/MODEL-ROUTING.md` — usulan empat combo, cadangan lintas keluarga, dan batas hasil uji reasoning; seluruh ID dipetakan dalam `docs/MODEL-ECOSYSTEMS.md`.
- `docs/DASHBOARD-README.md` — panduan dashboard sebelum monorepo disusun.

## Pengembangan Dashboard

Gunakan Node.js sesuai `package.json`.

```powershell
npm ci
npm test
npm run dev
```

Dashboard tetap berjalan sebagai aplikasi buildless; source UI berada di `dist/`.

Tombol **NOC** membuka login dan kendali NOC lewat Tailscale. Perintah CEO Hermes mempunyai divisi Production/NOC, Development, dan Release; aksi berisiko tetap menunggu Commander. Konfigurasi backend berada di `.env.local`, mengikuti `.env.example`. Lihat [panduan integrasi](docs/NOC-INTEGRATION.md) untuk alur login, safeguard, batas dukungan, dan verifikasi.

Server sesi pengembangan tersedia di `http://127.0.0.1:12801` (`npm run dev -- --port 12801`). Inferensi Hermes CT105 tanpa tools telah diverifikasi. Login NOC production masih terhalang konfigurasi upstream: captcha aktif tetapi sitekey Turnstile kosong. Autentikasi tidak dilewati; kendali production belum diverifikasi.

Chat utama CEO memakai `dashboard-ceo-oracle` melalui `/api/office/plan`, dengan konteks percakapan, konfirmasi delegasi, antrean persisten maksimal tiga worker, dan eskalasi Oracle. Lima belas profil agent terpisah sudah dibuat di Hermes CT105. “Preskal aman?” menjadi pemeriksaan operasional berbasis bukti; akses service/log/dependensi masih membutuhkan integrasi NOC. Preset agent idle dapat diubah melalui **Pekerjaan Hermes**. Skill/demo kantor existing tetap simulasi. Lihat [panduan orkestrasi](docs/HERMES-ORCHESTRATION.md) dan [panduan konsultasi router](docs/ROUTER-DASHBOARD-API.md).

URL upstream adalah `https://ct101-router9.tail5b81a0.ts.net/v1`; kunci API tetap di konfigurasi Hermes CT105. Worker tidak memperoleh tools production bebas. Fixer membuat workspace terisolasi; tes aplikasi memerlukan sandbox terkonfigurasi. Deployment, draft PR otomatis, SSO, dan publikasi Cloudflare belum diaktifkan.

Observer VPS read-only (`config/vps-targets.json`, [docs/VPS-OBSERVER.md](docs/VPS-OBSERVER.md)) mengumpulkan bukti service, log, dan dependency PresKal/CT101-router/TrueNAS lewat SSH Tailscale terpin. Nonaktif sampai credential diisi di `.env.local`.

## Source Proyek

Sumber asli tetap berada di folder `D:\coding\...` atau VPS production sesuai komponennya. VPS production menjadi acuan source untuk aplikasi yang berjalan di sana; snapshot lokal dipertahankan sebagai pembanding. Jalankan pengujian tiap aplikasi dari folder proyek masing-masing dan ikuti README lokalnya. Credential, data operasional, sesi, binary build, dan cache tidak termasuk salinan repo.

Penambahan folder source tidak mengaktifkan bot, transaksi, atau deployment. Repo ini tersimpan di GitHub private `jamaahpees/dats-command-center`. Snapshot NOC masih memuat default inventory dan nilai sensitif yang tertanam dalam source; pengguna memilih mempertahankannya sementara di repo privat, sehingga riwayat Git tetap sensitif. Runtime/session/config/key baru tidak ditambahkan ke Git. Integrasi NOC memerlukan login eksplisit; server production dan gateway Hermes tidak diubah.
