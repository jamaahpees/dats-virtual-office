# Blueprint ekosistem Hermes

## 1. Hasil yang ingin dicapai

Commander memberikan tujuan dalam bahasa biasa. Oracle memahami tujuan, menelaah cabang keputusan, membaca bukti yang relevan, menjawab sendiri pertanyaan faktual, menyintesis jawaban Commander menjadi plan berversi, dan membuat job berparameter. Worker melakukan analisis/coding/test/backtest sesuai lease. Reviewer memeriksa hasil. Hermes menyimpan hubungan permintaan → keputusan → job → attempt → bukti → review → release. Dashboard menampilkan proyeksi hubungan tersebut dan menyediakan chat/approval melalui gateway.

Selesai berarti ada bukti memenuhi acceptance, bukan model berkata selesai atau proses mengembalikan HTTP 200. Job backtest tidak langsung menjadi izin live trading; job patch tidak langsung menjadi izin production deploy.

## 2. Baseline dan target

README pengguna tanggal 12 Oktober menyebut 15 profil, adapter Hermes CT105, planner/queue di backend Node, state OfficeCore simulasi terpisah, dan lampiran yang hanya diteruskan namanya. Itu sumber dokumentasi, bukan audit source/runtime terbaru. Keputusan berikutnya: registry dinamis dengan katalog awal 100 profil dan seluruh engine berada pada Hermes.

Rencana migrasi harus mempertahankan auth, CSRF dan boundary secret, sambil memindahkan domain planning/queue/lifecycle dari backend dashboard ke Hermes. Tidak mengimpor approval dummy sebagai otorisasi runtime. Tidak mengklaim 99 spesialis sudah provisioned hanya karena ada katalog.

Dokumentasi resmi Hermes menyediakan profiles, skill discovery/loading, API server, delegasi dan board Kanban. Kemampuan versi yang terpasang pada CT105 belum diperiksa. P0 wajib merekam build/revision serta capability probe; jangan membuat engine alternatif diam-diam ketika fitur native tidak tersedia.

## 3. Kepemilikan komponen

| Komponen | Memiliki | Tidak memiliki |
| --- | --- | --- |
| Dashboard | Preferensi tampilan, event cursor, state tampilan sementara | Keputusan agent, secret, antrean eksekusi, approval authority |
| Gateway adapter | Sesi Commander, CSRF/origin, pembatas body, relay, identitas/transport, reconnect | Planner berbasis regex, scheduler/job runner kedua |
| Hermes core | Profile/SOUL/memory/session, runtime model/tools, queue native dan run | Izin production hanya dari teks model |
| Hermes ecosystem extension | Kontrak job, policy version, budget ledger, approval claims, evidence, observability/connector registry | Shell umum atau lifecycle terpisah yang bertentangan dengan core |
| Worker runner/executor | OS isolation, lease, action allowlist, receipt, sandbox/app execution | Mengubah izin sendiri, membaca seluruh secrets |
| Reviewer | Pemeriksaan spesifikasi/bukti, accept/reject/rework | Menyetujui aksi berisiko sebagai manusia |
| Commander | Tujuan, prioritas, batas wewenang dan approval manusia | Harus menjawab fakta yang tersedia di source/manifest |

Extension adalah bagian deployment ekosistem Hermes. Executor boleh berupa layanan terpisah untuk OS/API boundary, tetapi memakai kontrak/policy Hermes yang sama. Backend Node dashboard tetap boleh menjadi BFF/relay; tidak menjadi otak kedua.

## 4. Topologi target

```mermaid
flowchart TD
 C["Commander"] --> G["Dashboard dan gateway"]
 G --> O["Hermes Oracle"]
 O --> P["Policy dan job contract"]
 P --> Q["Queue native Hermes"]
 Q --> W["Worker terisolasi"]
 W --> R["Reviewer independen"]
 R --> E["Evidence dan event store"]
 E --> G
 P --> A["Approval manusia"]
 A --> X["Executor berbatas"]
 R --> X
 X --> E
```

