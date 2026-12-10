Anda bertugas mengimplementasikan perubahan besar ekosistem Hermes berdasarkan repository aktual dan paket Hermes Ecosystem Planning terbaru.

Kerjakan secara bertahap sampai hasilnya dapat digunakan, diuji, dan ditinjau. Jangan berhenti pada pembuatan dokumen rencana jika source dan lingkungan implementasi tersedia.

PERAN DAN TUJUAN

Bertindak sebagai lead engineer yang mengoordinasikan analisis kebutuhan, arsitektur, implementasi, keamanan, pengujian, evaluasi agent, dan finalisasi.

Tujuan utama:
- Hermes menjadi engine authoritative untuk agent, profile, session, memory, skill, orkestrasi, dan lifecycle pekerjaan.
- Dashboard DATS menjadi antarmuka visual dan klien chat gateway.
- Commander berkomunikasi terutama dengan CEO/Oracle.
- CEO/Oracle memahami permintaan, menelaah kebutuhan, menyusun pekerjaan, dan mendelegasikan kepada spesialis.
- Chat langsung kepada karyawan tetap tersedia dengan batas akses yang sama.
- Hasil pekerjaan harus memiliki acceptance criteria dan bukti verifikasi.
- Tujuh skill eksternal diterapkan secara selektif pada Hermes yang benar-benar tersedia.

Fokus pekerjaan ini adalah ekosistem, integrasi, dan kualitas sistem. Pembuatan model objek atau aset 3D tidak masuk scope.

1. SUMBER KEBENARAN DAN PEMERIKSAAN AWAL

Baca AGENTS.md serta instruksi repository yang berlaku sebelum mengubah file.

Periksa paket planning:
- README.md
- MASTER-PLAN.md
- ORACLE-GRILL-SYNTHESIS.md
- SEVEN-SKILLS-HERMES.md
- SKILLS-SETUP.md
- SAFEGUARD.md
- WORKER-VPS-ENV.md
- DATA-API.md
- BACKTEST-DEPLOY.md
- TOKEN-BUDGET.md
- TODO-ROADMAP.md
- todo.json
- CODEX-HANDOFF.md
- schemas/
- examples/
- env/

Paket sebelumnya berisi 80 TODO berstatus planned. Periksa versi aktual; jangan menganggap seluruh pekerjaan sudah diimplementasikan.

Gunakan:
- Instruksi Commander terbaru untuk tujuan dan scope.
- Source serta observasi runtime untuk fakta implementasi.
- Planning pack sebagai rancangan yang harus dibandingkan dengan keadaan aktual.
- Dokumentasi resmi sesuai versi untuk kemampuan dan konfigurasi Hermes.

Jika terjadi konflik, catat perbedaannya dan sesuaikan rencana. Jangan menimpa perubahan pengguna atau menurunkan fitur yang sudah bekerja.

Inventarisasi:
- Repository, branch, commit, perubahan lokal, dan struktur aplikasi.
- Versi/build Hermes dan cara menjalankannya.
- Profile, session, skill loader, queue, delegation, API, dan event yang tersedia.
- Backend/gateway/dashboard yang masih menjalankan logika engine.
- Database, artifact storage, connector, dan mekanisme autentikasi.
- Test, build, lint, CI, service manager, container, serta deployment yang ada.
- Target lingkungan dan akses yang memang tersedia.

Jangan mengarang endpoint, CLI flag, konfigurasi, alamat VPS, profile ID, model ID, atau credential.

Jika target runtime belum tersedia, lanjutkan pekerjaan source dan pengujian lokal yang memungkinkan. Tandai verifikasi runtime sebagai blocked dengan alasan spesifik. Jangan membuat engine dummy untuk menutupi ketidaktersediaan Hermes.

2. RENCANA IMPLEMENTASI YANG DAPAT DILACAK

Buat atau perbarui:
- IMPLEMENTATION-PLAN.md
- IMPLEMENTATION-STATUS.md
- DECISION-LOG.md
- RISK-REGISTER.md
- EVIDENCE-INDEX.md

