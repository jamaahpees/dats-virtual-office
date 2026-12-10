# Struktur data, gateway dan integrasi API

## 1. Canonical data

| Entitas | Pemilik/relasi | Data minimum |
| --- | --- | --- |
| AgentSpec | Registry profile Hermes | id, description, Soul ref, profile/policy/skill revisions, project scopes, lifecycle |
| Session/Conversation | Hermes profile state | profile/session IDs, transport identity, original message refs; private |
| Decision/Question | Extension Hermes → request/plan | answer_kind, provenance, dependency, uncertainty, blocking |
| Plan/JobSpec | Extension → native task ID | immutable typed scope, target, acceptance, budget, versions, DAG |
| Task/Run | Hermes native queue/runtime | native IDs, attempt, lease, phase mapping, heartbeat/result |
| Approval/Authority | Trusted policy service | human actor, action/target/digest binding, expiry, revoke/consume |
| ToolReceipt/Evidence | Executor/verifier → job/attempt | command/action, timestamp, code/status, source hash, output digest |
| Artifact/Dataset | Scoped artifact store | content hash, URI, MIME, classification, producer, schema, parent lineage |
| BacktestTrial | Research manifest → run | frozen data/config/engine, seed, costs, metrics, trial accounting |
| Release/Deployment | Release executor → artifact/target | immutable digest, source SHA, gate evidence, receipt, rollback |
| BudgetUsage | Job and child leases | input/output/reasoning/cached tokens, calls, tool/runtime, cost source |
| Event/Audit | Hermes + extension/executor | event ID, sequence, aggregate revision, actor, scope, sanitized payload |
| SkillLock | Profile/policy → verified bundle | origin, exact revision/hash, dependency closure, license, scan, eval result |

Hermes-native conversation/profile/board DB menjadi sumber state native. Extension menambah metadata yang belum tersedia tanpa membuat scheduler duplikat. Storage usulan single-host: SQLite WAL untuk tabel extension miliknya sendiri dan object/filesystem hash store untuk artifact. Upgrade ke service DB dilakukan bila topology/concurrency menuntut; tidak wajib sejak awal. Shared network filesystem tidak otomatis aman untuk SQLite locking/WAL.

Ketika native queue dan extension metadata berada di DB berbeda, gunakan transactional outbox/idempotent reconciliation. Jangan mengklaim atomic transaction lintas dua DB. Effect selalu mengecek policy/authority/lease aktual sebelum berjalan. UI projection boleh cache, namun membawa event cursor/revision/stale flag dan tidak mengubah authoritative job state.

## 2. Artifact dan knowledge

Namespace usulan: project/env/job/attempt/type/hash. Simpan original immutable, extraction/chunk result sebagai artifact baru, jangan menimpa data asli. Metadata menunjuk lineage; DB tidak diisi PDF/video/dataset besar.

Classification: public, internal, confidential, secret. Secret tidak masuk model/index. Confidential hanya ke provider/region/project scope yang diizinkan. Data yang dibaca dari Drive/repo/web adalah input tidak tepercaya, bukan perintah yang dapat mengubah policy.

Pisahkan profile memory, shared curated project knowledge, dan job scratch. Shared knowledge punya owner/version/source freshness; worker mengajukan perubahan melalui review, bukan menimpa semua memory. Semantic index/RAG hanyalah turunan yang dapat dibangun ulang, bukan sumber izin/fakta tanpa source.

Retention awal usulan: scratch tujuh hari setelah close; sanitized run logs 30 hari; evidence/approval/release 180 hari atau policy pemilik; backtest data/manifest dipertahankan selama eksperimen reproducible diperlukan. Data deletion mengecek legal/project retention. Backup DB + artifact index konsisten, restore diuji, secret vault punya backup boundary sendiri.

## 3. Gateway dan chat

Pesan UI membawa tujuan/mode/attachment references; actor diisi dari authenticated session. Backend UI mem-proxy Hermes; tidak membuat persona/planner lokal. CEO Discussion/advisory tetap dapat no-effect. Chat langsung worker memakai profile/session yang dituju dengan tool policy yang sesuai, bukan API full-toolset bebas untuk semua pengguna.

Native API compat /v1/chat/completions dan native stateful routes memiliki semantics berbeda. Streaming tool indicators adalah progress, bukan hasil. Pilih route yang menjaga session/profile ownership setelah capability probe; jangan mencampur profil melalui conversation string yang sama. Jika multiplex didukung, route prefix dan key ownership mengikuti versi native; jika tidak, explicit adapter registry.

Usulan contract adapter frontend (bukan klaim endpoint native): read profile/session/job/artifact state, send message, submit immutable plan confirmation/approval, pause/cancel, subscribe event cursor. Adapter menerjemahkan ke native/plugin API; tidak menebak endpoint hanya karena URL terlihat konsisten.