Ada satu dispatcher untuk board bersama. Untuk workflow Oracle yang menelaah/sintesis sendiri, native auto-decomposition harus dinonaktifkan atau dirutekan secara eksplisit setelah capability probe. Mengisi kanban.orchestrator_profile saja tidak membuktikan custom Soul/skill Oracle dipakai oleh decomposer; pada dokumentasi saat ini pengaturan itu menentukan kepemilikan root task. Native Kanban menjadi jalur durable work lintas profile; subagent ephemeral digunakan untuk pekerjaan kecil yang tidak membutuhkan identitas/memory persisten, setelah akses tool parent dipastikan aman. Seratus profil tidak memerlukan seratus gateway port/proses yang selalu aktif. Multiplex profile routing dipakai hanya bila versi terpasang mendukung; fallback adalah adapter route eksplisit yang tervalidasi.

## 5. Organisasi, registry dan routing

Rantai komando: Commander → CEO/Oracle → spesialis → reviewer → hasil; release executor mendapat authority tersendiri. Domain awal mengikuti proyek nyata: PresKal, Forex, Crypto, Store, NOC/VPS, Router, TrueNAS, development fixer dan release. Profil baru tidak otomatis mendapat tool/akses target.

Setiap AgentSpec: id stabil, profile_ref, role/Soul_ref, description ringkas, project scopes, skill allowlist, tool policy ref, model tier, data classification clearance, profile revision, policy digest, status lifecycle, maintainer. Registry import dari Hermes; presentation UI tidak menjadi registry authoritative. Create/edit/archive mencatat revision. Perubahan role tidak menaikkan izin tanpa policy update yang sah.

Routing Oracle: klasifikasi tujuan → filter project/capability/policy/availability → ranking skill/profile relevan → pilih executor dan reviewer berbeda. Maksimum delapan kandidat metadata dalam konteks Oracle, biasanya satu sampai tiga worker yang dipilih. Alias profil yang tak dikenal menghasilkan clarification/blocked, bukan fallback ke profil administrator. Deskripsi yang mirip tidak membuktikan kapabilitas; capability registry harus memuat hasil probe.

## 6. Lifecycle job

Satu immutable JobSpec memuat tujuan, target, sumber, scope, action parameters, keluaran, acceptance, budget, deadline, reviewer, profile/policy/skill versions dan idempotency key. Perubahan penting membuat revision baru dan menginvalidasi approval lama. Schema serialize/validate struktur; policy engine tetap memeriksa akses, actor, budget dan target di runtime.

Fase konseptual: received → analyzing → grilling → synthesized → policy_checked → planned → ready/awaiting_approval → leased → running → needs_review → verifying → accepted/failed/blocked. Pause/cancel/uncertain adalah cabang runtime, bukan penghapusan histori. P0 memetakan fase ini ke status native yang benar pada versi Hermes terpasang. Jangan menulis status native langsung dari UI.

Native task completion berarti run worker berakhir; acceptance produk memerlukan verifier/evidence. Jika worker bisa mengeluarkan native completion, extension tetap menandai evidence belum diverifikasi dan tidak membuka release job sampai reviewer mengesahkannya. Review/deploy adalah job terpisah dengan dependensi evidence, bukan efek samping jawaban chat.

Queue memiliki claim/lease dengan heartbeat, attempt ID dan expected revision. Reconnect gateway memakai cursor/event ID; delivery boleh at-least-once, UI idempotent. Efek eksternal tidak diklaim exactly-once: gunakan idempotency API/receipt atau masuk uncertain untuk rekonsiliasi.

## 7. Pipeline utama

| Pipeline | Tahap | Bukti minimum |
| --- | --- | --- |
| Analisis | Scope → sumber → observasi → hipotesis → kontra-bukti → sintesis | Source refs/freshness, batas kesimpulan, keputusan terstruktur |
| Coding | Manifest → baseline → worktree → patch → tests → reviewer | Base SHA, diff, command/exit code, report, artifact digest |
| Backtest | Dataset freeze → specification freeze → train/validation → OOS → stress → review | Dataset/engine/config hashes, semua trial, biaya/fill assumptions, OOS metrics |
| Deployment | Release artifact → policy/approval → staging → verify → production → observe/rollback | Exact digest/environment, approval claim, deployment receipt, health/smoke evidence |
| API/data | Scope/data approval → fetch → extract → classify → job-scoped use → output | Actual file content/extraction hash, connector receipt, no secret leakage |

Oracle memakai penalaran lebih kuat pada ambiguitas, desain arsitektur, risiko, dan sintesis konflik. Parsing metadata, file hash, validation, test, metric calculation dan artifact indexing harus deterministik tanpa panggilan model berulang.

## 8. Resource dan efisiensi awal

