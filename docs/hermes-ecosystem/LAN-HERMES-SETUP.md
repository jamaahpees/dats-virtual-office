# Hermes development melalui LAN

Checkpoint 14 Oktober 2026. Pengguna memberi host LAN sebagai pengganti development; Hermes lama CT105 tetap tersedia. Ini setup runtime development, bukan deployment dashboard atau cutover lifecycle.

## Host dan runtime

- SSH maintenance: `192.168.1.38`; API internal: `http://100.67.150.84:8642` melalui Tailscale.
- Linux x86_64, 8 CPU, RAM sekitar 8 GB. Resource teramati bukan jaminan concurrency.
- Source: `/usr/local/lib/hermes-agent`, revision `d3b25b52ad1318c526bdb259b600eeca3d5f38e6`, CLI Hermes 0.21.4; interpreter venv setelah lock sync Python 3.11.15 (Python OS 3.13.5).
- Dependency diselaraskan dengan lock upstream: `UV_PROJECT_ENVIRONMENT=venv ... uv sync --frozen --no-dev --extra messaging`.
- Service: `dats-hermes-gateway.service`, enabled/active. Home `/root/.hermes`, env bermode 0600. Gateway melayani 15 profil; bukan 100 proses.

Fingerprint SSH: `SHA256:oiubs3tn5nMIAmVuVaGZoJ3dM2Xm/DdsLG8mQLHHSp0`. Trust awal TOFU dari host pengguna, lalu dipin; belum diverifikasi independen.

## Konfigurasi backend

Salin contoh ke `.env.local`, isi credential dari penyimpanan privat:

```dotenv
HERMES_SSH_TRANSPORT=lan
HERMES_SSH_DOC="D:/path/private-lan-access.txt"
HERMES_SSH_HOSTKEY_SHA256=SHA256:verified-host-fingerprint
HERMES_SSH_KEY=
HEP_HERMES_BASE_URL=http://100.67.150.84:8642
HEP_HERMES_KEY_REF=HERMES_NATIVE_API_KEY
HERMES_NATIVE_API_KEY=<backend-only-root-api-key>
```

Mode LAN hanya menerima RFC1918 IPv4 eksplisit. Default tetap Tailscale. Browser tidak menerima SSH/provider/native API key. Env lokal lama dibackup privat sebelum perubahan.

Root dan setiap profil Hermes memakai `provider: custom`, `api_mode: chat_completions`, `base_url: https://ct101-router9.tail5b81a0.ts.net/v1`, dan `key_env: OPENAI_API_KEY`. Key provider berada pada env root **dan env tiap profil**, semuanya bermode 0600: secret scope multiplex tidak mewariskan key root. `API_SERVER_KEY` berbeda untuk root dan tiap profil. Jangan mengganti native key dengan provider key.

Combo: `dashboard-ceo-oracle`, `dashboard-low`, `dashboard-medium`, `dashboard-high`. `platform_toolsets.api_server` dan `platform_toolsets.cli` kosong. Tools produksi tidak diaktifkan. Service memakai UMask 0077, NoNewPrivileges, PrivateTmp, filesystem read-only kecuali Hermes home, serta restart on-failure.

## Menjalankan dan memeriksa

```powershell
npm ci
python -m pip install -r requirements-hermes-validation.txt
npm test
npm run dev
```

Buka `http://127.0.0.1:12801`. Periksa runtime tersimpan sebelum startup karena server normal dapat melanjutkan queue. Smoke verifikasi memakai state terisolasi dan `autoStart:false`.

Probe eksplisit: `node scripts/hermes-capabilities.cjs --live`. Collector memeriksa endpoint **loopback default**, sehingga bisa melaporkan unavailable ketika API Tailscale aktif. Untuk API aktual, gunakan diagnostic terautentikasi `GET /api/office/hermes/capabilities` pada dashboard. Nilai `live` membuktikan capability connectivity; `authority:legacy-dats`, `nativeLifecycleActive:false` tetap dipertahankan.

## Hasil dan sisa pekerjaan

Empat combo lulus inference canary tool-free; CEO menghasilkan JSON yang diminta. HTTP startup/login/native diagnostics lulus. Native CEO advisory juga lulus submit/idempotency, status, isolasi profil, reconnect setelah restart server lokal, SSE tool-free, dan stop hingga cancelled. UI memakai polling snapshot; session/memory multi-turn dan restart gateway Hermes belum menjadi acceptance penuh. Registry dinamis, skill installation, actor/grant controller produksi, dan single-dispatcher cutover masih tersisa. Setup ini tidak memberi izin transaksi/deploy.

Dokumen akses asli dan helper operator diabaikan Git; bukti tersanitasi ada di [EVIDENCE-INDEX.md](EVIDENCE-INDEX.md). Perubahan produksi memerlukan instruksi tersendiri.

## Catatan pemeliharaan

- Hermes custom provider dapat memakai placeholder bila `model.key_env` tidak ditetapkan, meskipun env sudah berisi key. Periksa referensi env sebelum mengganti credential.
- Respons error nonkosong tidak membuktikan inference berhasil. Validasi isi/kontrak respons, bukan hanya transport atau alias model.
- `uv sync --frozen` dapat mengganti interpreter venv sesuai lock dan menghapus pip/uv yang bukan dependency proyek. Periksa executable venv serta dependency lock; jangan menganggap hilangnya `python -m pip` sebagai kegagalan instalasi.
- Jangan menyimpulkan native API mati dari probe loopback ketika listener dikonfigurasi pada Tailscale. Catat endpoint dan scope auth yang benar-benar diuji.
