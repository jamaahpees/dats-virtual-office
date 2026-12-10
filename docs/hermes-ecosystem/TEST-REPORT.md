# Laporan pengujian lokal

## Checkpoint E17/E18 — chat staf, skill dan readiness

Verifikasi terbaru 14 Oktober 2026: `npm ci` exit 0 (39 paket diaudit, nol vulnerability npm); `npm test` exit 0 dengan `PASS all DATS Office tests`. Grup advisory/event: 67 lulus/1 skip dari 68; grup baru chat/registry/readiness/inventory: 57/57 lulus; Python skill: 17 lulus/1 skip dari 18. Executor juga melewati satu pemeriksaan khusus Linux. Skip symlink berasal dari privilege Windows; tidak menjadi bukti symlink aman pada semua platform.

Tes chat mencakup penolakan credential sebelum persist, replay setelah profil dinonaktifkan, timeout → request/run sama, dan perubahan lifecycle/versi/digest/combo/tools/key/target selama operasi async. Readiness memeriksa konfigurasi target tepercaya, metadata engine malformed, stale evidence saat cancel, serta nama recovery bila cleanup gagal. Seluruh tes baru sudah terdaftar pada runner repository. Review independen memeriksa binding/auth dan readiness/config; retirement otomatis untuk batas 1.000 binding durable belum tersedia.

[E17](evidence/native-chat-live.json) adalah receipt live terdahulu dua profil dengan tiga request model. [E18 lokal](evidence/native-chat-checkpoint-local.json) menyimpan hash source/log pengujian terbaru; [smoke HTTP](evidence/native-chat-checkpoint-http.json) membuktikan login/root/state lokal, tanpa task/model request dan memakai state sementara. Tidak ada container canary, instalasi skill native, QA browser/GPU atau deployment pada checkpoint ini.

Lingkungan: Windows PowerShell, Node 26.5.0, npm 11.17.0, Python 3.11.9, jsonschema 4.26.0.

| Pemeriksaan | Hasil | Batas |
| --- | --- | --- |
| `npm ci` | Exit 0; 39 paket diaudit, 0 vulnerability pada audit npm | Bukan audit keamanan aplikasi |
| `npm test` | Exit 0, `PASS all DATS Office tests` | Dua skip Windows pada suite terbaru: `O_NOFOLLOW` Linux dan symlink permission |
| Collector unit | 4 lulus | Fixture lokal; tidak menghubungi SSH |
| Kontrak job/ledger | 5 lulus | Static schema/digest/budget/DAG; bukan executor |
| Native gateway | 7 lulus | Fixed request/redaksi/cache, penolakan akses, root HTTP 200, native unconfigured 503 |
| Validator planning upstream | Exit 0 pada temporary copy UTF-8 | 80 TODO DAG, 3 contoh job, 5 penolakan schema, 12 routing cases statis |

HTTP smoke fondasi memakai server existing dengan autoStart false, tanpa model calls, native fixture atau konfigurasi kosong. Tes auth membuktikan upstream tidak dihubungi tanpa login. Checkpoint LAN: capability native Tailscale dan empat combo inference nyata lulus. Canary advisory terbaru dijelaskan di bawah; belum mencakup lifecycle task operasional. Tidak ada browser/GPU QA karena scope tahap ini backend/kontrak.

Jalankan ulang setelah perubahan: `npm test`. Setup Python: `python -m pip install -r requirements-hermes-validation.txt` (Linux gunakan `python3`). Tes tidak otomatis menginstal dependency atau memuat `.env.local`.

## Verifikasi LAN, 14 Oktober 2026

| Pemeriksaan | Hasil | Batas |
| --- | --- | --- |
| SSH mode LAN | 3 tes lulus | RFC1918 eksplisit, mode/default Tailscale dan penolakan alamat lain |
| Collector transport | 4 tes lulus | Receipt LAN tidak lagi salah berlabel Tailscale; koneksi ditutup |
| Inventaris provider | Empat combo ditemukan | Key terbaru cocok; tidak dicetak atau dikirim ke browser |
| Inference nyata | CEO Oracle, Low, Medium, High lulus | CEO JSON tepat; staf respons marker, combo cocok, tools disabled |
| Native API nyata | Root/profile key sendiri 200, tanpa key/cross-profile 401 | Capability, belum run/session/cancel/reconnect |
| HTTP startup/login | Root 200, tanpa login 401, login sementara 200, diagnostic live 200 | State terisolasi, autoStart false, tanpa dispatch task |