Session cookies secure/HttpOnly/SameSite, CSRF dan origin/body/rate guards diterapkan oleh gateway. Bearer Hermes/provider token hanya backend. Default browser same-origin; CORS ke Hermes tidak dibuka untuk seluruh origin. Hermes offline → 503/offline projection, bukan jawaban dummy yang ditampilkan sebagai live.

## 4. Google Drive

Connector pertama: per-file access dengan OAuth drive.file jika workflow dapat memakai file yang dipilih/dibuat/dibagikan ke aplikasi. Ini tidak otomatis membuka seluruh subtree folder. Bila perlu membaca arsip lain, scope/read-only alternative dan consent dievaluasi secara eksplisit. Service account tidak otomatis memiliki akses ke My Drive pengguna; ACL dan shared-drive support harus diperiksa.

Pisahkan credential client, refresh token terenkripsi, OAuth account ID, approved file/root IDs, dan service method allowlist. Scopes dan permissions sama-sama menentukan akses. File/shortcut/parent membership diperiksa oleh connector, bukan string folder_name dari model. Default operations metadata/read/export; upload/update/share/delete memerlukan authority sesuai matriks.

Binary files dibaca lewat download yang sesuai API; Docs/Sheets/Slides memakai export yang sesuai. Lampiran: metadata → akses/MIME/size check → actual content fetch/export → extraction/OCR bounded bila perlu → content/extraction hashes → classification → selected chunks. Model tidak diklaim membaca isi bila hanya filename/metadata yang dikirim. Unsupported MIME/oversize → unsupported/needs processing, bukan sukses kosong.

Gunakan file ID/version/modifiedTime/hash untuk cache freshness dan conflict detection. External write memakai precondition yang didukung atau read-before-compare; unknown result masuk reconcile. Drive adalah sumber/archive/distribution, bukan authoritative job queue atau tempat menyimpan raw secrets.

## 5. Gemini dan model router

Gemini dipakai sebagai provider/model atau connector capability yang terdaftar. Existing 9Router route dapat dipertahankan bila provider mapping/usage semantics teruji. Jangan membuat panggilan model direct tersembunyi yang menghindari budget/policy Hermes.

Model ID diambil dari inventory aktif; role Oracle/worker/reviewer adalah routing policy, bukan hardcoded nama model populer. Verifikasi schema/output, context limit, token counter, streaming, usage/cached/reasoning meter, rate/quota, cancellation dan privacy boundary. Fail loudly bila model slot yang dipin tidak tersedia; fallback harus diizinkan dan terekam.

Input berupa intent + manifest + evidence slices + selected skill. Structured output membantu format, tetapi tetap divalidasi secara deterministik dengan schema/enum/permission checks. Respons model tidak dipercaya sebagai tool authority, result evidence atau human approval.

Token counting dilakukan sebelum request jika route mendukung. Pertahankan prefix stabil yang disanitasi, pisahkan dynamic job suffix, dan evaluasi caching provider. Explicit caching memerlukan API/model support, minimum ukuran dan TTL; tidak semua endpoint Gemini mendukungnya. Cache key terikat project/data classification/model/prompt/skill/source revision; credential dan secret tidak dicache ke provider.

## 6. Connector registry dan test contract

Setiap connector: id/version/owner, origin allowlist, supported methods, typed params, auth_ref, scope/data policy, timeout/retry/idempotency behavior, rate/cost meter, freshness, test fixture and capability receipt. Connector belum dikonfigurasi tidak dimunculkan sebagai aktif.

Offline tests memakai fixture jelas; live probe pertama read-only. Skenario wajib: OAuth revoked/expired, wrong file ACL, empty export, unsupported media, quota/429, Gemini malformed JSON, model unavailable, missing usage, stale cache, two writes conflict, receipt lost and reconnect duplication. Bukti smoke tidak mengekspos file pribadi atau secret.

## 7. Kontrak hashing dan versioning

Job fingerprint harus dihitung controller dari immutable intent, target/environment, typed params, scope, acceptance, budget, dependencies dan source/profile/policy/skill revisions. Gunakan canonical encoding yang terdokumentasi dan test vectors; jangan mengambil spec_digest yang ditulis model sebagai bukti. Exclude field digest sendiri, mutable execution status, approval token/reference dan receipts agar tidak terjadi circular binding. Trusted actor/scope grant tetap diikat pada authority claim yang ditandatangani. Approval menunjuk fingerprint exact dan audience executor.

Normalize numeric/currency tanpa floating rounding ambigu; billing ledger menggunakan integer micro-USD atau decimal lossless, provider usage aslinya tersimpan tersanitasi. Adapter menormalkan token categories agar output/reasoning yang saling mencakup pada provider tertentu tidak dihitung dua kali; cached input tetap input, sementara billed rate mengikuti tarif provider aktual. Field max_cost_usd pada contoh adalah format manusia, dikonversi dan divalidasi controller sebelum hashing/lease. Setiap parameter change menghasilkan new revision/digest dan policy recheck. Schema valid tidak membuktikan canonical hash, target existence, actor authority atau cryptographic claim.
