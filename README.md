# DATS Command Center

DATS Command Center adalah kulit dashboard/control plane untuk Virtual Office, state, tugas, approval, dan safeguard. Hermes adalah engine/gateway AI bagi Oracle dan karyawan; pengganti development kini berada pada host LAN, sementara Hermes lama CT105 dipertahankan.

> Source repository tidak membuktikan bahwa Hermes, NOC, VPS, credential, atau hostname publik sedang terjangkau. Task simulasi OfficeCore bukan bukti operasi server. Catat bukti live terpisah dari test dan source inspection.

Verifikasi lokal terbaru 14 Oktober 2026: `npm ci`, `npm test`, dan smoke startup `npm run dev` lulus; migration freeze/check diperkeras, HEP-031 dan performance HEP-079 ditriase berbasis bukti, dan baseline Chrome lab tiga run direkam. Lihat [status dan gap tersisa](docs/hermes-ecosystem/IMPLEMENTATION-STATUS.md) serta [E21–E24](docs/hermes-ecosystem/EVIDENCE-INDEX.md). Cutover task Hermes belum aktif; total acceptance saat ini 2 verified, 9 implemented, 59 in-progress, 3 planned, 7 blocked.

## Migrasi ekosistem Hermes — checkpoint lokal

Plan terbaru `update/README_PLAN_MD.txt` dan paket Hermes Ecosystem Planning 1.1 sedang diintegrasikan. Baca [status implementasi](docs/hermes-ecosystem/IMPLEMENTATION-STATUS.md), [rencana bertahap](docs/hermes-ecosystem/IMPLEMENTATION-PLAN.md), dan [ownership state](docs/hermes-ecosystem/migration-map.md). **DATS Node masih mengelola task/lifecycle/queue. Migrasi parsial hanya mencakup session/run diskusi advisory CEO melalui opt-in native; cutover operasional belum dilakukan.**

Tersedia collector baca-saja eksplisit, validator kontrak job/question ledger, serta `GET /api/office/hermes/capabilities`. Route diagnostik memakai auth existing, menolak target publik dan tidak menjalankan model/tugas. Tanpa konfigurasi native, respons `503 blocked` adalah hasil yang diharapkan. Tujuh skill masih proposal disabled; bukan instalasi aktif.

Setup dependency validator Python sebelum pengujian:

```powershell
python -m pip install -r requirements-hermes-validation.txt
python -X utf8 scripts/hermes-contracts.py job config/hermes-ecosystem/examples/job-code-plan.example.json
python -X utf8 scripts/hermes-contracts.py ledger config/hermes-ecosystem/examples/question-ledger.example.json
```

Linux memakai `python3`. Validator selalu non-executable; digest tidak memberikan approval. Probe SSH terpin eksplisit: `node scripts/hermes-capabilities.cjs --live`. Probe tidak berjalan otomatis saat startup. Konfigurasi backend dijelaskan pada [.env.example](.env.example) serta [runbook](docs/hermes-ecosystem/DEPLOYMENT-RUNBOOK.md).

Checkpoint 14 Oktober 2026: Hermes 0.21.4 development terpasang melalui LAN `192.168.1.38`; native API melalui Tailscale `100.67.150.84:8642`. Empat combo 9Router lulus canary inference nyata; startup HTTP lokal, login dan capability terautentikasi lulus. Provider key hanya di backend. Lihat [setup LAN dan batas pengujian](docs/hermes-ecosystem/LAN-HERMES-SETUP.md). Dashboard belum di-commit/push/deploy; task/queue tetap dikelola DATS.

Jalur advisory native memakai `HEP_NATIVE_ADVISORY=true` (default nonaktif), `HEP_HERMES_CEO_KEY_REF=HERMES_NATIVE_CEO_API_KEY`, dan key khusus profil `dats-ceo` di backend. Login Commander tetap wajib pada loopback; mutasi memerlukan CSRF. UI menerima 202, membaca status native, melanjutkan request yang sama setelah putus koneksi, dan dapat meminta stop. Binding immutable disimpan sebelum submit; retry memakai idempotency key yang sama, dengan batas retry reservation 23 jam. Tools harus terverifikasi nonaktif sebelum setiap submit. [Canary E12](docs/hermes-ecosystem/evidence/native-advisory-live.json) mencatat delapan PASS advisory; [E13](docs/hermes-ecosystem/evidence/native-final-local-verification.json) mencatat full suite sebelum slice event lulus. Mode legacy tetap tersedia saat opt-in dimatikan.

