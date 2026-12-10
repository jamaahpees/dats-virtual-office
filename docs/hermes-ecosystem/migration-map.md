# Ownership dan gate migrasi

`GET /api/office/hep/migration` adalah diagnostik pasif dengan login Commander: membaca snapshot runtime legacy yang sudah aktif, tidak menginisialisasi runtime atau menjadwalkan task. Sebelum runtime aktif, counts/digest/freeze bernilai `null` dan blocker `legacy-runtime-not-initialized`; ini bukan bukti antrean kosong. `POST /api/office/hep/migration/freeze` membutuhkan CSRF dan boolean eksplisit `frozen`. Freeze tersimpan menolak plan/confirm/resume/direct dispatch baru; pekerjaan in-flight tetap drain, tidak di-abort. Freeze bukan transfer ownership, emergency stop, grant native, atau izin replay. HEP-013 tetap parsial sampai export/import, reconciliation ownership dan recovery teruji.

| State/operasi | Owner aktual | Target | Gate |
| --- | --- | --- | --- |
| Task, plan, queue, checkpoint, cancel, approval | `scripts/office-orchestrator.cjs` | Hermes native + extension policy | Native API, dispatcher, actor binding, reconciliation belum terbukti |
| Inference Oracle/worker | Hermes `AIAgent` lewat adapter SSH | Tetap Hermes | Jangan tambahkan provider engine browser/Node |
| Session/run diskusi advisory CEO | Hermes native saat opt-in `HEP_NATIVE_ADVISORY=true`; adapter SSH pada mode legacy | Hermes native | E12 live: replay/conflict, completion setelah restart, isolasi profil, stop cancelled; tools nonaktif |
| Binding advisory request/owner/payload/native ID | `scripts/hermes-native-advisory.cjs`, metadata privat DATS | Tetap metadata gateway | Reservation sebelum POST, idempotency stabil, 23 jam retry tanpa receipt, tidak menjadi task/queue kedua |
| Progres event/cursor advisory | `scripts/hermes-native-events.cjs`, buffer transport sementara | Tetap proyeksi gateway | E14/E15: satu reader native konsumtif per run; cursor sementara, gap/restart memicu snapshot; event bukan hasil task |
| Profil, SOUL, versi instance DATS | Agent Factory/backend DATS; profil Hermes existing | Registry/mapping profil Hermes | Migrasi versi, ACL, ID dan history belum diimplementasikan |
| Direct chat/session staf dan chat operasional | Adapter Hermes SSH LAN dengan ID stabil; history DATS | Session native | Migrasi direct chat belum dilakukan; advisory CEO dipisahkan di atas |
| Skill discovery/loading | Source native ditemukan | Hermes dengan allowlist per profile | Proposal tujuh skill tidak terinstal |
| Job contract/question ledger | Validator file extension lokal | Metadata terikat job native | Belum terhubung dispatch atau approval store |
| Auth Commander, CSRF, relay | Backend gateway DATS | Tetap gateway | Secret dan otorisasi tidak dipindah ke browser |
| Capability native | Gateway diagnostik read-only | Tetap diagnostik | `live` hanya konektivitas capability, bukan lifecycle cutover |
| Scene/task visual | OfficeCore demo dan snapshot backend | Proyeksi owner kanonik | Jangan mengubah task dari callback animasi |

Tidak ada dispatcher baru pada integrasi ini. `GET /api/office/hermes/capabilities` melaporkan `authority: legacy-dats` dan `nativeLifecycleActive:false` untuk task/lifecycle operasional; session/run advisory opt-in memiliki owner native sendiri. Scheduler native dan scheduler Node tidak boleh mengonsumsi project sama saat cutover. Pertahankan histori dan relasi ID; approval dummy tidak boleh menjadi grant native.

Checkpoint LAN: native capability dan empat combo inference sudah terjangkau. Readiness koneksi tidak mengubah ownership tabel di atas. Root/API profile key berbeda; toolsets development kosong. Lihat [setup LAN](LAN-HERMES-SETUP.md).

Jalur advisory memerlukan login Commander termasuk loopback, CSRF untuk mutasi, dan key backend khusus `dats-ceo` melalui `HEP_HERMES_CEO_KEY_REF=HERMES_NATIVE_CEO_API_KEY`. Preflight `GET /p/dats-ceo/v1/toolsets` memblokir submit jika policy tidak terverifikasi nonaktif. POST discussion 202, GET snapshot, reconnect request yang sama dan POST stop dibatasi owner. Unknown submit tidak diulang dengan ID baru dan native gagal tidak dialihkan ke legacy. Default opt-in nonaktif; mematikannya tidak me-replay receipt lama. Detail kontrak dan hard limits ada pada [CEO Discussion](../CEO-DISCUSSION.md).

[E12](evidence/native-advisory-live.json) memuat delapan PASS dengan nol task produksi dan `autoStart:false`. [E15](evidence/native-event-live.json) menambah proyeksi event tersanitasi/dedup, rekonsiliasi cursor setelah restart DATS dan konteks dua giliran pada session native yang sama, tanpa tools/task produksi. Frontend mengambil batch progres kemudian selalu memverifikasi snapshot; event tool/terminal tidak menyelesaikan diskusi. [E14](evidence/native-event-source-contract.json) menunjukkan native SSE konsumtif dan tanpa replay cursor; cursor hanya buffer gateway per run/instance. Transport hilang, gap, epoch baru atau overflow memicu snapshot; event gagal kembali ke polling tanpa submit ulang.

Lock metadata mengikat host/PID/token; recovery hanya untuk owner mati yang terverifikasi, bukan takeover lock hidup/tidak dikenal. Race persist setelah close dijaga oleh token owner. Crash di tengah acquisition guard tetap dapat memerlukan pemulihan manual. Bukti ini belum mencakup restart Hermes saat run aktif, dispatcher/registry, backup/restore lintas DB, atau cutover 80 task.