Bukti tersanitasi: [EVIDENCE-INDEX.md](EVIDENCE-INDEX.md). Full suite dijalankan ulang setelah perubahan collector. Canary inference berbeda dari tes fixture; tidak menjadi bukti deployment atau akses tools produksi.

## Native CEO advisory, checkpoint E12/E13

`node --test tests/hermes-native-advisory.test.cjs tests/native-advisory-security.test.cjs tests/native-discussion-ui.test.cjs tests/hermes-native-api.test.cjs`: **43 tes, 42 lulus, 1 skipped, 0 gagal**. Backend advisory 8 lulus; security 12 lulus/1 skipped; UI 15 lulus; diagnostik 7 lulus. Skip symlink berasal dari izin filesystem Windows. Tes mencakup persist sebelum submit, replay immutable, isolasi owner, token lock, owner mati, penolakan write setelah close, status/stop, reconnect dan cleanup timer. UI memakai jsdom, bukan browser/GPU nyata.

[E12](evidence/native-advisory-live.json) merekam delapan pemeriksaan live lulus: auth/CSRF, submit/replay/conflict, durable idempotency native, completion setelah restart DATS lokal, isolasi profil, SSE completed tanpa tool event, stop sampai cancelled, dan nol task produksi. Model respons terverifikasi `dashboard-ceo-oracle`; frontend tetap polling. Provider key perlu env masing-masing profil karena secret scope Hermes terisolasi.

Pada checkpoint E12/E13 belum dibuktikan: restart service Hermes ketika run aktif, memory multi-turn, frontend SSE/cursor, migrasi dispatcher/task, atau penggunaan tools produksi. Perkembangan E14–E16 dijelaskan di bawah. Crash di tengah acquisition guard masih memerlukan pemulihan operator terverifikasi; lihat [runbook pemulihan](ROLLBACK-RUNBOOK.md).

Full `npm test` terbaru setelah seluruh perubahan source/test: **exit 0**, `PASS all DATS Office tests`. Native group 43 tes: 42 lulus/1 skipped; Python executor melewati satu tes `O_NOFOLLOW` khusus Linux. Log privat: `env/native-advisory-final-tests.log`.

## Event projection dan session, checkpoint E14–E16

Full `npm test` setelah perubahan event source/tests: **exit 0**, `PASS all DATS Office tests`. Native group **68 tes, 67 lulus, 0 gagal, 1 skipped** (symlink privilege Windows); executor Python melewati satu tes `O_NOFOLLOW` khusus Linux. Log privat: `env/native-event-final-tests.log`. Rincian native: advisory 8, diagnostics 7, security 12 lulus/1 skip, UI 25, event transport 14, HTTP independen 1.

- E14: read-only source Hermes terpin memverifikasi queue SSE konsumtif, heartbeat 10 detik, drop transport saat disconnect dan tidak ada cursor replay native.
- E15: lima check live lulus: auth event 401; sanitized terminal metadata/cursor dedup; cursor baru dan snapshot run sama sesudah restart DATS; dua giliran session sama yang benar-benar mengingat marker serta transcript tersimpan; nol task produksi. Hanya dua request advisory, tanpa tools.
- Fixture parser mencakup UTF8/CRLF/multiline split, field payload private dibuang, frame/byte/capacity/time bounds, owner salah, malformed cursor, dedup window, gap,404,eviction/tombstone, late response dan disconnect cleanup.
- UI jsdom memverifikasi cursor persisted, request/run-bound batch, duplicate/stale/gap/restart, snapshot authoritative, event deadline/fallback dan pagehide teardown. Event completed saat snapshot running tidak menghasilkan jawaban sukses.

E16 mencatat hasil final lokal, pemeriksaan publikasi secret dan ignore file privat. Frontend membaca batch JSON proyeksi SSE gateway, bukan koneksi SSE browser atau replay native durable. Belum acceptance restart gateway Hermes saat run aktif, Honcho/long-term memory, memory lintas user, direct chat native, sourced-read tools, task/queue cutover, deployment atau browser/GPU nyata.
