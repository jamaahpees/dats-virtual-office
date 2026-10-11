# DATS Command Center

Monorepo lokal untuk dashboard Virtual Office dan source proyek yang akan dipetakan serta diperbaiki bertahap. Semua integrasi dashboard masih simulasi lokal.

## Struktur

- `dist/` — source dashboard DATS Virtual Office.
- `projects/forex/` — bot Forex MetaTrader 5, dashboard, backtest, dan tes.
- `projects/crypto/` — bot Solana/Crypto dan dashboard.
- `projects/vps/` — ringkasan peta akses; source aplikasi NOC/CVE belum ditemukan atau disalin.
- `projects/store/` — aplikasi toko Go.
- `projects/preskal/` — snapshot workspace PresKal; `projects/preskal/production-web/` adalah source web yang disalin read-only dari CT104 production.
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

DATS Office masih simulasi lokal. Penambahan folder source tidak mengaktifkan bot, adapter produksi, VPS, transaksi, atau deployment. Repo ini tersimpan di GitHub private `jamaahpees/dats-command-center`. Akses Paramiko melalui Tailscale digunakan hanya untuk menyalin snapshot source PresKal secara read-only; server tidak diubah. Source aplikasi NOC/CVE belum tersedia di repo.
