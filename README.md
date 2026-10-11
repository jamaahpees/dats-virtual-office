# DATS Command Center

Monorepo lokal untuk dashboard Virtual Office dan source proyek yang akan dipetakan serta diperbaiki bertahap. Semua integrasi dashboard masih simulasi lokal.

## Struktur

- `dist/` — source dashboard DATS Virtual Office.
- `projects/forex/` — bot Forex MetaTrader 5, dashboard, backtest, dan tes.
- `projects/crypto/` — bot Solana/Crypto dan dashboard.
- `projects/vps/` — belum ada source aplikasi lokal; inventarisasi dari dokumentasi/VPS via Tailscale masih diperlukan.
- `projects/store/` — aplikasi toko Go.
- `projects/preskal/` — aplikasi PresKal, termasuk source web/mobile dan tes yang tersedia saat salinan dibuat.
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

Sumber asli tetap berada di folder `D:\coding\...`. Jalankan pengujian tiap aplikasi dari folder proyek masing-masing dan ikuti README lokalnya. Credential, data operasional, sesi, binary build, dan cache tidak termasuk salinan repo.

DATS Office masih simulasi lokal. Penambahan folder source tidak mengaktifkan bot, adapter produksi, VPS, transaksi, atau deployment. Repo ini tersimpan di GitHub private `jamaahpees/dats-command-center`. Akses VPS melalui Paramiko/Tailscale belum diuji atau diaktifkan.
