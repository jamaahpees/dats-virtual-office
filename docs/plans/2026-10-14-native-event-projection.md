# Native advisory event projection

## Tujuan dan kontrak

Lanjutkan HEP-010 tanpa memindahkan task/queue dari DATS. Gunakan SSE native sesuai source/API Hermes revision terpin; upstream tidak menjanjikan cursor replay. Gateway menyimpan buffer transport sementara, bukan lifecycle/dispatcher baru.

- `GET /api/office/hermes/discussions/{requestId}/events`: auth Commander dan owner binding wajib; hanya request yang sudah memiliki run ID. Header opsional `X-DATS-Event-Cursor` berupa `<epoch>:<sequence>`. Body JSON `{requestId,runId,cursor,reconcile,events}`.
- Setiap event publik hanya `{sequence,type}`. Type allowlist lifecycle/progres; jangan kirim token delta, argument tool, reasoning, transcript, secret atau raw error. Payload upstream hanya dipakai untuk bounded dedup internal.
- Epoch gateway berubah setelah restart. Cursor asing/tertinggal/buffer overflow memicu `reconcile:true`; UI mengambil snapshot authoritative, tidak mengklaim replay durable upstream.
- Batas: 64 event/buffer, 256 dedup fingerprint, 32 stream aktif, 64 KiB per SSE frame, batas total pembacaan dan timer/idle TTL eksplisit. Satu reader/run, abort ketika idle/close/disconnect. Redirect/origin/profile/key tetap server-bound. Tidak membuat request model.
- Stream event terminal/progres tidak menjadi jawaban sukses. Hanya endpoint snapshot dengan validasi model/output existing yang boleh menyelesaikan diskusi. Polling snapshot tetap fallback kompatibel jika endpoint events tidak tersedia.
- Browser menyimpan cursor bersama pointer request/source secara kompatibel; abort fetch/timer pada pagehide, reset cursor request baru. Animasi tidak menghalangi event/status.

## Pelaksanaan dan acceptance

1. Backend: `scripts/hermes-native-events.cjs`, event wiring pada `scripts/hermes-native-advisory.cjs`; tests `tests/native-events.test.cjs`. Verifikasi split SSE frames, bounds, dedup, cursors/gaps, sanitized output, owner auth, teardown dan fixed native target.
2. UI: `dist/app.js`, `tests/native-discussion-ui.test.cjs`; konsumsi batch event ber-cursor, snapshot reconciliation, stale/duplicate rejection, bounded progress dan polling fallback. Pertahankan legacy mode dan semua UI tests.
3. Root: review lint/syntax/transport, registrasi test runner, live read-only canary pada advisory development terisolasi, full `npm test`, startup/auth smoke.
4. Dokumentasi: status/tracking/test/security/runbooks dengan bukti aktual. HEP-010 tetap parsial bila acceptance lintas semua lifecycle belum terpenuhi. Tidak commit/push/deploy pada tahap ini.

Risiko: buffer transport upstream kedaluwarsa, malformed SSE, reader menggantung, event ganda/tertunda, dan hasil private bocor. Mitigasi: snapshot authoritative, strict projection allowlist, bounded parser, limits, cleanup dan request-bound cursor. Perubahan source pengguna/staging tetap dipertahankan.

## Hasil dan peta perubahan

| File | Perubahan / alasan | Batas dan dampak |
| --- | --- | --- |
| `scripts/hermes-native-events.cjs` | Bounded parser, satu reader/run, ring/dedup dan epoch/cursor | Proyeksi transport; EOF/error/TTL memerlukan snapshot, tidak membuka ulang reader konsumtif |
| `scripts/hermes-native-advisory.cjs` | Fixed GET SSE, authenticated owner route, capability dan close/disconnect cleanup | Tidak menambah task engine atau menerima output dari event |
| `dist/app.js` | Batch event ber-cursor, progress label, fallback/cleanup | Setiap batch diikuti snapshot; session/pointer lama kompatibel |
| `tests/native-events.test.cjs`, `tests/native-event-http.test.cjs`, `tests/native-discussion-ui.test.cjs` | Regresi parser/security/HTTP/UI | Fixture/jsdom terpisah dari E15; source tests lulus setelah red-green agent |
| `scripts/check.cjs`, `scripts/test.cjs` | Registrasi syntax dan regression suites | Tidak ada dependency baru |
| Dokumentasi Hermes/CEO/README dan tracking | Contract/E14–E16, scope acceptance, recovery dan batas | Status verified hanya untuk advisory/event; cutover tetap false |

Verifikasi: full `npm test` exit 0, native group68/67pass/1skip; satu skip executor Linux tambahan. E15 live lima check lulus, termasuk session dua giliran sesudah restart DATS. Tidak commit/push/deploy. Backend dan UI direview lintas tiga subagent/root; belum audit produksi atau browser GPU.
