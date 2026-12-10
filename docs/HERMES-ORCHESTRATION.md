# Orkestrasi Hermes DATS

## Checkpoint migrasi native

Plan Hermes Ecosystem 1.1 sedang diintegrasikan; lihat [status](hermes-ecosystem/IMPLEMENTATION-STATUS.md) dan [migration map](hermes-ecosystem/migration-map.md). Source native profiles/session/skills/runs/Kanban/dispatcher ditemukan, tetapi readiness native API belum terbukti. Penjelasan antrean di bawah menggambarkan implementasi existing: **DATS Node masih authoritative untuk lifecycle tugas**, Hermes `AIAgent` menjadi runtime inference. Gateway capability baru hanya diagnostik GET terautentikasi; tidak mengaktifkan API/service/tools, tidak mengirim run dan tidak mengambil ownership queue. Tidak ada deployment pada pekerjaan ini.

Dashboard lokal tersedia pada `http://127.0.0.1:12801`. Akses antarperangkat hanya lewat Tailscale, misalnya `npm run dev -- --host 100.98.48.33 --port 12801`; Host publik ditolak. Jalankan `npm ci`, `npm test`, lalu `npm run dev`. Source UI tetap buildless dalam `dist/`; `AGENTS.md` dipertahankan.

## Alur Commander

1. Kirim tujuan pada chat CEO. Oracle adalah agent Hermes `dats-ceo` melalui `AIAgent`, dengan combo tetap `dashboard-ceo-oracle` dan tools dinonaktifkan. DATS meneruskan input, menjaga state/guard, lalu memvalidasi JSON rencana; planner CEO tidak memanggil endpoint model langsung.
2. Tinjau panel **Pekerjaan Hermes**, lalu klik **Konfirmasi delegasi**. Memuat halaman atau membuat rencana tidak menjalankan worker.
3. Pantau antrean, checkpoint, bukti, dan eskalasi. Permintaan dengan scope yang sama merujuk tugas aktif; konfirmasi ulang karena retry jaringan tidak membuat tugas baru. Gunakan **Jeda tugas**, **Lanjutkan tugas**, atau **Batalkan tugas** sesuai kebutuhan. Resume memakai persetujuan dan scope semula; operasi remote yang sudah terkirim tidak dapat ditarik kembali.
4. Preset dan standby dapat diubah secara eksplisit ketika agent idle. CEO tetap memakai combo Oracle.

Contoh `preskal aman}` menjadi `application_health` untuk PresKal, bukan absensi heartbeat. Cakupan operasional meliputi HTTP, service, error, dan dependensi. Bukti HTTP saja tidak menyelesaikan pemeriksaan keseluruhan.

## Runtime dan kebijakan

Lima belas profil `dats-*` telah dibuat di Hermes CT105: CEO, PresKal, Forex, Crypto, Store, NOC, CVE, Router, TrueNAS, lima Fixer per repo, dan Release. Konfigurasi sumber ada dalam `config/agent-profiles.json`. Preset efektif dan status agent disimpan backend serta diteruskan per invocation; DATS adalah dashboard/control plane, sedangkan Hermes tetap engine/gateway AI.

Antrean Node dan batas Linux `flock` pada CT105 membatasi tiga worker bersamaan. CEO memiliki jalur koordinasi terpisah. Satu agent menangani satu pekerjaan sekaligus; gangguan production mendapat slot berikutnya tanpa menghentikan tugas aktif. Tidak ada pemantauan berkala otomatis.

Chat tiap agent menggabungkan persona dari profil `config/agent-profiles.json`, Soul Hermes profil `dats-<agentId>`, dan skill pilihan Commander yang sudah divalidasi terhadap role. Preset Low memberi jawaban ringkas dan analisis dasar; Medium memisahkan bukti, asumsi, serta tindak lanjut; High membandingkan hipotesis, risiko, dan kebutuhan verifikasi. Preset CEO Oracle memecah tujuan menjadi delegasi dan menandai approval. Mengubah preset tidak mengubah persona/Soul, whitelist skill, otonomi, safeguard, atau izin. Tool chat tetap nonaktif.

