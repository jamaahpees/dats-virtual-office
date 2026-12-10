# Native CEO advisory

## Tujuan dan kontrak

Ruang Diskusi memakai native Hermes pada profil `dats-ceo`, combo `dashboard-ceo-oracle`, tools API/CLI kosong. Task/approval/queue produksi tetap owner existing. Native Hermes owns run/session; penyimpanan DATS baru hanya binding request, owner, payload immutable dan ID native untuk reconnect.

- `POST /api/office/discussion`: body existing `{prompt}`, header `X-DATS-Request-ID` stabil. Mode native opt-in mengembalikan 202 dengan requestId/status; mode legacy tidak berubah.
- `GET /api/office/hermes/discussions/{requestId}`: baca snapshot native terikat Commander terautentikasi, tanpa menyampaikan raw error/provider/config.
- `POST .../{requestId}/stop`: CSRF wajib, body `{}`; permintaan stop bukan completed/cancelled sampai snapshot Hermes mengonfirmasinya.
- Profile, model/provider, tools, session, owner berasal dari backend; caller tidak boleh memasoknya. Request ID terbatas karakter alfanumerik/tanda hubung/underscore, 8–100 karakter. Prompt 1–4000 karakter, secret patterns ditolak.
- Reservation immutable disimpan atomik sebelum POST native. Retry sama memakai idempotency key yang sama; changed prompt/profile version 409. Tidak ada retry ke legacy ketika native gagal. Reconnect memakai GET; submit yang belum diketahui memakai retry payload yang sama.
- Login wajib meski server lokal; tanpa konfigurasi atau API profile key mode native memblokir. Maksimum 12 request baru per menit/owner, satu run nonterminal per owner, 1000 receipt. Polling hanya membaca, tanpa scheduler lokal.
- Terminal: completed/failed/cancelled/interrupted. Output hanya diterima saat completed, combo sesuai, output tidak kosong/oversized/sensitive. Unknown/offline tetap error, tanpa sukses visual.

## Implementasi dan verifikasi

1. Tests first: native transport client pada fixture API, durable reservation/reload/replay/conflict, actor isolation, CSRF/auth sebelum upstream, fail-closed response, stop/reconcile.
2. `scripts/hermes-native-advisory.cjs`: fixed private origin, profil CEO key backend, bounded HTTP; durable binding store dan gateway. Reuse existing system prompt dari `scripts/office-planner.cjs`.
3. `scripts/dev-server.cjs`: gateway sebelum office handler, close lifecycle existing; opt-in env. Tests tidak mengaktifkan runtime asli.
4. `dist/app.js`/`dist/index.html`: dukung async native 202, poll, stop, pointer localStorage untuk reconnect/retry tanpa menduplikasi jawaban. Legacy synchronous discussion dipertahankan.
5. Jalankan focused tests, canary native live tool-free/idempotency/stop/profile isolation, full `npm test`, HTTP login/startup. Simpan receipt tersanitasi; perbarui README/status/tracking.

## Risiko dan pemulihan

Gateway restart/network timeout dapat meninggalkan submit belum diketahui; reservation dan native idempotency mencegah invocation baru. Native stop bisa terlambat; tampilkan stopping sampai terminal. Native output tidak membuktikan operasi server atau migrasi lifecycle penuh. Matikan opt-in untuk kembali ke legacy; simpan receipt/history, jangan replay native task sebagai task DATS. Tidak commit/push/deploy pada tahap ini.

Referensi: docs API server revision `d3b25b52ad1318c526bdb259b600eeca3d5f38e6`, existing office-planner/office-chat/auth-gate/native diagnostics. Tidak menambah framework, dependency, scheduler, atau endpoint Hermes hasil tebakan.

## Peta perubahan untuk peninjau

| File | Perubahan dan alasan | Hubungan / batas |
| --- | --- | --- |
| `scripts/hermes-native-advisory.cjs` | Gateway native, binding durable dan lock; satu request tetap satu invocation | Hermes owns advisory; uncertainty tidak diselesaikan spekulatif. Acquisition-guard crash perlu operator |
| `scripts/dev-server.cjs` | Gate native sebelum handler legacy, auth server-bound dan close cleanup | Opt-in saja; task engine tidak berpindah. Jalur publik belum diterima |
| `scripts/office-planner.cjs` | Ekspor builder prompt diskusi yang sudah ada | Persona/aturan tetap sama pada legacy/native |
| `scripts/hermes-native-api.cjs` | Ekspor validator target dan bounded JSON existing | Reuse batas jaringan; bukan transport publik bebas |
| `dist/app.js`, `dist/index.html` | Status 202, polling, pointer reconnect, lanjut/stop dan cleanup | localStorage menyimpan pointer; jawaban/history mengikuti sumber. Tidak mengubah task atau scene |
| `scripts/check.cjs`, `scripts/test.cjs`, empat native suites | Registrasi syntax/regresi transport, security dan UI | Fixture/jsdom terpisah dari E12 live; skip platform dijelaskan pada laporan |
| `.env.example`, dokumen Hermes/CEO/README | Opt-in default false, kontrak, hasil E12/E13, runbook dan tracking parsial | Key aktual tetap privat; status 80 task/cutover tidak dibuat selesai |
| Helper operator privat `env/apply-router-lan.py` | Provider key diterapkan di env tiap profil, sesuai secret scope Hermes | Backup/0600, key native berbeda; hanya host development |

Verifikasi akhir: full `npm test` exit 0; native group 42 lulus/1 skipped, satu skip executor Linux; delapan check live E12 lulus. Tiga subagent menangani keamanan, UI dan dokumentasi. Tidak ada commit/push/deploy dashboard. Lihat [laporan pengujian](../hermes-ecosystem/TEST-REPORT.md).
