# Review keamanan tahap lokal

Review fondasi oleh pelaksana implementasi. Slice native advisory mendapat review independen oleh subagent; ini bukan audit independen seluruh aplikasi atau acceptance produksi.

Data flow baru: Commander session → gate auth existing → exact GET capability route → backend env reference → fixed native capability URL → feature boolean allowlist. UI tidak menerima key, target URL, raw error, profil/config remote, atau authority baru.

Target dibatasi IP literal loopback/Tailscale dengan port eksplisit. URL credentials/path/query/fragment dan redirect ditolak. Timeout 3 detik, respons JSON maksimal 64 KiB, coalescing dan cache 5 detik. Auth diperiksa sebelum request. Backend tetap memakai gate Host/Tailscale existing.

Kontrak menolak field asing dan JSON duplicate keys; digest mengikat scope/actor/grant tetapi mengecualikan approval reference. Perubahan approval harus diverifikasi grant controller; hash bukan signature. `executable:false` tetap berlaku bahkan bila contoh execution mode diubah.

Checkpoint LAN: API terautentikasi nyata lulus, key root ditolak pada profil CEO, key profil sendiri diterima. Toolsets API/CLI development dikosongkan; inference canary tool-free lulus. Provider/native keys backend-only, env remote bermode 0600, host SSH terpin setelah TOFU awal. Dokumen akses LAN dan 9Router diabaikan Git.

Gap: identity binding, grant store/revocation, isolasi session/memory antarprofil, production network/OS boundaries, dispatcher ownership dan tool execution policy belum diuji end-to-end. Private Tailscale tidak menggantikan auth. Tidak ada pengaktifan tools produksi. Setup service development tidak memperluas izin produksi.

## Review slice native advisory

Backend mengikat actor dari sesi Commander, profil `dats-ceo`, combo Oracle dan key profil backend; POST memakai CSRF. Owner lain ditolak sebelum kontak upstream. Payload/version/idempotency dipersist sebelum submit. Native error tidak memicu fallback. Batas satu run aktif per owner, 12 reservation baru/menit dan 1000 receipt diterapkan. Output kosong, model salah, secret pattern dan respons terlalu besar ditolak.

Review menemukan race write setelah close; pemeriksaan ownership token kini menolak late persist dan mempertahankan lock instance pengganti. Regresi diuji sebelum/sesudah perbaikan. Lock PID/host/token hanya direcover jika owner pada host sama terbukti mati. Security suite terbaru: 12 lulus, 1 skipped karena Windows tidak mengizinkan symlink.

Residual: `bindings-acquire.lock` tidak memiliki metadata recovery. Crash tepat saat acquisition dapat memblokir restart dengan 503; pemulihan manual wajib membuktikan tidak ada initializer/owner aktif dan mempertahankan ledger. Preflight toolsets bukan sandbox OS dan tidak menjamin keselamatan apabila administrator remote mengubah policy saat run berlangsung. Layanan development tetap tool-free; E12 tidak mencatat tool event. Isolasi API profil terbukti live; grant/revocation, tools dan task produksi belum diterima. Acceptance session advisory tahap berikut dijelaskan di bawah.

## Proyeksi event dan session advisory

Review tahap berikut memeriksa `scripts/hermes-native-events.cjs`, wiring advisory dan blok UI. GET event memeriksa auth/owner sebelum membuka SSE dengan key/profile backend tetap. Query/cursor tidak valid ditolak. Public output hanya sequence/type dari allowlist; token delta, reasoning, output dan argument tool tidak dikirim. Event terminal tidak menyelesaikan diskusi: snapshot existing tetap memverifikasi model/output. E15 membuktikan memory dua giliran pada session sama setelah restart DATS; belum memory lintas user, Honcho atau long-term memory.

Native queue konsumtif (E14). Proyeksi memakai satu reader per run, cursor epoch acak per run, buffer/dedup bounded dan tombstone agar reader berakhir tidak dibuka ulang pada process sama. Batas tetap: 64 event, 256 hash, 32 reader termasuk pending headers, 64 entry retained, 1000 entry/tombstone total, 64 KiB/frame, 1 MiB/stream, lifetime 60 detik, read/consumer-idle 15 detik, connect 8 detik. Abort consumer hanya membatalkan waiter batch; shared reader berakhir pada idle/close/lifetime. Tidak ada callback event yang memutasi task produksi.

Tes HTTP independen memverifikasi auth 401, origin 403, query/cursor 400 sebelum upstream, fixed GET/key/profile, output private tidak keluar dan event completed ketika snapshot masih running tidak diterima sebagai jawaban. E15 live lulus. Residual: exact-frame dedup hanya selama hash berada di bounded window; bukan event ID durable upstream. Restart dapat kehilangan progres; snapshot tetap sumber hasil. QA GPU/browser nyata dan produksi belum dilakukan.