Agent yang tidak mampu segera melapor ke Oracle. Oracle memilih analisis tambahan dari spesialis sesuai bidang dan scope, maksimal tiga putaran sebelum kembali ke Commander. Pendapat peer tidak menjadi bukti perbaikan kode atau kesehatan aplikasi. Eskalasi tidak memberikan approval baru.

State backend berada pada `logs/office-runtime/state.json`, ditulis atomik dan dilindungi lease proses. Restart memulihkan task ID, fingerprint persetujuan, dependency, checkpoint, jeda, dan batas eskalasi. Operasi yang tersedia meliputi observasi baca-saja, analisis, edit workspace Development terisolasi, serta repair tunnel TrueNAS yang dibatasi di bawah. Fixer merekonsiliasi batch edit yang sudah disimpan; tidak mengulang model setelah patch diterapkan. Operasi production yang hasilnya tidak diketahui tidak boleh dikirim ulang secara spekulatif.

## Repair TrueNAS seperti CLI dengan safeguard

Permintaan eksplisit **“Perbaiki kedua tunnel TrueNAS”** menghasilkan `infra_repair` dengan parameter `{target:"truenas",connector:"all"}`; pilihan connector lain adalah `nas` atau `docker`. Permintaan cek kondisi tetap `application_health`. Setelah konfirmasi delegasi Commander, agent menjalankan inspeksi, keputusan Oracle terstruktur, executor tetap, verifikasi, dan laporan otomatis. Health check yang sedang gagal tidak menjadi dependency repair karena diagnosis sudah termasuk dalam tugas.

Oracle hanya memilih `start`, `restart`, atau `none`. Executor hanya menyentuh `dats-nas-truenas-root-tunnel` dan `dats-docker-trunas-tunnel` existing dengan identitas/konfigurasi aman yang terverifikasi. Container sehat tidak diubah. Receipt dipersist sebelum send; hasil tidak pasti dipulihkan dengan inspeksi tanpa replay. Batas satu start dan satu restart per connector per insiden serta cooldown sepuluh menit berlaku lintas tugas. Bukti fresh setiap connector dan origin Nextcloud menentukan penyelesaian; kegagalan langsung menjadi `awaiting_commander`.

Jeda menghentikan langkah berikutnya; lanjutkan menunggu invocation lama berhenti dan merekonsiliasi checkpoint tanpa persetujuan ulang. Tidak ada instalasi/recreation, DNS, credential, data/storage/database, container aplikasi, atau SMB. SSH hanya Tailscale terpin; backend menyelesaikan secret tanpa mengirim nilainya ke model. Ini belum mengaktifkan perbaikan kode/deployment production umum. Detail dan peta perubahan: [TRUENAS-REPAIR-RUNBOOK.md](TRUENAS-REPAIR-RUNBOOK.md).

## API dan pemisahan data

- `GET /api/office/state`: snapshot kanonik backend.
- `POST /api/office/plan` `{prompt}`: rencana dengan konteks backend, maksimal enam langkah.
- `POST /api/office/discussion` `{prompt}`: konsultasi CEO advisory dengan combo `dashboard-ceo-oracle`; tidak menghasilkan rencana atau task.
- `POST /api/office/plans/:id/confirm` `{}`: konfirmasi Commander yang idempotent.
- `POST /api/office/tasks/:id/cancel` `{}`: batalkan tugas; hasil terlambat diabaikan.
- `POST /api/office/tasks/:id/pause` `{}`: jeda tanpa menghapus checkpoint.
- `POST /api/office/tasks/:id/resume` `{}`: lanjutkan scope yang sama setelah worker lama berhenti; hasil tidak pasti direkonsiliasi.
- `PATCH /api/office/agents/:id` `{preset}` atau `{enabled}`: preferensi agent idle.