UI kini membaca batch event tersanitasi dari gateway dan selalu memverifikasi hasil lewat snapshot. Cursor hanya menunjuk buffer gateway sementara; SSE Hermes konsumtif dan tidak menjanjikan replay native. [Canary E15](docs/hermes-ecosystem/evidence/native-event-live.json) mencatat lima PASS untuk proyeksi/dedup event, rekonsiliasi setelah restart lokal dan konteks dua giliran pada session native yang sama; task produksi nol. [E16](docs/hermes-ecosystem/evidence/native-event-local-verification.json) mencatat full suite terbaru lulus: grup native 68 tes, 67 lulus/1 skipped. HEP-008/010 verified hanya untuk advisory CEO dan proyeksi event terbatas; migrasi queue tetap belum selesai. Detail kontrak, fallback polling dan batas ada pada [CEO Discussion](docs/CEO-DISCUSSION.md).

## Mulai cepat

Checkpoint chat staf, skill dan sandbox lokal: [panduan konfigurasi](docs/hermes-ecosystem/LOCAL-CHAT-SKILLS-SANDBOX.md). `HEP_NATIVE_CHAT=true` memilih session/run Hermes dengan actor, employee, versi/digest dan combo Factory yang terikat; default tetap nonaktif. Backend membutuhkan key khusus setiap profil. [E17](docs/hermes-ecosystem/evidence/native-chat-live.json) mencatat canary terdahulu dua profil, tiga request model tool-free, isolasi dan memory setelah restart. Lampiran native ditolak 415; batal memutus polling tanpa mengklaim run Hermes berhenti. Profil diperiksa ulang sebelum submit dan penerimaan jawaban.

Skill sumber dipin dan dikarantina; 12 adaptasi `dats-*` telah lolos scanner native dan uji discovery/load pada 15 profil Hermes development LAN (180 pemeriksaan). [Panduan instalasi dan bukti](docs/hermes-ecosystem/NATIVE-SKILLS-INSTALLATION.md) mencatat revisi adaptasi, batas dan recovery. Dua entry tetap dikarantina. Tools chat tetap nonaktif; helper routing belum otomatis dikonsumsi backend, dan uji loader bukan bukti model memakai skill untuk menyelesaikan pekerjaan. Development fixer memerlukan engine Linux rootless, image digest-pinned lokal, serta `DATS_TEST_SANDBOX_TEST_ENTRYPOINTS` berisi daftar tes/helper/import tepercaya per target. Tanpa prasyarat ini, hasil patch tidak dianggap lulus tes aplikasi atau siap deploy.

Persyaratan: Node.js ^22.22.2 || ^24.15.0 || >=26.0.0, npm, dan Python (python di Windows atau python3 di Linux). Adapter SSH dan beberapa test executor memerlukan Python; koneksi SSH memerlukan Paramiko.

    npm ci
    python -m pip install -r requirements-hermes-validation.txt
    npm test
    npm run dev

Buka http://127.0.0.1:12801. Server development menerima loopback atau alamat Tailscale 100.64.0.0/10. Bind ke 0.0.0.0 dan alamat publik ditolak. Gunakan --port 12802 bila port utama sedang dipakai. Akses development lewat tailnet memerlukan bind ke IP Tailscale mesin. Source diedit langsung, lalu refresh browser; tidak ada bundler/hot reload.

## Status kemampuan

