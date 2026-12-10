# Panduan menjalankan dan gate deployment

Dokumen ini bukan izin deploy. Dashboard tetap lokal; runtime Hermes development LAN dan native capability Tailscale sudah aktif. Lifecycle native belum dimigrasikan. Setup: [LAN-HERMES-SETUP.md](LAN-HERMES-SETUP.md).

1. Gunakan Node sesuai `package.json`, Python 3.11+, lalu `npm ci` dan `python -m pip install -r requirements-hermes-validation.txt`.
2. Jalankan `npm test`. Baca skip/failure; tes fixture bukan readiness remote.
3. Jalankan `npm run dev`. Buka `http://127.0.0.1:12801`; tidak ada build bundler. CLI existing memuat `.env.local`; periksa konfigurasi lokal sebelum menjalankan layanan.
4. `GET /api/office/hermes/capabilities` mengembalikan 503 saat adapter belum dikonfigurasi; login Commander wajib ketika auth aktif. Ini kondisi aman, bukan kegagalan UI.
5. Untuk diagnostik native saja, isi backend `HEP_HERMES_BASE_URL` dari listener terverifikasi, `HEP_HERMES_KEY_REF` dengan nama env key, dan env tersebut. Jangan menyalin key ke browser atau mengganti combo 9Router. Variabel ini milik adapter DATS, bukan native Hermes flags.
6. Sebelum canary native: audit tool scope/actor, authenticated capability, profile/session/run semantics, ID/idempotency, stop/reconnect, evidence/reviewer. Jangan mengaktifkan native API default tools hanya demi mendapat respons 200.
7. Deployment/cutover memerlukan instruksi tersendiri, backup/restore teruji, immutable revision, drain/fence dispatcher lama, canary read-only, dan rollback dengan reconciliation. Belum dijalankan.

Probe eksplisit baca-saja: `node scripts/hermes-capabilities.cjs --live`. Memerlukan SSH terpin melalui transport backend yang dikonfigurasi (default Tailscale, LAN opt-in). Probe loopback default terpisah dari API Tailscale aktual. Membuka dashboard tidak memicu probe SSH ini.

## Menjalankan advisory native lokal

Konfigurasi backend privat: `HEP_NATIVE_ADVISORY=true`, `HEP_HERMES_BASE_URL` ke origin native privat terverifikasi, `HEP_HERMES_CEO_KEY_REF=HERMES_NATIVE_CEO_API_KEY`, dan key khusus profil pada env tersebut. `.env.example` tetap default false. Provider 9Router dan key native berbeda; jangan memasukkannya ke browser. Profil `dats-ceo` wajib memakai combo `dashboard-ceo-oracle` dengan toolsets API/CLI nonaktif.

Jalankan `npm run dev`, login Commander di `http://127.0.0.1:12801`, buka CEO → Ruang Diskusi. Submit mengembalikan 202 dan UI polling; refresh memakai request yang sama. Tombol lanjut/stop tersedia; stop belum selesai sampai native terminal. Canary E12 sudah memverifikasi jalur lokal ini. Origin HTTPS/reverse-proxy publik dan deployment belum diterima pada tahap ini. Untuk rollback/lock recovery gunakan [ROLLBACK-RUNBOOK.md](ROLLBACK-RUNBOOK.md).

Backend native mengiklankan `eventsAvailable:true`; UI membaca batch `GET .../{requestId}/events` dengan `X-DATS-Event-Cursor` opsional lalu selalu merekonsiliasi snapshot. Tidak ada key native pada browser. Cursor hanya proyeksi gateway sementara; jangan memperlakukan cursor tersimpan sebagai replay upstream. Batch timeout/malformed/offline memakai snapshot polling tanpa mengirim ulang run. Endpoint events tidak memberi izin tools atau deploy.
