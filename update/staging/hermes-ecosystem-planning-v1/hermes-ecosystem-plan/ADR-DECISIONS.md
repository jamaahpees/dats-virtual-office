# Decision records awal

## ADR-001 — Hermes memiliki ekosistem operational

Status: keputusan Commander. Dashboard projection/gateway; native Hermes profile/session/queue/runtime authoritative. Tambahan job/policy/executor dibangun dalam ekosistem Hermes, bukan planner Node kedua. Konsekuensi: migrasi existing Node domain logic, capability probe dan status mapping wajib. Backend auth/transport/connector boundary tetap dapat terpisah sebagai layanan tepercaya.

## ADR-002 — Oracle otomatis menelaah fakta, authority tetap nyata

Status: keputusan Commander dengan rancangan penerapan. Auto-answer hanya untuk fakta/jawaban terdahulu yang berlaku; assumptions berlabel; unresolved target/privacy/production/money permission memblokir effect terkait. Synthesis selalu mengikat source/decision refs, tidak menciptakan jawaban manusia. Konsekuensi: perlu question ledger, intent/authority separation dan bounded critique eval.

## ADR-003 — 100 profile adalah katalog dinamis

Status: keputusan Commander. Tidak ada batas hardcoded 10 atau 100. Concurrency/resource/budget dibatasi secara independen; usulan awal tiga worker, satu writer per home. Konsekuensi: registry/version/status dinamis dan test create profile 101+, tanpa menyalakan semua profile.

## ADR-004 — Skill eksternal selective dan pinned

Status: permintaan Commander; detail promotion merupakan usulan. Matt Pocock sebagai sumber utama telaah/spec/tickets; security/Workspace/coding supplement sesuai job. Tidak auto-load/install semua repo; hash/license/dependency/scan/eval lock sebelum promotion. Konsekuensi: compatibility adapter Hermes dan benchmark quality/token, bukan percaya stars sebagai bukti keamanan.

## ADR-005 — Completion memerlukan evidence dan verifier

Status: rancangan turunan kebutuhan safeguard. Native worker completion tidak otomatis accepted atau izin release. Approval production terikat exact artifact/target/action; historical backtest terpisah dari real trading. Konsekuensi: artifact lineage, independent review, receipt/reconciliation, rollback/recovery and negative tests.

## ADR-006 — Resource/cost ditetapkan setelah inventory

Status: usulan yang belum diaktifkan. Default budget/token/resource hanya starting profile; actual cap memakai host/provider quotas dan authority operator. Missing sandbox/model/target/cost proof → blocked/unsupported, bukan fallback privileged atau unlimited. Konsekuensi: P0 inventory dahulu dan budget allocator agregat yang deterministik.