| Area | Implementasi source | Batas |
| --- | --- | --- |
| Virtual Office | Scene 3D, Base/Tim/Pekerjaan, diskusi/chat CEO dan simulasi tugas | Animasi/counter visual bukan bukti kerja agent |
| CEO Hermes | Oracle memanggil Hermes `AIAgent` memakai combo `dashboard-ceo-oracle`; DATS memvalidasi rencana, menyimpan task/approval, dan mengatur queue/checkpoint | Memerlukan konfigurasi dan runtime Hermes CT105 |
| Agent Factory | Katalog 100 spesialis inert; panel Tim mengelola draft, SOUL, combo, kandidat versi, evaluasi, aktivasi, drain, arsip, restore, dan usulan CEO. Worker Hermes hanya dimulai saat task mendelegasikan profil aktif | Tools tetap nonaktif dan guard tidak dapat diperluas; evaluasi kandidat fixture bukan uji live. Detail pada [panduan integrasi](docs/AGENT-FACTORY-MOSQUE-INTEGRATION.md) |
| Mosque Asset Kit | GLB standard/low berdiri di kiri CEO; landing mengikuti elevasi desk CEO, pintu menghadap CEO, mode interior/transparan, navigasi dan 24 saf tersedia | Render/GPU belum diuji di browser pada sesi ini; klip sujud karakter tidak disertakan paket |
| Jadwal Tarakan | Adapter EQuran mengambil provinsi, kota dan jadwal bulanan WITA; impor menyimpan kalender tanggal di localStorage | Otomasi tetap nonaktif setelah impor sampai Commander mencentang pemicu; pengujian memakai fixture API |
| Chat agent | Sesi per profil, preset, whitelist skill, penyimpanan lampiran | Adapter mengirim metadata/nama lampiran, bukan isi; tools Hermes chat dimatikan |
| VPS Observer | Adapter read-only terdaftar; audit CT101 mencakup disk root dan storage container 9router/10router; Hermes menganalisis bukti tersanitasi | SSH perlu credential backend dan host key pin; audit tidak menghapus cache/file |
| Development Fixer | Workspace terisolasi, patch artifact, fingerprint source | Test aplikasi perlu image sandbox lokal digest-pinned; tidak mengubah production |
| TrueNAS | Repair terbatas untuk dua tunnel existing | Tidak menyediakan shell bebas atau mengubah storage, database, SMB, DNS, dan pembuatan tunnel |
| Crypto | Dashboard paper, ringkasan PnL dan relay same-origin | Tidak menandatangani/mengirim transaksi nyata; route wallet/real diblokir; profit tidak dijamin |
| NOC | Relay dan sesi NOC dengan guard sendiri | Login upstream dapat terhambat; status sent tidak membuktikan perintah sukses |
| Release/GitHub | Perencana release dan helper draft PR tersedia di source | Tidak membuktikan worker menjalankan PR atau deploy otomatis |

Lihat [orkestrasi Hermes](docs/HERMES-ORCHESTRATION.md), [integrasi NOC](docs/NOC-INTEGRATION.md), [Fixer](docs/DEVELOPMENT-FIXER.md), [TrueNAS](docs/TRUENAS-REPAIR-RUNBOOK.md), dan [Crypto](docs/CRYPTO-SAFEGUARDS.md). Status live dalam dokumen dapat bersifat historis; cek kembali sebelum menyebut kondisi sekarang.

## Arsitektur

    Browser Commander
      ├─ UI buildless: dist/ + Three.js vendor lokal
      └─ HTTP same-origin → scripts/dev-server.cjs
           ├─ Office API/runtime state → tugas, approval, queue dan safeguard DATS
           ├─ Hermes AIAgent adapter → SSH terpin host development LAN → 9Router melalui Tailscale
           ├─ Native capability diagnostik → Hermes API melalui Tailscale
           ├─ NOC relay → NOC Tencent/VPS melalui Tailscale
           ├─ VPS observer → target read-only terkonfigurasi
           ├─ TrueNAS executor → tunnel allowlist melalui Tailscale
           └─ Crypto relay → paper bot loopback port 12803

    Cloudflare Tunnel (CT105) → 127.0.0.1:12801 → dashboard

Browser hanya mengakses origin dashboard. Provider key, SSH dan credential diselesaikan backend. Dashboard publik melalui Cloudflare Tunnel tidak mempublikasikan port agent/VPS. Development server menerima loopback/Tailscale; setup CT105 menggunakan hostname HTTPS yang diizinkan dan listener loopback. Koneksi backend ke Hermes/NOC/VPS mengikuti konfigurasi masing-masing.

Model memberi analisis/usulan. Backend memvalidasi schema, role, target, bukti, dan safeguard. Respons AI bukan persetujuan manusia; worker tidak mendapat shell production bebas.

## Struktur repository

