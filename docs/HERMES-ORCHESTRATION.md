# Orkestrasi Hermes DATS

Dashboard lokal tersedia pada `http://127.0.0.1:12801`. Jalankan `npm ci`, `npm test`, lalu `npm run dev`. Source UI tetap buildless dalam `dist/`; `AGENTS.md` dipertahankan.

## Alur Commander

1. Kirim tujuan pada chat CEO. Oracle menggunakan konteks percakapan terakhir dan menyusun langkah terstruktur; target ambigu meminta klarifikasi.
2. Tinjau panel **Pekerjaan Hermes**, lalu klik **Konfirmasi delegasi**. Memuat halaman atau membuat rencana tidak menjalankan worker.
3. Pantau antrean, checkpoint, bukti, dan eskalasi. Permintaan dengan scope yang sama merujuk tugas aktif; konfirmasi ulang karena retry jaringan tidak membuat tugas baru.
4. Preset dan standby dapat diubah secara eksplisit ketika agent idle. CEO tetap memakai combo Oracle.

Contoh `preskal aman}` menjadi `application_health` untuk PresKal, bukan absensi heartbeat. Cakupan operasional meliputi HTTP, service, error, dan dependensi. Bukti HTTP saja tidak menyelesaikan pemeriksaan keseluruhan.

## Runtime dan kebijakan

Lima belas profil `dats-*` telah dibuat di Hermes CT105: CEO, PresKal, Forex, Crypto, Store, NOC, CVE, Router, TrueNAS, lima Fixer per repo, dan Release. Konfigurasi sumber ada dalam `config/agent-profiles.json`. Preset efektif dan status agent disimpan backend serta diteruskan per invocation; default Hermes/gateway tidak diganti.

Antrean Node dan batas Linux `flock` pada CT105 membatasi tiga worker bersamaan. CEO memiliki jalur koordinasi terpisah. Satu agent menangani satu pekerjaan sekaligus; gangguan production mendapat slot berikutnya tanpa menghentikan tugas aktif. Tidak ada pemantauan berkala otomatis.

Agent yang tidak mampu segera melapor ke Oracle. Oracle memilih analisis tambahan dari spesialis sesuai bidang dan scope, maksimal tiga putaran sebelum kembali ke Commander. Pendapat peer tidak menjadi bukti perbaikan kode atau kesehatan aplikasi. Eskalasi tidak memberikan approval baru.

State backend berada pada `logs/office-runtime/state.json`, ditulis atomik dan dilindungi lease proses. Restart memulihkan task ID, fingerprint persetujuan, dependency, checkpoint, dan batas eskalasi. Operasi yang saat ini tersedia hanya observasi baca-saja, analisis, serta edit workspace Development terisolasi. Fixer merekonsiliasi batch edit yang sudah disimpan; tidak mengulang model setelah patch diterapkan. Operasi production yang hasilnya tidak diketahui tidak boleh dikirim ulang secara spekulatif.

## API dan pemisahan data

- `GET /api/office/state`: snapshot kanonik backend.
- `POST /api/office/plan` `{prompt}`: rencana dengan konteks backend, maksimal enam langkah.
- `POST /api/office/plans/:id/confirm` `{}`: konfirmasi Commander yang idempotent.
- `POST /api/office/tasks/:id/cancel` `{}`: batalkan tugas; hasil terlambat diabaikan.
- `PATCH /api/office/agents/:id` `{preset}` atau `{enabled}`: preferensi agent idle.

Host loopback dan Origin yang sama wajib; mutasi menerima JSON terbatas. Ini belum autentikasi publik/SSO. Jangan memublikasikan API ini sebelum autentikasi Commander diterapkan. Secret dan sesi NOC tetap backend. UI membaca snapshot backend; laporan chat ditautkan task ID. Scene dan demo kantor existing tetap simulasi lokal, bukan bukti operasi VPS.

## Batas dukungan saat ini

- Worker Hermes menggunakan tools kosong. Backend mengumpulkan observasi HTTPS pada target yang terdaftar dan meminta model menganalisis bukti; tidak menyediakan shell production bebas.
- PresKal/Store mempunyai target URL. Sejak `docs/VPS-OBSERVER.md`, service, log, dan dependency PresKal/CT101-router/TrueNAS dapat dikumpulkan read-only lewat SSH Tailscale terpin dari backend, sehingga `application_health` bisa selesai dengan bukti `service`/`errors`/`dependencies` terverifikasi. Fitur ini nonaktif sampai Commander mengisi credential di `.env.local`. Inventory NOC penuh, CVE, dan kontrol router tetap lewat sesi NOC yang masih terhalang Turnstile. Kekurangan bukti menghasilkan eskalasi/hambatan, bukan klaim sehat.
- Fixer mengerjakan salinan source lokal yang tersedia dengan fingerprint. Kesamaan snapshot dengan production terbaru perlu diverifikasi sebelum release. Tes aplikasi memerlukan sandbox terisolasi dan image lokal terpin; default belum dikonfigurasi. Lihat `DEVELOPMENT-FIXER.md`.
- Integrasi otomatis draft PR GitHub, deployment Release, SSO, publikasi Cloudflare, dan eksekusi perubahan production belum diaktifkan. `release_plan` menghasilkan analisis saja.

## Verifikasi 11 Oktober 2026

`npm test` lulus untuk core, UI, API, antrean, konkurensi, dependency, deduplikasi, cancellation, recovery, eskalasi tiga putaran, guard, dan workspace Fixer. Uji live membuktikan 15 profil tersedia, Oracle terstruktur, proposal Fixer sintetis, serta batas remote tiga worker. Pemeriksaan PresKal mengembalikan bukti HTTPS belum terjangkau; tidak ada hasil sehat palsu. Planner live memahami `preskal aman}` dengan benar. Tugas live tetap menunggu klik Commander.

QuantDinger CT105 telah dihapus sesuai konfirmasi Commander; hasil lengkap ada dalam `QUANTDINGER-REMOVAL.md`. Runtime Hermes tetap tersedia.
