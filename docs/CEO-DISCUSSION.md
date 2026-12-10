# CEO Discussion Room

Ruang Diskusi CEO adalah sesi ideasi terpisah dari percakapan operasional. Gunakan untuk membahas improvisasi dashboard, arsitektur, evaluasi risiko, atau rancangan aplikasi baru.

## Batas Perilaku

- Pesan disimpan pada `OfficeCore.s.chats.ceoDiscussion`.
- Konsultasi memakai Hermes Oracle dan combo `dashboard-ceo-oracle` melalui `/api/office/discussion`. Mode legacy memakai adapter SSH existing; jalur native hanya aktif jika backend menetapkan `HEP_NATIVE_ADVISORY=true` (default nonaktif).
- Jawaban Oracle hanya menjadi analisis teks. Sesi ini tidak membuat `OfficeCore.requests`, task operasional, approval, deployment, transaksi, atau perubahan server. Request ID transport advisory bukan request delegasi.
- Isi pesan dan jawaban ditampilkan dengan escaping HTML. Credential, private key, dan seed phrase tidak boleh dikirim ke ruang ini.
- Riwayat tersimpan bersama snapshot `dats-office-v2` dan dipulihkan saat halaman dibuka kembali.

## Advisory native — migrasi parsial

`scripts/hermes-native-advisory.cjs` menghubungkan gateway same-origin ke API Hermes pada origin Tailnet privat literal yang divalidasi helper existing. Backend memakai profil `dats-ceo` dan `HEP_HERMES_CEO_KEY_REF=HERMES_NATIVE_CEO_API_KEY`; nilai key hanya berada pada konfigurasi privat backend. Key root atau profil lain tidak menjadi pengganti key CEO. Login Commander wajib, termasuk akses loopback; POST memerlukan `X-DATS-CSRF`. Caller tidak dapat menentukan owner, profil, model, provider, tools, atau session.

| Endpoint | Kontrak native |
| --- | --- |
| `POST /api/office/discussion` | Body `{ "prompt": "..." }`, header `X-DATS-Request-ID` stabil; 202 berisi binding request/run dan status awal |
| `GET /api/office/hermes/discussions/{requestId}` | Snapshot run Hermes milik Commander yang login; output hanya diterima setelah `completed` dan validasi hasil/model |
| `GET /api/office/hermes/discussions/{requestId}/events` | Batch JSON progres tersanitasi untuk owner yang login; header opsional `X-DATS-Event-Cursor`; respons `{requestId,runId,cursor,reconcile,events}` |
| `POST /api/office/hermes/discussions/{requestId}/stop` | Body `{}` dan CSRF; `stopping` berarti permintaan diterima, belum bukti run berhenti |

Hermes authoritative untuk session/run advisory. DATS menyimpan metadata binding owner, request, payload immutable, fingerprint dan native run ID untuk rekonsiliasi; metadata ini tidak menjadi queue/lifecycle kedua. Task, approval, worker, dan scheduler operasional tetap dikelola DATS. Tidak ada dispatcher baru.

Sebelum POST run, gateway membaca `GET /p/dats-ceo/v1/toolsets` dan memblokir submit bila daftar tidak valid atau ada tool aktif. Mode native tidak beralih otomatis ke adapter legacy bila autentikasi, policy, koneksi, atau hasil native gagal. Dengan opt-in nonaktif, kontrak synchronous legacy tetap berlaku.

Reservation disimpan atomik sebelum POST native. Retry request yang sama memakai payload dan idempotency key yang sama; perubahan prompt atau versi profil menghasilkan 409. Submit dengan hasil belum pasti tetap mengikat request itu. Setelah reservation tanpa run ID berumur 23 jam, pengiriman ulang diblokir dan perlu rekonsiliasi manual; jangan membuat ID baru untuk mengulang operasi yang belum pasti. Penyimpanan binding bermasalah tidak direset otomatis.

Process lock mengikat host, PID dan token di bawah acquisition guard. Lock dari PID mati pada host yang sama dapat dipulihkan; owner masih hidup, host/format tidak dikenal, atau lock tidak terverifikasi menghasilkan 503. Crash saat acquisition guard dipegang dapat memerlukan pemulihan manual setelah verifikasi owner; jangan menghapus receipt. Persistence memeriksa kepemilikan lock agar respons yang datang setelah instance ditutup tidak menimpa binding instance baru.

UI menyimpan pointer `{requestId, sourceId, cursor?}` pada `dats-native-discussion-v1`, terpisah dari riwayat `dats-office-v2`; pointer lama tanpa cursor tetap kompatibel. Saat backend mengiklankan `eventsAvailable:true` dan run ID valid, UI membaca batch progres sebelum snapshot. Setiap batch tetap diikuti GET snapshot authoritative. Setelah refresh/putus koneksi, **Lanjutkan** membaca request yang sama; submit hanya diulang dengan binding lama bila belum terkonfirmasi. **Hentikan** mengirim permintaan stop ke run itu. Pagehide membatalkan fetch/timer browser. Terminal yang dikenal: `completed`, `failed`, `cancelled`, `interrupted`. Jawaban terikat pesan sumber dan dideduplikasi.

## Proyeksi event dan batas replay