- dist/ — source UI buildless, CSS, scene Three.js, aset dan office config.
- scripts/ — server, auth, API, planner/orchestrator, Hermes/NOC/Crypto relay, observer, fixer, executor dan deployment.
- config/ — profil Hermes, katalog Agent Factory, target observer dan manifest proyek.
- tests/ — tes Node/Python untuk core, UI, API, auth, adapter, guard, queue, executor dan relay.
- projects/ — snapshot/source Forex, Crypto, VPS/NOC, Store, PresKal dan peta TrueNAS.
- docs/ — blueprint, runbook, keamanan, deployment, model dan keputusan produk.
- logs/office-runtime/ — state dan lock runtime; jangan commit.

Source UI diedit di dist/ tanpa migrasi framework. Peta kode selengkapnya di [AGENTS.md](AGENTS.md). Three.js 0.128.0 sudah divendor; npm dependencies dipakai server dan test.

## Agent, Soul, preset dan skill

Paket Agent Factory terbaru: **0.4.0**, 100 template SOUL/kontrak **1.1.0**. Reset lokal mengarsipkan karyawan lama lalu membuat instance operasional baru dari template; tambahan staf dibuat sesuai kebutuhan, diberi nama, direview dan diaktifkan. Oracle memilih kompleksitas task/combo, menilai perkembangan, dan melaporkan kebutuhan staf bila tidak ada persona yang cocok. Level **1–999**/XP berasal dari task berbukti; tidak membuka izin produksi. Panduan, backup dan batas pengujian: [reset dan level Agent Factory](docs/AGENT-FACTORY-RESET-AND-LEVELS.md).

[config/agent-profiles.json](config/agent-profiles.json) memuat 15 profil Hermes:

| Divisi | Profil |
| --- | --- |
| Koordinasi | ceo |
| Production | preskal, forex, crypto, store, noc, cve, router, truenas |
| Development | fixer-preskal, fixer-forex, fixer-crypto, fixer-store, fixer-vps |
| Release | release |

Registry 15 profil di atas menjadi alias executor legacy; roster aktif dan SOUL berversi berasal dari Agent Factory. Whitelist chat di scripts/office-chat.cjs dan scripts/hermes-workers.cjs mencakup percakapan, kesehatan aplikasi, observasi infrastruktur, riset berita, analisis trading, perbaikan/review kode, review release, dan katalog vision/video/web/image. Skill dibatasi role. Kapabilitas eksternal harus didukung dan diverifikasi runtime; skill tidak memberikan izin OS atau VPS.

Combo default: CEO dashboard-ceo-oracle; PresKal/Forex/Crypto/Store/NOC/Router/TrueNAS dashboard-medium; CVE/Fixer/Release dashboard-high. Agent idle dapat memilih Low/Medium/High; CEO Oracle terkunci. Preset mengubah kedalaman analisis, bukan Soul, whitelist skill, otonomi, safeguard, atau izin.

Roster Hermes berbeda dari agent visual di dist/assets/office-config.json. Scene OfficeCore memiliki state simulasi tersendiri; animasi bukan sumber kebenaran backend.

## Alur kerja Commander

1. CEO Discussion untuk ideasi. Jawaban advisory tidak membuat task, approval, transaksi, atau deployment.
2. Chat CEO mengirim tujuan ke planner. Planner menghasilkan langkah terstruktur atau meminta klarifikasi.
3. Commander meninjau agent, target, parameter, dependency dan risiko, lalu mengonfirmasi delegasi.
4. Backend memvalidasi whitelist/schema/fingerprint/status agent dan deduplikasi scope. Maksimum tiga worker aktif.
5. Task menyimpan checkpoint dan bukti. Agent yang buntu dapat dieskalasikan ke Oracle/peer sampai batas putaran, lalu kembali ke Commander.
6. Commander dapat pause, resume atau cancel. Resume merekonsiliasi invocation/checkpoint. Operasi remote dengan hasil tak pasti tidak boleh diulang spekulatif.
7. Penyelesaian memerlukan bukti: health check perlu http, service, errors, dependencies yang terverifikasi; Fixer perlu test sandbox; repair tunnel perlu observasi pascaaksi.

State orkestrasi tersimpan atomik di logs/office-runtime/state.json dengan process lock. Restart menempatkan task berjalan ke rekonsiliasi. Chat/lampiran memiliki penyimpanan privat tersendiri. Jangan simpan secret/data operasional di localStorage.

## API utama

Semua API same-origin. Remote memerlukan sesi Commander; mutasi dashboard memakai X-DATS-CSRF. NOC menggunakan session dan X-NOC-CSRF tersendiri. Periksa implementasi sebelum mengubah kontrak.