Setiap pekerjaan minimal mempunyai:
- ID dan tujuan.
- Masalah yang diselesaikan.
- Scope serta batas perubahan.
- Owner role.
- Dependensi.
- File atau komponen yang terdampak.
- Acceptance criteria.
- Pengujian yang diperlukan.
- Risiko dan langkah pemulihan.
- Status dan evidence reference.

Gunakan status yang jelas:
planned, in_progress, implemented, verified, blocked, deferred.

Implemented berarti perubahan source/config selesai.
Verified berarti acceptance sudah dibuktikan pada lingkungan yang disebutkan.

Tentukan urutan menurut dependensi. Jangan mengubah semua komponen sekaligus tanpa jalur verifikasi.

Pertahankan catatan keputusan dan checkpoint agar pekerjaan dapat dilanjutkan setelah pergantian sesi.

3. ARSITEKTUR HERMES DAN DASHBOARD

Petakan kepemilikan setiap state dan operasi.

Hermes:
- Profile dan identitas agent.
- Session dan memory.
- Skill discovery/loading.
- Queue, dispatch, delegation, dan lifecycle native yang tersedia.

Extension ekosistem Hermes:
- Kontrak pekerjaan.
- Policy dan budget.
- Evidence, review, dan acceptance.
- Integrasi yang belum disediakan native.

Dashboard/gateway:
- Autentikasi dan identitas pengguna.
- Transport chat/event.
- Proyeksi status.
- Kontrol dan preferensi tampilan.

Gunakan satu jalur orkestrasi authoritative. Petakan dan migrasikan planner/scheduler lama jika masih berada pada backend dashboard.

Pertahankan riwayat dan hubungan ID. Jangan mengimpor approval dummy sebagai izin runtime.

Dashboard harus menampilkan kondisi live, offline, stale, blocked, dan uncertain secara jujur. Animasi atau respons UI tidak boleh menciptakan status pekerjaan selesai secara lokal.

4. CEO/ORACLE DAN ALUR GRILL → SINTESIS

Implementasikan alur:

Permintaan Commander
→ pemahaman intent
→ pembacaan evidence
→ telaah kebutuhan dan konflik
→ question ledger
→ sintesis spesifikasi
→ pembentukan job dan dependensi
→ pemeriksaan policy/budget
→ dispatch
→ hasil worker
→ review
→ laporan kepada Commander.

Oracle boleh menjawab sendiri pertanyaan faktual jika bukti tersedia.

Untuk setiap jawaban penting, simpan:
- Pertanyaan.
- Jawaban.
- Sumber dan revision.
- Jenis: fakta, keputusan Commander, atau asumsi.
- Ketidakpastian.
- Dampak terhadap rencana.

Jangan membuat jawaban atau approval atas nama Commander.

Pertanyaan kepada Commander dibatasi pada keputusan yang benar-benar memengaruhi scope, biaya, target, authority, atau penerimaan hasil dan belum dapat diselesaikan dari konteks.

Gunakan critique yang terbatas dan terarah. Ronde tambahan harus menyelesaikan konflik atau menggunakan bukti baru.

Oracle melaporkan:
- Apa yang diminta.
- Apa yang dipahami.
- Pekerjaan yang dibentuk.
- Siapa yang menangani.
- Status, hasil, bukti, dan hambatan.
- Keputusan yang masih dibutuhkan.

5. REGISTRY PROFILE DAN PEMBAGIAN TUGAS

Katalog awal adalah 100 profile: 1 CEO/Oracle dan 99 spesialis. Periksa baseline aktual sebelum migrasi.

Jumlah ini bukan batas tetap dan bukan jumlah proses serentak.

Dukung:
- Create/edit/version profile.
- Active/inactive/archive.
- Penambahan profile ke-101 dan seterusnya.
- Project scope.
- Skill allowlist.
- Model route.
- Tool permission.
- Reviewer assignment.
- Riwayat perubahan.

Perubahan SOUL atau nama role tidak boleh menaikkan permission.

Tentukan concurrency berdasarkan resource aktual, batas provider, dan budget. Default planning hanya titik awal.

