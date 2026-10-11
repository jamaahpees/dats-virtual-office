# DATS Command Center

Monorepo lokal untuk dashboard Virtual Office dan source proyek yang akan dipetakan serta diperbaiki bertahap. Semua integrasi dashboard masih simulasi lokal.

## Struktur

- `dist/` — source dashboard DATS Virtual Office.
- `projects/forex/` — bot Forex MetaTrader 5, dashboard, backtest, dan tes.
- `projects/crypto/` — bot Solana/Crypto dan dashboard.
- `projects/vps/` — peta akses dan snapshot source production NOC Tencent di `noc-production/`.
- `projects/store/` — aplikasi toko Go.
- `projects/preskal/` — snapshot workspace PresKal; `projects/preskal/production-web/` adalah source web yang disalin read-only dari CT104 production.
- `projects/truenas/` — peta scope agent TrueNAS; belum berisi source atau koneksi runtime.
- `docs/AGENT-ROLES.md` — rancangan peran agent di bawah CEO.
- `docs/DASHBOARD-README.md` — panduan dashboard sebelum monorepo disusun.

## Pengembangan Dashboard

Gunakan Node.js sesuai `package.json`.

```powershell
npm ci
npm test
npm run dev
```

Dashboard tetap berjalan sebagai aplikasi buildless; source UI berada di `dist/`.

## Source Proyek

Sumber asli tetap berada di folder `D:\coding\...` atau VPS production sesuai komponennya. VPS production menjadi acuan source untuk aplikasi yang berjalan di sana; snapshot lokal dipertahankan sebagai pembanding. Jalankan pengujian tiap aplikasi dari folder proyek masing-masing dan ikuti README lokalnya. Credential, data operasional, sesi, binary build, dan cache tidak termasuk salinan repo.

DATS Office masih simulasi lokal. Penambahan folder source tidak mengaktifkan bot, adapter produksi, VPS, transaksi, atau deployment. Repo ini tersimpan di GitHub private `jamaahpees/dats-command-center`. Akses Paramiko melalui Tailscale digunakan hanya untuk menyalin snapshot source PresKal dan NOC secara read-only; server tidak diubah.