| Endpoint | Fungsi |
| --- | --- |
| GET /api/auth/session, POST /api/auth/login, POST /api/auth/logout | Sesi dan autentikasi Commander |
| GET /api/office/state | Snapshot kanonik backend |
| POST /api/office/plan | Rencana CEO dari object prompt |
| POST /api/office/discussion | Konsultasi CEO advisory melalui Hermes; tidak membuat task |
| POST /api/office/plans/:id/confirm | Konfirmasi delegasi |
| POST /api/office/tasks/:id/pause, resume, cancel | Lifecycle task |
| GET/POST /api/office/chat/:agentId | Riwayat dan chat profil |
| GET/PATCH /api/office/chat/settings, PATCH /api/office/chat/agents/:id | Pengaturan chat dan agent |
| POST /api/office/attachments, GET/DELETE /api/office/attachments/:id | Lampiran privat |
| GET /api/router/status, POST /api/router/chat, POST /api/router/plan | Router Advisor mandiri; bukan jalur chat/delegasi CEO |
| /api/noc/*, /api/noc/ws/* | Relay NOC |
| /api/crypto/summary, /crypto/* | Ringkasan paper dan proxy Crypto |

Server memvalidasi host/origin, method, ukuran body, session, CSRF dan rate limit. Implementasi inti: scripts/office-orchestrator.cjs, scripts/office-chat.cjs, scripts/auth-gate.cjs, scripts/noc-relay.cjs, scripts/crypto-relay.cjs.

## Modul operasi

### NOC dan VPS Observer

NOC menjadi broker inventory/kendali VPS; agent lain tidak menerima SSH bebas. Observer read-only memeriksa target terdaftar pada config/vps-targets.json. Credential dan fingerprint host key berasal dari environment backend. Bukti kurang menghasilkan unresolved/eskalasi. Snapshot projects/vps/noc-production belum tentu sama dengan production terbaru.

### Development Fixer

Fixer menyalin source yang didukung ke logs/development-workspaces/<task-id>/source, memakai manifest/fingerprint, lalu menghasilkan patch artifact pada file yang diizinkan. Secret, runtime, symlink dan dependency dikecualikan. Pemeriksaan syntax tidak membuktikan aplikasi sehat. Test aplikasi memerlukan image sandbox lokal digest-pinned dari DATS_TEST_SANDBOX_IMAGE; image tidak diunduh otomatis. Release/deploy adalah langkah terpisah.

### TrueNAS

Executor hanya mengenal dats-nas-truenas-root-tunnel dan dats-docker-trunas-tunnel. Oracle memilih start, restart atau none dari observasi yang tervalidasi. Tunnel sehat tidak direstart; berlaku batas aksi/cooldown. Storage, dataset, database, container Nextcloud, SMB, DNS dan tunnel baru berada di luar scope.

### Crypto Solana

Mode Simple membaca ToDo/plan Trader dan ringkasan paper. Mode Full memakai proxy /crypto/ dalam sesi Office yang sama; bot upstream bind ke loopback port 12803. Route /real, wallet dan POST yang tidak diizinkan diblokir. Quant safeguards memeriksa biaya, slippage, impact, risiko/exposure, freshness dan divergence. Ini bukan jaminan profit atau live trading.

### Chat dan lampiran

CEO Discussion adalah advisory, terpisah dari delegasi. Hermes chat mengikat profil/Soul dan mematikan tools. Adapter saat ini mengirim nama berkas saja, bukan konten. UI upload tidak berarti AI sudah membaca lampiran. Verifikasi kapabilitas image/video/search/fetch sebelum mengklaim aktif.

## Konfigurasi dan secrets

Salin kebutuhan dari .env.example ke .env.local; jangan commit nilainya. Variable source yang relevan:

- DATS_HOST, DATS_PORT — listener; default 127.0.0.1:12801.
- DATS_PUBLIC_ORIGINS — hostname HTTPS yang diizinkan pada CT105.
- DATS_AUTH_USER, DATS_AUTH_PASSWORD_HASH, DATS_AUTH_TOTP_SECRET — login remote.
- NOC_BASE_URL — origin NOC loopback/Tailscale.
- HERMES_SSH_DOC, HERMES_SSH_HOSTKEY_SHA256, HERMES_PYTHON — bridge Hermes dan pin SSH.
- DATS_VPS_* — endpoint, key/password dan host key observer.
- DATS_TEST_SANDBOX_IMAGE — image tes lokal digest-pinned.
- DATS_CRYPTO_PORT — port Crypto; default 12803.
- DATS_DATA_DIR — direktori chat privat.

Password, token tunnel, private key, session, seed phrase dan secret TOTP tidak boleh masuk prompt, log, source atau artifact. Gunakan secret runtime tepercaya dan verifikasi permission serta host key. Detail CT105: [docs/DEPLOYMENT-CT105.md](docs/DEPLOYMENT-CT105.md).

## Safeguard dan batas jaringan

- Commander manusia satu-satunya approver aksi berisiko. CEO merencanakan/mendelegasikan dan dapat memperketat otonomi, tetapi tidak menyetujui atas nama Commander.
- Remote memakai password hash dan TOTP bila dikonfigurasi, session cookie dan CSRF. NOC memiliki session/CSRF sendiri.
- CT105 didokumentasikan di belakang Cloudflare Tunnel menuju loopback dengan hostname HTTPS allowlist. Jangan expose port backend/VPS atau bind 0.0.0.0.
- SSH memakai Tailscale dan host key pin. Jangan menambah shell bebas, melewati auth, melonggarkan whitelist, atau mengirim secret ke model.
- Approval simulasi Office tidak berlaku untuk production. Timeout remote perlu inspeksi sebelum retry.
- Jangan klaim harga/berita live, transaksi nyata, profit, posting sosial, atau deploy otomatis tanpa implementasi dan bukti.

## Pengujian dan QA

    npm test
    npm run test:core
    npm run test:scene
    npm run test:ui

npm test menjalankan syntax/config check serta suite Node/Python, termasuk Agent Factory, UI Factory, EQuran Tarakan, aset masjid, navigasi saf dan antrean visual. Beberapa tes membutuhkan Python. Tes aplikasi Crypto dijalankan dari folder proyeknya sesuai README lokal.

Tes DOM bukan bukti rendering GPU, responsivitas browser, atau koneksi eksternal. Perubahan UI memerlukan QA browser bila tersedia. Live smoke test harus read-only/no-op kecuali task dan approval secara eksplisit mengizinkan mutasi. Catat command, hasil, target dan waktu tanpa secret.

## Tata letak objek Base

Tombol **Objek Base** membuka katalog aset 3D yang terdaftar: aset exterior, patung, furnitur kantor, dan masjid beserta landing. Cari berdasarkan nama/ID atau saring kategori, lalu pilih aset untuk memindahkannya dengan drag/pad, mengatur X/Y/Z dan rotasi Y langsung, menaikkan/menurunkan, menyembunyikan, memulihkan, atau mengembalikan posisi default. Transformasi memakai batas objek pada `OfficeLayoutManager`; masjid dapat dipindah sebagai satu assembly.

Untuk menambah aset sendiri, pilih file `.glb` di **Tambah model 3D** lalu pilih **Tambah ke Base**. File harus glTF Binary 2.0, maksimal 20 MB, memiliki mesh, serta tidak boleh merujuk resource eksternal. Model tersimpan di IndexedDB browser ini dan muncul di katalog setelah dimuat. Pilih model untuk mengatur posisi X/Y/Z, rotasi Y, dan skala seragam 0,01–100×. Penghapusan dari daftar menyembunyikan model; data GLB lokal tetap tersimpan sampai browser storage dibersihkan.

**Simpan Tata Letak** menulis transformasi ke localStorage browser ini. Ekspor/impor JSON memindahkan layout antar workspace; **Reset Default** mengembalikan posisi aset yang terdaftar. Arah kamera memakai W/↑ maju, S/↓ mundur, A/← kiri, D/→ kanan. Pan memakai akselerasi dan pelepasan bertahap berbasis waktu dengan kecepatan maksimum; orbit mouse memakai damping. Pengaturan tata letak hanya memengaruhi scene visual lokal, bukan posisi agent runtime atau backend.

## Troubleshooting

| Gejala | Pemeriksaan |
| --- | --- |
| HTTP 502 | Di CT105 periksa listener 127.0.0.1:12801, log server, status cloudflared dan origin tunnel. Jangan buka port publik |
| CSRF invalid | Refresh sesi, pastikan cookie/origin sama dan X-DATS-CSRF terbaru dikirim. NOC menggunakan token terpisah |
| CEO tidak membalas | Periksa endpoint `/api/office/plan` atau `/api/office/discussion`, SSH/host-key Hermes, antrean dan log tersanitasi. HTTP 200 bukan bukti model yang tepat |
| Chat agent offline | Pastikan profil dats-<agentId>, runtime 9Router, Python/Paramiko, dan koneksi SSH CT105 |
| Task aman unresolved | Periksa Tailscale, credential/host key, dan evidence http/service/errors/dependencies |
| Fixer tertahan | Periksa manifest/fingerprint, bahasa, image sandbox lokal, tes offline dan artifact |
| Task tertahan setelah restart | Tunggu rekonsiliasi. Untuk operasi remote tak pasti, inspeksi status dahulu; jangan replay |
| Preset tidak bisa diganti | Agent harus idle; CEO Oracle terkunci. Preset tidak menambah izin |
| Crypto offline | Periksa paper bot loopback port 12803; wallet/real route memang diblokir |

## Instruksi bagi AI pengembang

1. Baca AGENTS.md, bagian 16 [blueprint](docs/DATS-OFFICE-BLUEPRINT.md), [LANJUTKAN-DI-CODEX](docs/LANJUTKAN-DI-CODEX.md), dan [review menu](docs/REVIEW-STRUKTUR-MENU.md); lanjutkan dengan runbook subsistem.
2. Telusuri source/tests. dist/ adalah source UI; jangan migrasi framework tanpa instruksi.
3. Bedakan OfficeCore simulasi, backend kanonik, connector dan dokumen historis.
4. Jangan mengarang hasil live/model/test/market/PnL. Sebut jenis buktinya: source inspection, unit test, fixture atau live check.
5. Pertahankan whitelist, schema, hard limits, rate limit, approval manusia, auth/CSRF, secret boundary, idempotensi, fingerprint, dependency, cancellation dan recovery.
6. Fixer bekerja di workspace terisolasi. Jangan ubah production/deploy tanpa task terpisah dan safeguard.
7. Jalankan tes sesuai perubahan dan baca output/exit code sebelum klaim lulus. Tes DOM bukan QA browser/GPU.
8. Jangan commit/cetak .env.local, key, token, session, runtime state, attachment atau data production.

Keputusan produk V4 menjadi acuan; bagian V2/V3 blueprint adalah historis.

## Dokumentasi lanjutan

- [Blueprint DATS](docs/DATS-OFFICE-BLUEPRINT.md) — keputusan produk, terutama V4.
- [Lanjutkan di Codex](docs/LANJUTKAN-DI-CODEX.md) — lingkungan dan pengembangan lokal.
- [Review struktur menu](docs/REVIEW-STRUKTUR-MENU.md) — UI/navigasi.
- [Orkestrasi Hermes](docs/HERMES-ORCHESTRATION.md) — CEO, worker, lifecycle dan batas integrasi.
- [Peran agent](docs/AGENT-ROLES.md) — organisasi dan scope.
- [Integrasi NOC](docs/NOC-INTEGRATION.md), [Observer VPS](docs/VPS-OBSERVER.md) — akses dan bukti.
- [Development Fixer](docs/DEVELOPMENT-FIXER.md) — workspace, patch dan sandbox.
- [TrueNAS runbook](docs/TRUENAS-REPAIR-RUNBOOK.md) — repair allowlist.
- [Crypto safeguards](docs/CRYPTO-SAFEGUARDS.md) — guard quant dan proxy.
- [Deploy CT105](docs/DEPLOYMENT-CT105.md) — tunnel, auth dan rollback.
- [CEO Discussion](docs/CEO-DISCUSSION.md) — konsultasi advisory.
- [Integrasi Agent Factory dan Mosque](docs/AGENT-FACTORY-MOSQUE-INTEGRATION.md) — status paket, combo, geometri, aset, jadwal Tarakan, dan pekerjaan tersisa.
- [Model routing](docs/MODEL-ROUTING.md), [catalog](docs/MODEL-CATALOG.md), [ecosystems](docs/MODEL-ECOSYSTEMS.md) — evaluasi/rekomendasi, bukan jaminan uptime.

Dokumen bertanda planned, historical atau not verified menyatakan status pada konteks/tanggal pencatatannya. Periksa source dan runtime kembali sebelum tindakan.