Usulan awal, bukan kapasitas VPS yang telah diukur: global tiga worker, satu active writer per profile home, depth delegasi satu, dua ronde critique maksimum. Concurrency efektif adalah minimum antara cap native, budget job, resource host, tool quota dan project lock. API run cap bukan pengganti process/cgroup limit.

Worker standar: 1 CPU, 1 GiB RAM, 15 menit, 256 MiB output; build/backtest berat masuk lane tersendiri dengan reservasi resource dan concurrency satu. Control plane terpisah dari sandbox. CPU/RAM ditetapkan setelah inventory CT105/VPS; jangan mengambil semua RAM host Proxmox.

Budget contoh job: 50.000 token agregat input+output+reasoning, 12 panggilan model, 60 tool calls, dua retries aman, batas cost operator. Angka harus dipecah menjadi lease Oracle/worker/reviewer; jumlah alokasi tidak boleh melebihi job parent. Cached tokens tetap dilaporkan, billing dihitung memakai rate card aktual. Panggilan dengan cost tak terukur dibatasi secara konservatif, bukan dianggap gratis.

## 9. Struktur implementasi yang disarankan

Kode dapat memakai nama berikut atau padanannya pada repo aktual:

- gateway/: auth/session/transport, routes proxy Hermes, event cursor.
- hermes_extension/: job contract, policy compiler, approval/budget/evidence hooks, board adapter.
- connectors/: gdrive, gemini, vps observer, release executor; capability probes.
- worker_runner/: worktree/sandbox, manifest compiler, env allowlist, action receipts.
- registries/: agent/profile/skill/tool/project/target schema dan versioned manifests.
- data/: native session references, extension DB, artifact objects dan audit; private runtime, tidak di-commit.
- tests/: contract, negative policy, chaos/restart, offline integration, golden jobs/evals.

Jangan membuat folder ini sebagai engine baru sebelum memetakan source Hermes dan repo pengguna. Gunakan API/plugin native yang tersedia. Bila extension membutuhkan state tambahan, simpan tabel miliknya sendiri; jangan mengubah schema DB upstream tanpa migration resmi.

## 10. Prioritas implementasi

P0 capability/baseline dan contracts → P1 chat/state gateway → P2 profile/policy registry → P3 Oracle grill/synthesis → P4 worker sandbox → P5 data/connectors → P6 backtest/evals → P7 release/deploy → P8 rollout/observability. L0 read-only prototype boleh berjalan sebelum production executor; L3 effect tetap ditutup sampai gate lengkap.

Setiap TODO memiliki owner, dependencies, acceptance dan evidence. Estimasi ditulis sebagai S/M/L, bukan janji tanggal. Kelulusan P0/P1 lebih penting daripada memperbanyak skill/profil. Tidak menunggu semua 100 profile disiapkan untuk membuktikan satu job end-to-end.

## 11. Definition of done ekosistem

1. UI/gateway tidak membuat lifecycle pekerjaan secara lokal; ketika Hermes offline, terlihat offline/stale.
2. Chat CEO/staf merutekan profile/session yang benar dan tidak mencampur identity/memory.
3. Registry profil ke-101 berfungsi; concurrency tetap terkontrol.
4. Oracle menghasilkan question ledger dan plan berbukti tanpa menyamar sebagai Commander.
5. Semua effect tool melewati policy/lease; perubahan SOUL/skill/model tidak menaikkan izin.
6. Worker coding tidak dapat menulis production, membaca secret host, atau menggunakan privileged container.
7. Review yang tidak independen ditolak; laporan tanpa artifact/evidence tidak dianggap accepted.
8. Backtest reproducible dan terpisah dari real trading; release terikat digest/target/approval.
9. Restart/timeout/cancel tidak membuat replay efek eksternal spekulatif.
10. Efisiensi token dinilai lewat eval yang tetap menjaga kualitas dan zero critical policy bypass.

## Tambahan v1.1 — Quality workflow tujuh skill

Oracle memakai Grill Me/grilling sesuai intent; architect memakai improve-codebase-architecture untuk scoped review. Frontend Design dipakai author UI; Performance, Security Review, Web Design Guidelines dan Accessibility dipilih reviewers sesuai actual diff/risiko. Metadata routing proposal tidak membuat scheduler atau engine baru. Skill tidak mengganti authority, acceptance atau policy. Integration design pada SEVEN-SKILLS-HERMES.md; install/load/canary tetap tugas HEP-073..080.
