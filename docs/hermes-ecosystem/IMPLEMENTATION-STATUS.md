# Status implementasi

Checkpoint lokal: 14 Oktober 2026, `Asia/Makassar`. Worktree pengguna dipertahankan; dashboard belum di-commit, push, atau deploy. [tracking.json](tracking.json) memetakan seluruh 80 acceptance HEP: **2 verified, 9 implemented, 59 in-progress, 3 planned, 7 blocked**. `implemented` berarti source/kontrak lokal tersedia sesuai batas yang dicatat, bukan efek produksi atau seluruh migrasi selesai.

**Task/lifecycle/queue/checkpoint operasional masih dimiliki DATS Node.** Native Hermes baru menguasai session/run advisory CEO dan chat staf opt-in. `native_cutover_complete:false` dan `nativeLifecycleActive:false` tetap benar untuk lifecycle tugas. Extension SQLite tidak menjadi scheduler kedua.

## Bukti native yang sudah tersedia

- Hermes development revision `d3b25b52ad1318c526bdb259b600eeca3d5f38e6`, CLI 0.21.4, service `dats-hermes-gateway` dan 15 profil tercatat pada E07/E08. API memakai Tailscale `http://100.67.150.84:8642`; SSH maintenance memakai host key terpin. Hermes produksi lama CT105 tidak diganti pada checkpoint lokal ini.
- E09/E10 membuktikan empat combo `dashboard-ceo-oracle`, `dashboard-low`, `dashboard-medium`, `dashboard-high` melalui inference tool-free development. Provider keys tetap backend dan berbeda dari native profile keys. Ini bukan bukti metering/context semua model di dalam combo.
- [E12](evidence/native-advisory-live.json): delapan check CEO advisory nyata meliputi auth/CSRF, submit/replay/conflict, completion setelah restart DATS, isolasi key/profil, SSE, stop→cancelled, dan nol task produksi. [E15](evidence/native-event-live.json): lima check event/restart/context dua giliran, dua request advisory tanpa tools.
- [E14](evidence/native-event-source-contract.json): SSE native konsumtif tanpa cursor replay durable. Gap/reconnect harus membaca snapshot authoritative; event/tool streaming tidak menyelesaikan task.
- [E17](evidence/native-chat-live.json): enam check chat staf dua profil, idempotency/isolation/memory setelah restart lokal, tiga request model, nol task operasional. [E18](evidence/native-chat-checkpoint-local.json) mencatat regression setelah hardening chat/registry/readiness/skill.

HEP-008 dan HEP-010 tetap `verified` **untuk acceptance advisory/event terbatas tersebut**. Native `jobs_admin:false`; kontrak Kanban HTTP jobs tidak boleh ditebak dari nama route.

## Extension lokal terbaru

Regresi extension, dependency provisioning, dan server lokal dijalankan melalui `npm test`; hasil terbaru dicatat pada [E24](evidence/final-local-verification.json). Suite lulus; satu symlink privilege test dilewati pada Windows. Tes fixture, SQLite, HTTP lokal, dan browser lab berbeda dari native/live canary.

| Area | Implementasi dan integrasi lokal | Batas yang masih berlaku |
| --- | --- | --- |
| [Policy/approval/lease](POLICY-STORE.md) | Registry risk trusted, opaque Commander handle, one-use approval, expiry/revoke, single profile writer/global cap, stop scopes; BFF evidence write memakai hook | Belum dipanggil seluruh native tool/deploy effect; stop tidak menghentikan native process yang sudah berjalan |
| [Decision pipeline](DECISION-PIPELINE.md) | Pesan asli/actor trusted, dependency frontier, evidence/uncertainty, bounded critique, immutable spec/DAG; BFF question/answer/synthesize tersimpan | Spec selalu plan-only; native Oracle planning/automatic fact resolver/dispatch belum terhubung |
| [Artifact/outbox/cache](ARTIFACT-STORE.md) | Actual SHA-256 bytes, immutable lineage, project/clearance ACL, secret rejection, durable idempotency/revision conflict, validated snapshot restore, scoped cache/trace refs | UTF-8 text saja; binary extraction/native job ACL/cross-DB native restore belum ada; refs bukan bukti sukses |
| [Budget/routing](BUDGET-ROUTING.md) | Aggregate ceilings, unknown charge penuh, overage freeze, exact combo capability policy, provider-envelope validator; BFF parent dari spec | Actual usage/ratecard/settlement dan fallback inventory belum diwiring native; tidak mengklaim token savings |
| [Drive connector](DATA-CONNECTOR.md) | Allowlist/scopes/ACL/MIME/version, text/Docs export, lineage, default-disabled bounded description write dan durable reconcile | OAuth/encrypted token backend/actual account probe belum tersedia; fixture HTTP bukan Drive canary |
| [Quant contracts](QUANT-VALIDATION.md) | Byte dataset validation, frozen trials, quality/purging, OOS sealing/reclassification, fixture cost stress, research review/paper checks | Real licensed dataset/strategy engine/paper source belum ada; `profitEvidence:false`, `liveTradingAuthorized:false` |
| [Release/operations](RELEASE-GATES.md) | Immutable contract, no-op JIT approval/idempotency/receipt/target lock, readiness denial, sanitized counters, pure WITA next-occurrence | Tidak ada deployment executor/timer baru; staging/production/rollback dan single native dispatcher belum terbukti |

`scripts/hermes-control-api.cjs` menghubungkan extension dengan sesi Commander/CSRF existing. Readiness menyatakan batas native/budget/data/quant/release; client tidak dapat memasok actor atau memberi production scope. BFF tidak memindahkan ownership task existing.