`scripts/hermes-native-events.cjs` membaca SSE native lewat satu reader per run, lalu hanya menerbitkan `{sequence,type}` dari allowlist progres/lifecycle. Delta token, reasoning, argumen/hasil tool, transcript, secret dan raw error tidak dikirim ke browser. Event terminal atau tool tidak menyelesaikan diskusi: hanya snapshot dengan validasi output/model existing yang dapat menerima jawaban. Request/run yang tidak cocok dan cursor stale diabaikan; gap, overflow atau epoch baru memicu `reconcile:true` dan snapshot. Endpoint events gagal, malformed, atau melewati deadline browser empat detik membuat sesi pemantauan melanjutkan polling snapshot tanpa submit ulang.

[Kontrak source E14](hermes-ecosystem/evidence/native-event-source-contract.json) menunjukkan queue SSE Hermes konsumtif, keepalive 10 detik, dan transport run dibuang saat subscriber disconnect. Tidak ada jaminan cursor replay native. Cursor `<epoch>:<sequence>` milik buffer gateway sementara, dengan epoch acak per run/instance; buffer tidak dipersist dan berubah setelah restart. Reader yang berakhir tidak dibuka ulang oleh instance yang sama. Reconnect yang masih punya buffer hanya membaca metadata itu; setelah kehilangan transport, snapshot memulihkan status, bukan replay SSE Hermes.

Batas proyeksi: 64 event per buffer, 256 fingerprint dedup, 32 reader aktif termasuk koneksi tertunda, 64 entry buffer dan 1000 entry/tombstone per instance; frame SSE 64 KiB dan total stream 1 MiB. Batas waktu koneksi 8 detik, read-idle dan consumer-idle 15 detik, lifetime reader 60 detik; batch menunggu maksimum 250 ms. Putusnya satu consumer membatalkan batch consumer tersebut; shared reader tetap tersedia bagi consumer lain sampai idle/close/terminal. Penghentian reader membatalkan upstream dan timer. Semua batas ini hanya transport, bukan task scheduler.

Batas gateway: request ID 8–100 karakter alfanumerik, `_` atau `-`; prompt 1–4000 karakter; body maksimum 20.000 byte; satu run nonterminal per Commander; maksimum 12 reservation baru per menit per Commander dan 1000 binding tersimpan. Pola secret yang dikenali ditolak, tetapi filter ini bukan tempat penyimpanan credential. Output kosong, sensitif, lebih dari 8000 karakter, atau model yang tidak sesuai tidak diterima sebagai hasil sukses.

## Mengubah Ide Menjadi Pekerjaan

Setelah rancangan matang, salin tujuan yang sudah jelas ke tab `Percakapan`. Di sana CEO Oracle menyusun rencana terstruktur. Commander meninjau parameter, safeguard, dependency, serta worker sebelum delegasi. Ruang Diskusi tetap menjadi arsip keputusan dan tidak menjadi pemicu eksekusi.

## Verifikasi

Perubahan dijaga oleh:

- `tests/office-core.test.cjs` untuk isolasi state dan deduplikasi jawaban.
- `tests/ceo-discussion-ui.test.cjs` untuk endpoint advisory, escaping output, keyboard form, dan bukti tidak ada task/approval production.
- `tests/hermes-native-advisory.test.cjs` untuk transport/profile, reservation/replay, owner binding, auth/CSRF, tool policy, batas dan stop.
- `tests/native-discussion-ui.test.cjs` untuk respons 202, polling, reconnect, stop dan deduplikasi output.
- `tests/native-advisory-security.test.cjs` untuk batas kepercayaan, crash/lock recovery dan race setelah close.
- `tests/native-events.test.cjs` untuk parser SSE, sanitasi, dedup/cursor/gap, bounds, satu reader, owner auth dan cleanup.

[Bukti live E12](hermes-ecosystem/evidence/native-advisory-live.json) memuat delapan pemeriksaan PASS: auth 401/CSRF 403, HTTP submit/replay/conflict, idempotency native dengan run sama dan payload berubah 409, completion setelah server lokal restart, root key ke CEO 401 dan key profil lain membaca run CEO 404, SSE native `run.completed` tanpa tool event, stop `stopping` → `cancelled`, serta nol task produksi dengan `autoStart:false`. Checkpoint E12 masih memakai polling saja.

[E13](hermes-ecosystem/evidence/native-final-local-verification.json) mencatat full suite advisory sebelum slice event lulus. [E15 live](hermes-ecosystem/evidence/native-event-live.json) menambah lima PASS: auth event, proyeksi `run.completed` tanpa teks mentah/delta cursor tanpa duplikasi, rekonsiliasi cursor baru setelah restart lokal pada run yang sama, konteks dua giliran pada session yang sama setelah restart DATS, dan nol task produksi (`autoStart:false`, dua request model advisory tanpa tools). [E16](hermes-ecosystem/evidence/native-event-local-verification.json) mencatat full suite terbaru exit 0; grup native 68 tes, 67 lulus/1 skipped, termasuk UI event fixture 25/25. Skip native berasal dari izin symlink Windows; executor memiliki satu skip tambahan khusus Linux. HEP-008 dan HEP-010 verified untuk acceptance advisory CEO dan proyeksi event terbatas ini.

Canary ini membuktikan advisory dan transport progres terbatas. Restart service Hermes saat run aktif, replay durable native, migrasi task/queue, restore lintas DB, audit menyeluruh, dan rendering browser belum menjadi acceptance. Jalankan `npm test` setelah mengubah alur chat, state, atau endpoint office; catat bukti live terpisah. Tahap ini tidak mengubah produksi, commit, push, atau deployment.
