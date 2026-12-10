# Release gates lokal

`scripts/hermes-release-gates.cjs` menyediakan komponen HEP-057–062/064–066/070 untuk perencanaan dan pengujian lokal. Modul ini tidak mengimpor client jaringan, shell, SSH, executor deployment, atau timer. Ia tidak menyelesaikan canary staging/production, rollback database nyata, instalasi service, maupun cutover native queue.

## Kontrak immutable

`createReleaseContract(spec)` memvalidasi field persis dan menghasilkan salinan beku dengan digest SHA-256 JSON kanonik. Kontrak mengikat `sourceDigest`, `artifactDigest`, `environmentSchemaDigest`, `testDigest`, `reviewDigest`, `target`, dan `expectedRevision`.

Rollback kode menggunakan `rollback.codeDigest`. Rollback database berbeda: `rollback.database` wajib memiliki `migration`, `backupDigest`, dan `restoreTestDigest`. Untuk `none`, kedua digest bernilai `null`. Untuk migrasi reversible maupun irreversible, keduanya wajib SHA-256. Keberadaan hash tidak membuktikan backup bisa direstore; bukti rehearsal nyata tetap diperlukan pada gate readiness.

## Dry run dan approval

`createDryRunGate({targets, verifyApproval, readTarget, receiptStore, clock})` menerima registry target backend. Aksi yang dikenal hanya `staging.noop`, `production.noop`, dan `rollback.noop`; semuanya menghasilkan `effectsApplied:false` dan `externalCalls:0`.

`run({contract, action, target, expectedRevision, requestId, approvalRef})` memerlukan callback verifier tepercaya dari backend. Callback menerima approval reference dan binding, lalu mengembalikan `approved`, `approvalId`, `digest`, `target`, `action`, `expectedRevision`, dan `expiresAt` dalam epoch milidetik. Field role dari JSON request tidak diterima. Tanpa verifier, akses ditolak. Adapter approval Commander existing harus memverifikasi identitas manusia; modul ini tidak menyediakan login atau memberi hak dari model.

`readTarget(target)` opsional melakukan recheck inventory backend atas revision dan environment schema digest. Tanpa callback, perbandingan memakai registry lokal snapshot, sehingga tidak boleh disebut pemeriksaan host live.

`createReceiptStore({filePath})` memakai SQLite lokal. Tanpa path, store hanya berada di memori. Reservation, approval satu kali, lock target, receipt dan revocation tersimpan. Request identik mengembalikan receipt yang sama setelah approval diperiksa kembali; request berubah, approval kedaluwarsa/revoked/replayed, target berubah atau lock aktif ditolak. Kegagalan setelah reservation tetap memegang lock; `reconcile(requestId)` melaporkan `reserved` atau `unknown` dengan `retryAllowed:false`. Pemulihan memerlukan pemeriksaan operator, bukan pengulangan otomatis atau penghapusan lock diam-diam.

## Readiness, metrik dan WITA

`validateReadiness(evidence, {target, contractDigest, verifyEvidence})` meminta bukti source/artifact/environment/tests/review/staging/approval/rollback/operations yang unik, berstatus passed, berasal dari live, dan cocok dengan kontrak/target. Verifier harus memeriksa bukti dari store backend, bukan mempercayai upload JSON. Fixture, bukti hilang, duplikat dan verifier kosong menghasilkan blocked. Hasil selalu `executionAuthorized:false` dan `executorActive:false`; readiness bukan izin deployment.

`aggregateReceiptMetrics(receipts)` hanya menghasilkan counter dan kode alert tetap. Prompt, credential, URL dan pesan kesalahan tidak disalin. Usage yang tidak ada dicatat sebagai unknown, bukan dianggap nol biaya atau profit.

`nextOccurrence(schedule, {now, lastScheduledAt})` hanya merencanakan satu kejadian harian Asia/Makassar (UTC+8). Parameter eksplisit: `id`, `timeZone`, `hour`, `minute`, `missedPolicy` (`skip`/`latest`) dan `maxCatchUpMs` (maksimum satu hari). Kunci idempotency bergantung pada ID jadwal dan waktu kejadian. Cursor kejadian yang sudah dijadwalkan harus disimpan oleh owner native. Tidak ada cron UI atau dispatcher Node baru. Fungsi ini bukan jadwal sholat; sumber jadwal sholat tetap menggunakan konfigurasi tanggal/lokasi existing.

## Verifikasi

```powershell
node --test tests/hermes-release-gates.test.cjs
```

18 tes lokal lulus: digest immutable, migrasi, denial aksi/role, expiry/revoke/replay, revision/environment drift, persistence/restart, receipt loss, lock target antar-koneksi, bukti readiness, WITA/catch-up/idempotency dan sanitasi metrik. Ini adalah pengujian fixture dan SQLite lokal; tidak ada transaksi, restart layanan, model request, deployment atau pengujian GPU.