## Chat, profil, skill, dan sandbox

Chat native opt-in memakai Factory version/digest/combo dan key khusus profil; preflight memastikan tools nonaktif. Credential yang dikenali ditolak sebelum histori. Mutasi profil saat request berjalan diperiksa kembali. Lampiran 415; batal menghentikan polling, bukan otomatis run upstream. Durable binding dibatasi 1.000 tanpa retirement otomatis.

Factory/registry membedakan 100 template inert, instance runtime, dan avatar; employee 101+ teruji tanpa 100 proses. Mapping profil baru memerlukan provisioning operator. Perubahan SOUL/model tidak memperluas tools/target.

Bundle skill berisi 63 berkas upstream terpin, 14 entry, dan 12 adaptasi mirror. E19 membuktikan scanner native `community: safe`, instalasi 12 adaptasi `dats-*` pada 15 profil development, serta 180 discovery/load lewat proses native baru. Tools/config dan skill lama tidak berubah; tanpa request model. Penolakan awal false positive disimpan, perubahan nama dependency dan redaksi budget dicatat dalam provenance V2. Tujuh referensi Sentry hilang; notice lisensi standalone guideline belum lengkap sehingga dua entry tetap dikarantina. Helper route belum dipakai otomatis backend; behavioral task canary, token benchmark dan rollback rehearsal belum dilakukan. `runtime_enabled:false` dan `installed:false` pada lock/receipt staging tetap merekam status sumber, bukan receipt instalasi. [Panduan instalasi](NATIVE-SKILLS-INSTALLATION.md) menjelaskan bukti dan recovery.

Development-fixer memeriksa source/test closure fingerprint, marker mulai tes, hasil terminal, dan cleanup. Rootless Linux/cgroups/image digest/resource readiness tersedia; Docker/Podman/image terverifikasi belum tersedia pada host yang diperiksa. HEP-035/040 blocked; syntax/unit adapter bukan app test dan tidak ada fallback menjalankan untrusted project di host.

## Pekerjaan source yang masih belum dibangun

Tiga entry masih `planned`; entry `in_progress` tetap parsial sampai seluruh acceptance terbukti:

1. **HEP-011**: projection UI/core dari native authoritative task state; tidak membuat local completion/approval saat native hilang.
2. **HEP-058/060**: dedicated typed executor/pinned target/nonroot boundary, kemudian authorized immutable staging canary. No-op belum memenuhi keduanya.

Source partial juga memerlukan hook policy/budget tiap actual effect, native fact/critique planning, full trace/ACL, external cache freshness, walk-forward runner, single-owner scheduling, dan operational metrics/interrupt reconciliation. Status `in_progress` tidak menghapus pekerjaan ini.

HEP-031 source review E21 memastikan belum ada jobs-admin HTTP endpoint. Python/SQLite functions bisa menjadi basis adapter khusus development, tetapi `dispatch --dry-run` tetap reclaim/mutate dan create idempotency memiliki race. Cutover sengaja tetap dimatikan sampai dispatcher, ACL, tools, sandbox, budget, outbox dan rekonsiliasi terikat.

HEP-079 memiliki baseline lab E23: tiga run pada satu Windows/Chrome/Intel UHD/headless environment. Median lokal DCL 318 ms, load 847 ms, 2.70 MB resource transfer dan RAF 24 fps pada 1440×900. Variasi request jadwal eksternal besar; belum ada field/mobile/low-end/pre-change sample, sehingga angka ini bukan target performa ataupun klaim peningkatan.

HEP-013 kini partial: durable migration freeze menjaga queued task/approval/history dan membiarkan worker in-flight drain. GET migration hanya membaca runtime yang sudah aktif; runtime belum diinisialisasi dilaporkan unknown/null tanpa memulai scheduler. Plan/confirm/resume serta direct worker/Oracle start menolak freeze atau runtime closed/storage-error; planning memeriksa ulang setelah await. Regresi mencakup freeze/restart, delayed planning, direct dispatch, storage error, serta passive diagnostics. Ini belum queue export/import atau ownership handover; dummy approvals belum dimigrasikan dan tidak ada auto replay.

## Prasyarat eksternal dan acceptance tertahan

- Sandbox rootless/image/dependency/test manifests: **HEP-035/040**.
- Native skill task canary/benchmark/rollback: **HEP-075/076/077/080**. Scan/install/discovery/load 12 adaptasi kini terbukti pada development (E19); security-review tidak dipromosikan saat support references hilang. Loader canary tidak memenuhi behavioral acceptance pekerjaan.
- Controlled ownership cutover: **HEP-071**, menunggu native bridge/projection/freeze/recovery dan proof satu dispatcher.
- OAuth/encrypted token backend/account ACL/conditional-write probe; provider usage/cost; licensed quant data/engine/paper feed; staging/rollback/backup rehearsal dan full VPS inventory belum tersedia atau belum terverifikasi. Kontrak lokal fail-closed.

HEP-031 kini sudah ditriase terhadap source native terpin, tetapi bridge belum dibangun: Python/SQLite API tersedia tanpa jobs-admin HTTP endpoint, dan `dispatch --dry-run` bukan probe pasif. HEP-011/013 projection/cutover preparation tetap menunggu sumber task native dan bukti ownership. Tidak ada status dokumen ini yang memberi approval deploy, transaksi nyata, perubahan layanan produksi, atau migrasi database.

Rincian per-entry/dependency ada pada [tracking](tracking.json), [indeks bukti](EVIDENCE-INDEX.md), [ownership](migration-map.md), dan [setup LAN](LAN-HERMES-SETUP.md). Source inspection, fixture, HTTP lokal, dan native live tidak saling menggantikan.