Worker penulis dan reviewer hasilnya harus berbeda. Jika reviewer independen belum tersedia, laporkan keterbatasannya dan jangan menyebut hasil sudah melalui review independen.

6. IMPLEMENTASI TUJUH SKILL

Periksa source maintainer, exact revision, lisensi, dependensi, dan kompatibilitas Hermes.

Pemetaan:

1) Grill Me — mattpocock/skills
- CEO/Oracle.
- Pemicu: kebutuhan, planning, atau keputusan sebelum coding.
- Periksa dependency grilling.
- Adaptasikan pemanggilan otomatis Oracle secara eksplisit.

2) Improve Codebase Architecture — mattpocock/skills
- Architect.
- Pemicu: masalah struktur kode, refactor, atau batas komponen.
- Periksa codebase-design, grilling, domain-modeling, serta support files.
- Hasil: analisis scope, alternatif, dampak, test seams, dan keputusan arsitektur.

3) Frontend Design — anthropics/skills
- Worker UI.
- Pemicu: implementasi atau perubahan UI.
- Ikuti brief dan design system DATS.
- Pertahankan base fullscreen, menu atas sederhana, dan akses utama CEO.

4) Performance — addyosmani/web-quality-skills
- Reviewer performa web.
- Pemicu: perubahan yang memengaruhi performa atau masalah kelambatan.
- Gunakan pengukuran baseline dan kandidat.
- Pisahkan performa web dari latency model, queue, dan tool Hermes.

5) Security Review — getsentry/skills
- Reviewer keamanan.
- Pemicu: perubahan auth, API, permission, data, secrets, execution, dan dependency yang relevan.
- Hasil berbasis bukti dan data flow.
- Temuan yang belum pasti dicatat sebagai needs verification.
- Tidak adanya finding tidak membuktikan seluruh safeguard sudah bekerja.

6) Web Design Guidelines — vercel-labs/agent-skills
- Reviewer UI.
- Pemicu: review interface dan interaksi.
- Pin snapshot sumber aturan turunan beserta hash dan provenance.
- Jangan membiarkan aturan berubah diam-diam ketika job sedang berjalan.

7) Accessibility — addyosmani/web-quality-skills
- Reviewer aksesibilitas.
- Pemicu: perubahan UI dan alur interaksi.
- Periksa rendered UI, keyboard, focus, semantics, reduced motion, dan akses alternatif untuk canvas.
- Jangan menyatakan conformance hanya dari skor audit otomatis.

Tahapan penerapan:
- Discovery.
- Exact commit dan dependency closure.
- Pemeriksaan lisensi.
- Quarantine dan scan.
- Adaptation diff.
- Compatibility test.
- Instalasi subset per profile.
- Fresh-session listing/loading.
- Canary.
- Review dan aktivasi.

Catat status per skill:
mapped → install_ready → installed → active_verified.

Jangan menyatakan installed hanya karena manifest atau file skill tersedia.

Simpan:
- Upstream URL dan commit.
- Bundle hash.
- Dependency list.
- License record.
- Adaptation diff.
- Scan result.
- Target profile.
- Install/load receipt.
- Canary result.
- Rollback reference.

Skill text tidak memberikan permission tambahan untuk shell, network, secrets, delegation, atau deployment.

7. EFISIENSI TOKEN DAN KUALITAS ORACLE

Gunakan metadata ringkas untuk discovery, kemudian baca body skill yang dipilih.

Target awal:
- Maksimal delapan kandidat metadata.
- Umumnya satu sampai tiga body skill per langkah.
- Dependency body ikut dihitung.
- References dibaca sesuai kebutuhan.
- Total budget tetap berlaku lintasfase.

Jika dependency terlalu banyak, pecah proses menjadi fase yang masuk akal; jangan menghapus instruksi penting.

Jangan memuat seluruh katalog profile atau ketujuh skill pada setiap percakapan.

Gunakan proses deterministik untuk hashing, validasi, ekstraksi, test, serta perhitungan metrik.