Host loopback dan Origin yang sama wajib; mutasi menerima JSON terbatas. Endpoint CEO plan dan discussion berjalan melalui bridge Hermes, bukan Router Advisor 9Router langsung. Discussion membatasi ukuran, laju, jumlah request serentak, dan output; tools nonaktif. Ini belum autentikasi publik/SSO. Jangan memublikasikan API ini sebelum autentikasi Commander diterapkan. Secret dan sesi NOC tetap backend. UI membaca snapshot backend; laporan chat ditautkan task ID. Scene dan demo kantor existing tetap simulasi lokal, bukan bukti operasi VPS.

## Batas dukungan saat ini

- Planner, chat dan worker utama menggunakan Hermes `AIAgent` melalui gateway yang sudah dikonfigurasi; tools tetap kosong untuk planner/chat/worker analisis. Backend hanya menjalankan konektor observasi dengan argv allowlist dan mengirim bukti tersanitasi ke worker Hermes; tidak menyediakan shell production bebas.
- `storage_audit` hanya membaca filesystem root CT101, ringkasan `docker system df`, dan ukuran/mount container `9router` serta `10router`. Task baru selesai setelah semua bukti segar tersedia. Audit tidak menghapus cache, image, volume, backup, konfigurasi, database, atau data aplikasi.
- PresKal/Store mempunyai target URL. Sejak `docs/VPS-OBSERVER.md`, service, log, dan dependency PresKal/CT101-router/TrueNAS dapat dikumpulkan read-only lewat SSH Tailscale terpin dari backend, sehingga `application_health` bisa selesai dengan bukti `service`/`errors`/`dependencies` terverifikasi. Fitur ini nonaktif sampai Commander mengisi credential di `.env.local`. Inventory NOC penuh, CVE, dan kontrol router tetap lewat sesi NOC yang masih terhalang Turnstile. Kekurangan bukti menghasilkan eskalasi/hambatan, bukan klaim sehat.
- Fixer mengerjakan salinan source lokal yang tersedia dengan fingerprint. Kesamaan snapshot dengan production terbaru perlu diverifikasi sebelum release. Tes aplikasi memerlukan sandbox terisolasi dan image lokal terpin; default belum dikonfigurasi. Lihat `DEVELOPMENT-FIXER.md`.
- Integrasi otomatis draft PR GitHub, deployment Release, SSO, publikasi Cloudflare, dan perubahan production umum belum diaktifkan. Pengecualian terbatas adalah `infra_repair` dua tunnel existing di atas. `release_plan` menghasilkan analisis saja.

## Verifikasi 11 Oktober 2026

Hasil historis berikut mendahului penambahan repair/pause/resume; jangan memakainya sebagai bukti bahwa suite perubahan terbaru lulus. Jalankan `npm ci` dan `npm test`; suite executor kini memerlukan Python, dengan `HERMES_PYTHON` untuk memilih interpreter. Paramiko hanya diperlukan pada akses live. Live smoke repair tidak boleh menghentikan konektor sehat; cukup inspeksi/no-op melalui Tailscale.

`npm test` lulus untuk core, UI, API, antrean, konkurensi, dependency, deduplikasi, cancellation, recovery, eskalasi tiga putaran, guard, dan workspace Fixer. Uji live membuktikan 15 profil tersedia, Oracle terstruktur, proposal Fixer sintetis, serta batas remote tiga worker. Pemeriksaan PresKal mengembalikan bukti HTTPS belum terjangkau; tidak ada hasil sehat palsu. Planner live memahami `preskal aman}` dengan benar. Tugas live tetap menunggu klik Commander.

QuantDinger CT105 telah dihapus sesuai konfirmasi Commander; hasil lengkap ada dalam `QUANTDINGER-REMOVAL.md`. Runtime Hermes tetap tersedia.