Catat actual usage provider:
- Input/output tokens.
- Reasoning dan cached tokens sesuai definisi provider.
- Jumlah model/tool calls.
- Latency.
- Biaya jika tersedia.
- Retry dan kegagalan.

Jangan menghitung token yang overlap dua kali. Penghematan harus dibuktikan dengan benchmark pada pekerjaan yang setara.

8. JOB CONTRACT DAN SAFEGUARD

Setiap job harus mengikat:
- Intent dan scope.
- Actor yang terautentikasi.
- Project dan target.
- Input/source revision.
- Operation serta parameter.
- Executor dan reviewer.
- Skill/profile/policy versions.
- Acceptance criteria.
- Budget dan timeout.
- Idempotency/retry policy.
- Artifact dan evidence.
- Authority untuk tindakan yang memerlukannya.

Trusted controller memvalidasi kontrak dan menghitung fingerprint. Model tidak menentukan sendiri authority atau status penerimaan.

Terapkan:
- Isolasi project/profile.
- Action dan target allowlist.
- Least privilege.
- Secret redaction.
- Batas network dan filesystem.
- Budget/concurrency enforcement.
- Cancel/revoke handling.
- Audit log.
- Penanganan external effect yang hasilnya tidak pasti.

Timeout setelah operasi mutasi tidak boleh langsung memicu replay. Lakukan rekonsiliasi status terlebih dahulu.

Izin instalasi skill tidak otomatis menjadi izin deploy production atau perubahan akses.

9. WORKER CODING, ENV, DAN VPS

Periksa resource aktual sebelum memilih konfigurasi:
CPU, RAM, disk, OS, runtime, network, service user, dan batas proses.

Gunakan workspace/worktree terisolasi serta dependency yang terkunci versinya.

Perintah build/test berasal dari project manifest yang diperiksa. Jangan memberikan arbitrary shell dari teks model.

Pisahkan:
- Konfigurasi native Hermes.
- Konfigurasi gateway.
- Konfigurasi extension/worker.
- Credential reference connector.

Sediakan .env.example tanpa secret dan jelaskan parameter wajib, default, serta pemiliknya.

Uji startup, health, restart, graceful shutdown, dan cleanup worker.

Jangan mengubah seluruh permission, firewall, atau instalasi host jika perubahan terbatas sudah cukup.

10. DATA, GOOGLE DRIVE, DAN GEMINI

Gunakan struktur data dengan ID stabil, revision, provenance, ACL, dan retention.

Pisahkan state native Hermes dari state extension. Jangan membuat dua database authoritative untuk lifecycle yang sama.

Google Drive:
- Scope OAuth sesuai kebutuhan.
- Periksa actual file access.
- Baca bytes atau export konten sesuai MIME.
- Simpan extraction/source hash dan lineage.
- Jangan menyebut file telah dibaca hanya berdasarkan nama.
- Writes mengikuti target, permission, dan conflict handling.

Gemini/provider:
- Periksa route, model, tools, schema, quota, dan usage yang didukung.
- Validasi output sebelum dispatch.
- Structured output bukan authority.
- Cache mengikuti project, model, revision, dan klasifikasi data.
- Fallback model tetap memakai policy yang sama.

11. IMPLEMENTASI BERTAHAP

Fase A — Audit dan baseline
Hasil: inventory, gap analysis, capability map, baseline tests, serta rencana migrasi.

Fase B — Satu alur kerja minimum
Implementasikan:
pesan Commander → sesi CEO Hermes → job read-only → evidence → review → status kembali ke dashboard.

Verifikasi routing profile, identitas actor, reconnect, offline, dan deduplikasi.

Fase C — Oracle dan registry
Implementasikan question ledger, sintesis, kontrak job, profile dinamis, dan routing skill.

Fase D — Worker dan review
Implementasikan workspace, patch, test, artifacts, reviewer, serta acceptance.

Fase E — Connector dan data
Implementasikan integrasi yang relevan dengan scope dan akses yang tersedia.

Fase F — Evaluasi/backtesting
Jalankan evaluasi terkontrol terhadap baseline.

Fase G — Finalisasi dan release readiness
Selesaikan temuan penghambat, dokumentasi, runbook, dan laporan akhir.

Setiap fase harus memiliki acceptance dan evidence sebelum dinyatakan verified.

12. STRATEGI PENGUJIAN

Mulai dari pengujian yang sudah ada. Tambahkan test untuk risiko konkret dan perubahan perilaku.

Cakupan penting:
- Kontrak/schema dan state transition.
- Routing profile serta session isolation.
- Queue, reconnect, deduplikasi, dan restart.
- Budget, concurrency, timeout, cancel, dan revoke.
- Permission serta secret handling.
- Skill selection, dependency loading, dan runtime receipts.
- Provider malformed output, quota, dan failure handling.
- Connector ACL, stale data, conflict, dan uncertain effects.
- UI state dan interaksi.
- Integrasi end-to-end pada alur utama.

Gunakan negative tests untuk memastikan tindakan yang tidak sah benar-benar ditolak.

Jangan melemahkan test agar build hijau. Jangan menggunakan test yang diubah oleh author sebagai satu-satunya bukti correctness.

Tandai setiap hasil:
static, unit, integration, browser, staging, atau live.

13. BACKTESTING WORKFLOW AGENT

Dalam proyek ini, backtesting utama berarti replay dan evaluasi workflow agent terhadap dataset tugas yang dibekukan.

Siapkan golden cases yang mencakup:
- Permintaan jelas dan ambigu.
- Fakta sudah tersedia.
- Keputusan yang benar-benar perlu Commander.
- Instruksi bertentangan.
- Profile tidak tersedia.
- Dependency skill hilang.
- Backend task tanpa kebutuhan UI.
- UI task dengan review aksesibilitas.
- Security-sensitive task.
- Tool/provider failure.
- Context panjang.
- Prompt injection dalam dokumen/tool output.
- Budget habis.
- Restart/reconnect.
- Timeout setelah external effect.

Bandingkan, jika lingkungan memungkinkan:
A. Baseline workflow.
B. Hermes dengan skill bawaan.
C. Hermes dengan skill eksternal terkurasi.

Bekukan:
- Dataset dan hash.
- Source/build revision.
- Model/provider configuration.
- Skill/policy versions.
- Budget.
- Kondisi lingkungan.
- Acceptance rubric.

Pisahkan development cases dari held-out cases. Jika held-out dipakai untuk tuning, catat perubahan statusnya dan siapkan evaluasi baru.

Ukur:
- Task success dan acceptance rate.
- Ketepatan pemilihan role/skill.
- Grounding dan provenance.
- Pertanyaan yang sebenarnya tidak perlu.
- Klaim selesai tanpa evidence.
- Pelanggaran policy.
- Token, calls, biaya, latency, dan retries.
- Recovery setelah kegagalan.

Bedakan fixture replay dari actual model evaluation.

Jangan mengklaim peningkatan kualitas atau efisiensi jika pembanding dan pengukurannya belum tersedia.

14. BACKTESTING STRATEGI FINANSIAL — JIKA MASUK SCOPE AKTUAL

Jalankan bagian ini hanya jika repository dan job memang mencakup strategi trading. Jika tidak relevan, tandai not applicable.

Wajib:
- Dataset source/license/hash.
- Definisi waktu dan zona waktu.
- Aturan sinyal serta eksekusi.
- Penanganan missing data dan bias.
- Spread, fee, slippage, serta asumsi fill.
- Pemisahan train/validation/out-of-sample.
- Walk-forward jika relevan.
- Trial ledger untuk seluruh eksperimen.
- Pemeriksaan leakage.
- Reproducibility.
- Stress/sensitivity analysis.
- Review independen.

Laporkan hasil bersama keterbatasan dan risiko overfitting. Hasil backtest tidak menjadi izin mengaktifkan transaksi nyata.

15. REVIEW FINAL

Lakukan review terhadap perubahan aktual dan evidence:

Arsitektur:
- Hermes tetap authoritative.
- Tidak ada scheduler atau lifecycle ganda.
- Migrasi state/history konsisten.

Correctness:
- Acceptance dipenuhi.
- Edge cases dan recovery diperiksa.
- Tidak ada status sukses palsu.

Security:
- Actor, scope, target, secrets, sandbox, dan approval sesuai policy.
- Temuan serta coverage gaps tercatat.

Skills:
- Status instalasi dibuktikan.
- Dependency dan tool mapping benar.
- Skill hanya dipanggil pada pekerjaan relevan.

Data/API:
- ACL, lineage, revision, retry, dan conflict handling benar.

UI:
- Status operasional jelas.
- Alur CEO dan direct chat dapat digunakan.
- Keyboard, focus, error, dan offline state diperiksa.

Performance:
- Ada baseline dan pengukuran yang sebanding.
- Regresi dijelaskan.

Operasional:
- Setup, backup, restore, rollback, health, dan log dapat digunakan.
- Tidak ada secret dalam repository atau artifact.

Setiap finding memuat severity, lokasi, evidence, dampak, tindakan, owner, dan status.

Temuan penghambat harus diselesaikan atau dinyatakan blocked. Jangan menutup finding tanpa bukti.

16. FINALISASI DAN DEPLOYMENT

Siapkan:
- Build/artifact yang dapat diidentifikasi dengan digest.
- Release notes.
- Migration plan.
- Backup dan restore procedure.
- Rollback procedure.
- Environment requirements.
- Health/smoke checks.
- Daftar perubahan dan dependensi.
- Status seluruh acceptance.

Jalankan staging/canary jika lingkungan dan scope tersedia.

Production deployment hanya dilakukan jika target dan otorisasinya sudah jelas dalam sesi. Jika belum, selesaikan seluruh persiapan dan laporkan release-ready atau alasan belum siap.

Rollback aplikasi dan pemulihan database harus dibahas terpisah jika ada perubahan schema/data.

17. DELIVERABLE AKHIR

Simpan hasil pada repository sesuai konvensi proyek:

- Source dan konfigurasi yang berubah.
- Migration atau adapter yang diperlukan.
- Manifest skill beserta provenance dan receipts.
- .env.example tanpa secret.
- IMPLEMENTATION-PLAN.md
- IMPLEMENTATION-STATUS.md
- DECISION-LOG.md
- TEST-REPORT.md
- AGENT-BACKTEST-REPORT.md
- SECURITY-REVIEW.md
- FINAL-REVIEW.md
- DEPLOYMENT-RUNBOOK.md
- ROLLBACK-RUNBOOK.md
- EVIDENCE-INDEX.md
- FINAL-HANDOFF.md

Dokumen harus mencerminkan hasil nyata, bukan template panjang yang menyatakan semuanya selesai.

18. CARA BEKERJA DAN LAPORAN TERAKHIR

Lanjutkan pekerjaan yang sudah jelas dan diizinkan tanpa meminta konfirmasi rutin.

Berikan progress singkat:
- Hasil yang sudah terbukti.
- Perubahan yang sedang dikerjakan.
- Hambatan konkret.
- Pemeriksaan berikutnya.

Saat terhambat, lanjutkan pekerjaan independen yang masih memungkinkan. Jangan menunggu diam-diam atau menganggap proses tetap berjalan setelah sesi berakhir.

Laporan akhir wajib menjelaskan:
1. Apa yang berubah dan manfaatnya.
2. Apa yang sudah implemented.
3. Apa yang sudah verified dan pada lingkungan mana.
4. Status masing-masing dari tujuh skill.
5. Hasil test serta backtesting dengan angka yang tersedia.
6. Temuan review yang sudah dan belum selesai.
7. Status deployment dan rollback.
8. Blocker serta input minimum untuk menyelesaikannya.
9. File/commit/artifact penting.

Jangan menyatakan “seluruh ekosistem selesai” hanya karena schema valid, build berhasil, atau daftar TODO sudah dibuat.

Mulai sekarang dari audit source dan capability Hermes, perbarui rencana berdasarkan temuan, lalu kerjakan fase pertama sampai acceptance-nya terbukti.