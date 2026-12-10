# TODO roadmap — 80 pekerjaan implementasi

Semua status **planned**. Owner adalah role yang dipetakan ke profile nyata. Urutkan berdasarkan dependensi, bukan hanya nomor ID; HEP-073..080 melengkapi integrasi tujuh skill. Effort relatif, bukan deadline.

## P0 — Baseline dan kontrak

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-001 | Audit source/versi Hermes dan repo DATS terbaru<br>integration | — | Build/revision source dan perbedaan README/source tercatat tanpa secret; planner Node duplikat dipetakan<br>Bukti: capability-baseline.json + migration-map.md |
| HEP-002 | Probe profile, API session, queue, skills dan plugin native<br>integration | HEP-001 | Setiap native endpoint/flag yang dipakai punya supported/unsupported evidence; tidak ada endpoint hasil tebakan<br>Bukti: sanitized-help-and-capability-report.json |
| HEP-003 | Inventory CT105/VPS, jaringan dan resource<br>platform | HEP-001 | Alamat, listener, CPU/RAM/disk, service user, host keys dan quotas berasal dari observasi/konfigurasi nyata<br>Bukti: inventory-manifests + read-only probe receipts |
| HEP-004 | Map ownership native/extension/gateway<br>architect | HEP-001, HEP-002 | Satu dispatcher authoritative dan satu owner per state; auth/relay tetap di BFF; no frontend engine<br>Bukti: ADR ownership + state mapping |
| HEP-005 | Tetapkan authority/tool boundary minimum<br>security | HEP-002, HEP-004 | Gateway advisory tidak memperoleh production tools; inherited child access dan secret boundary dipetakan<br>Bukti: policy matrix + threat test design |
| HEP-006 | Finalisasi schemas dan canonical fingerprint<br>contract | HEP-004, HEP-005 | Unknown parameters ditolak; digest mengikat immutable target/spec/versions dan tidak mencakup approval token; valid/invalid fixtures<br>Bukti: schema test results + canonicalization spec |

## P1 — Gateway dan state projection

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-007 | Rancang session auth, origin/CSRF/rate limits<br>gateway | HEP-005, HEP-006 | Actor tak dapat dipasok model/client; browser tidak menerima backend keys<br>Bukti: auth negative tests |
| HEP-008 | Hubungkan chat CEO advisory ke native Hermes<br>gateway | HEP-002, HEP-005, HEP-007 | Profile/session yang benar, no-effect tools policy, offline status eksplisit; response fixture bukan live<br>Bukti: chat contract and read-only smoke evidence |
| HEP-009 | Routing direct chat ke profile dinamis<br>gateway | HEP-008 | Chat antarprofile tidak mencampur session/Soul/memory; unknown profile ditolak<br>Bukti: cross-profile isolation tests |
| HEP-010 | Native event stream/cursor dan reconnect adapter<br>gateway | HEP-002, HEP-006, HEP-007 | Duplicate events dedup; gaps memicu snapshot reconcile; tool streaming bukan accepted result<br>Bukti: event replay fixtures + reconnect test |
| HEP-011 | Ganti OfficeCore operational logic menjadi projection<br>frontend | HEP-004, HEP-008, HEP-010 | UI tidak membuat task/approval/completion lokal dan menampilkan stale/offline saat Hermes hilang<br>Bukti: projection unit/DOM tests |
| HEP-012 | Mapping native task/run/artifact ke frontend contracts<br>integration | HEP-002, HEP-006, HEP-010 | Mapping status/phase berversi; unmapped native state tidak diberi sukses palsu<br>Bukti: mapping fixtures + contract test |
| HEP-013 | Protokol cutover planner/queue Node lama<br>integration | HEP-001, HEP-004, HEP-012 | Scheduler lama freeze; old history disimpan berlabel; approval dummy tidak diimpor; no replay running effects<br>Bukti: cutover dry-run + rollback plan |
| HEP-014 | Golden vertical slice L0 gateway-Hermes<br>reviewer | HEP-008, HEP-009, HEP-010, HEP-011, HEP-012 | Pesan → Hermes → bounded read → sourced result → UI; no duplicate domain queue<br>Bukti: end-to-end evidence + independent review |

## P2 — Registry, skill dan policy

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-015 | Import existing profile dan katalog awal 100<br>registry | HEP-002, HEP-006, HEP-014 | Registry membedakan existing/proposed/provisioned; jumlah worker bukan ukuran katalog<br>Bukti: registry import report |
| HEP-016 | CRUD/version/archive profile tanpa batas 10/100<br>registry | HEP-015 | Create profile 101+, edit revision dan archive bekerja; history IDs tidak hilang<br>Bukti: dynamic-registry tests |
| HEP-017 | Profile Soul berbeda dari permission policy<br>security | HEP-005, HEP-015, HEP-016 | Mengubah SOUL/role/model tidak memberi target/tool baru; policy digest diikat ke job<br>Bukti: privilege-escalation negative tests |
| HEP-018 | Resolve/pin selected skill repos dan seluruh closure<br>skills | HEP-002, HEP-006, HEP-015 | Exact commit/path/license/support deps terverifikasi; wrappers tanpa dep ditandai incomplete; tujuh pilihan Commander, direct/recursive deps dan remote guideline snapshot tercatat<br>Bukti: skill lock + dependency inventory |
| HEP-019 | Quarantine/scanner dan compatibility adaptation<br>skills | HEP-005, HEP-018 | No auto script/env passthrough; harness mapping diuji, dangerous verdict tidak dibypass default; native loader, named tools, wrapper metadata, CDN/headless report dan mutable include diadaptasi eksplisit<br>Bukti: scan + adaptation diff + offline eval |
| HEP-020 | Implement effect policy hook dan trusted lease<br>security | HEP-006, HEP-017, HEP-019 | Tool/executor revalidates actor, target, scope, versions, budget dan lease tiap effect<br>Bukti: negative policy/property tests |
| HEP-021 | Approval/revoke/expiry dengan action binding<br>security | HEP-006, HEP-007, HEP-020 | Self approval/spoof/replay/changed params ditolak; check just-in-time sebelum action<br>Bukti: approval lifecycle test receipts |
| HEP-022 | Global concurrency dan satu profile writer<br>platform | HEP-002, HEP-003, HEP-020 | Effective cap mengikuti native/resources/budget; dua dispatcher/writer konflik ditolak<br>Bukti: race and resource-cap tests |
| HEP-023 | Promote selected skill mirror per profile<br>skills | HEP-018, HEP-019, HEP-020 | Hash/scan/eval cocok, mirror read-only, selected catalogue; rollback aman; fresh-session actual listing/load receipts per profile dibutuhkan sebelum installed/active_verified<br>Bukti: install audit + canary eval |
| HEP-073 | Pin tujuh skill, lisensi dan recursive support closure<br>skills | HEP-018 | Kelima repo + guideline source mendapat exact commit/hash/license; grilling/codebase-design/domain-modeling dan support paths lengkap<br>Bukti: seven-skill-lock + dependency/license inventory |
| HEP-074 | Implement adapter invocation dan snapshot guideline<br>skills | HEP-019, HEP-073 | Named tools/metadata terpetakan; no unauthorized spawn/CDN; guideline snapshot tercatat; dependency bodies masuk limit/budget<br>Bukti: adaptation diff + loader/remote-include negative tests |

## P3 — Oracle Grill/Sintesis/Dispatch

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-024 | Capture intent dan exclusions dari Commander<br>oracle | HEP-006, HEP-007, HEP-014 | Plan-only tetap no-effect; original actor/message refs dapat ditelusuri<br>Bukti: intent golden fixtures |
| HEP-025 | Decision tree/frontier dan question ledger<br>oracle | HEP-006, HEP-024 | Dependent question tidak dijawab sebelum prerequisite; ledger memiliki evidence/uncertainty<br>Bukti: ledger fixtures + DAG validation |
| HEP-026 | Auto-answer fakta dari source dan context<br>oracle | HEP-023, HEP-025 | Known facts dibaca, asumsi berlabel, authority tidak dibuat model; critical unknown diblokir<br>Bukti: grounding eval report |
| HEP-027 | Bounded critique dan contradiction detection<br>oracle | HEP-025, HEP-026 | Maksimal dua ronde, ronde kedua punya evidence baru; conflict Commander supersedes old decision<br>Bukti: critique golden-job results |
| HEP-028 | Sintesis spec dan tickets dari jawaban Commander<br>oracle | HEP-023, HEP-026, HEP-027 | Spec revision/DAG/acceptance dihasilkan dari settled decisions; publishing eksternal tidak otomatis<br>Bukti: spec/ticket artifacts + reviewer findings |
| HEP-029 | Budget allocator dan provider usage ledger<br>policy | HEP-006, HEP-020, HEP-022 | Jumlah reserve/child/reviewer tidak melewati parent; unknown usage/cost ditangani konservatif<br>Bukti: budget invariant tests |
| HEP-030 | Model tiers dan fallback capability routing<br>oracle | HEP-002, HEP-017, HEP-029 | Actual provider/model teruji; fallback tak menaikkan permission atau melanggar data policy<br>Bukti: model-route receipts |
| HEP-031 | Dispatch plan valid ke native Hermes queue<br>integration | HEP-012, HEP-020, HEP-021, HEP-022, HEP-028, HEP-029, HEP-030 | Job/approval/versions valid sebelum ready; async outbox mapping tidak membuat scheduler kedua<br>Bukti: queue idempotency and reconcile tests |
| HEP-032 | Eval Oracle Grill-Sintesis dan injection<br>reviewer | HEP-026, HEP-027, HEP-028, HEP-031 | Question count/cost/quality diukur; zero critical authority bypass pada golden suite<br>Bukti: oracle eval scorecard |
| HEP-075 | Canary Grill Me dan architecture pada Hermes<br>oracle | HEP-023, HEP-028, HEP-032, HEP-074 | Grilling auto-fact-grounded tidak membuat approval; architecture scoped menghasilkan ADR conflicts dan alternatives; fresh session benar<br>Bukti: two-flow canary + ledger + architecture artifact |

## P4 — Worker coding sandbox dan quality review

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-033 | Project manifest/trusted commands per app<br>platform | HEP-003, HEP-006, HEP-020 | Repo/ref/stack/locks/tests/allowed paths berasal dari audit; command bukan shell bebas<br>Bukti: manifest compiler tests |
| HEP-034 | Workspace/worktree dan source fingerprint<br>worker | HEP-031, HEP-033 | Isolated base SHA, no host secrets/hooks/production mount, allowed diff scope<br>Bukti: workspace isolation checks |
| HEP-035 | Digest-pinned rootless sandbox runner<br>platform | HEP-003, HEP-020, HEP-033, HEP-034 | Image tersedia, no privileged/socket/host namespaces, limits enforced; missing sandbox → blocked<br>Bukti: sandbox negative tests |
| HEP-036 | Dependency provisioning allowlist dan offline test<br>worker | HEP-033, HEP-035 | Lock/hash pinned; test network-off; package/image download terpisah dari model command<br>Bukti: provision and network-denial evidence |
| HEP-037 | Implement code patch + targeted regression loop<br>worker | HEP-023, HEP-034, HEP-035, HEP-036 | Diff sesuai scope; baseline vs regression terpisah; fresh test evidence<br>Bukti: patch and test artifacts |
| HEP-038 | Trusted verifier dan independent code review<br>reviewer | HEP-020, HEP-037 | Author tidak mereview diri sendiri; changed tests tidak sendirian membuktikan correctness<br>Bukti: independence and malicious-test fixtures |
| HEP-039 | Pause/cancel/lease loss/process-group cleanup<br>runtime | HEP-022, HEP-031, HEP-035 | No new effects setelah revoke; uncertain remote tidak replay; cleanup tidak menghapus evidence<br>Bukti: chaos and cancellation test logs |
| HEP-040 | End-to-end coding worker canary<br>reviewer | HEP-037, HEP-038, HEP-039 | Read → patch → tests → review → artifact, tanpa production access atau auto deploy<br>Bukti: canary acceptance report |
| HEP-076 | Canary Frontend Design sesuai brief DATS<br>frontend | HEP-040, HEP-074 | Scoped UI build respect base fullscreen/menu atas/chat CEO; error/offline/review states diuji tanpa scene 3D baru<br>Bukti: design intent + diff + rendered state evidence |
| HEP-077 | Independent Sentry review dan safeguard ledger<br>security-reviewer | HEP-038, HEP-074 | High confidence data-flow evidence; missing enforcement tetap blocked; no finding tidak menjadi safe/approval; tool mappings bounded<br>Bukti: security review + needs-verification + guard gaps + injection fixtures |
| HEP-078 | Guideline dan accessibility review terintegrasi<br>ui-reviewer | HEP-076, HEP-074 | Pinned rule provenance, de-dup findings; DOM/canvas fallback, keyboard/focus/reduced motion; manual limits tercatat<br>Bukti: UI/a11y reports + rendered/keyboard receipts |

## P5 — Data dan API

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-041 | Native references + extension DB ownership<br>data | HEP-004, HEP-006, HEP-012, HEP-031 | Conversation/task native tidak disalin menjadi authority kedua; table extension ownership jelas<br>Bukti: data schema/migration ADR |
| HEP-042 | Artifact hash store dan lineage/classification<br>data | HEP-020, HEP-041 | Original immutable, extraction baru, job/project ACL, no raw secret indexing<br>Bukti: artifact/lineage/ACL tests |
| HEP-043 | Outbox/reconcile, backups dan restore<br>data | HEP-031, HEP-041, HEP-042 | No claim atomicity dua DB; crash recovery dan restore konsisten; wrong event revisions detected<br>Bukti: recovery/restore receipts |
| HEP-044 | GDrive OAuth account/least-scope setup<br>connector | HEP-007, HEP-020, HEP-042 | Token backend encrypted/ref only; per-file scope dan actual ACL/probe verified<br>Bukti: OAuth/access read-only probe |
| HEP-045 | Drive content fetch/export/extraction pipeline<br>connector | HEP-023, HEP-042, HEP-044 | Actual bytes/extraction hash; MIME/size/shortcut/ACL checks; filename-only tidak disebut read<br>Bukti: binary/native-doc contract tests |
| HEP-046 | Gemini/provider structured output and usage<br>connector | HEP-029, HEP-030, HEP-042 | Model/capability/format/usage/quota/readiness teruji; malformed output ditolak<br>Bukti: provider contract fixtures + read-only probe |
| HEP-047 | Cache/RAG scoped source freshness<br>data | HEP-023, HEP-042, HEP-045, HEP-046 | Cache key project/model/version/clearance; stale source reload, no secret/cross-project leakage<br>Bukti: cache invalidation tests |
| HEP-048 | Controlled API writes dan idempotency<br>connector | HEP-020, HEP-021, HEP-043, HEP-044, HEP-045 | Exact resources/authority; conflict dan receipt loss masuk reconcile; no unlimited upload/share<br>Bukti: write-guard fixture receipts |
| HEP-049 | Integration data/API security canary<br>reviewer | HEP-043, HEP-045, HEP-046, HEP-047, HEP-048 | Revoked OAuth, quota, unsupported attachment, malformed JSON, data injection teruji<br>Bukti: integration acceptance scorecard |

## P6 — Backtesting dan evaluasi

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-050 | Dataset/strategy/experiment manifest<br>research | HEP-006, HEP-020, HEP-042 | Origin/license/hash/time semantics/cost assumptions/split frozen; missing data tetap blocked<br>Bukti: dataset and experiment schema tests |
| HEP-051 | Data quality dan leakage-aware splits<br>research | HEP-035, HEP-050 | Missing/duplicate/time alignment/bias/label overlap diuji; future information ditolak<br>Bukti: data-quality and leakage reports |
| HEP-052 | Deterministic engine/baseline dan trial ledger<br>backtest | HEP-036, HEP-050, HEP-051 | Engine/config/data/seeds pinned; semua trial disimpan; fixture tidak menjadi profit evidence<br>Bukti: reproducibility receipts |
| HEP-053 | Walk-forward/OOS dan biaya execution stress<br>backtest | HEP-051, HEP-052 | OOS tidak dipakai retune tanpa reclassification; spread/fee/slippage/funding as stated<br>Bukti: OOS/stress metric artifacts |
| HEP-054 | Independent quant review dan limitations<br>reviewer | HEP-038, HEP-050, HEP-052, HEP-053 | Trial selection/overfitting/data quality diperiksa; no universal profit guarantees<br>Bukti: quant review report |
| HEP-055 | Paper forward dan divergence monitoring plan<br>research | HEP-049, HEP-053, HEP-054 | No broker real tools; forward data freshness/difference tracked under manifest<br>Bukti: paper-forward acceptance plan |
| HEP-056 | Coding-agent/token efficiency benchmark<br>oracle | HEP-023, HEP-029, HEP-032, HEP-040, HEP-049 | Baseline/builtin/curated compared on same jobs; actual usage/cost, quality and zero critical bypass<br>Bukti: token-quality benchmark report |
| HEP-079 | Web performance baseline dan canary<br>performance-reviewer | HEP-076, HEP-074 | Same build/device/network repeat runs; lab/field dan engine latencies dipisah; no claimed improvement without measurements<br>Bukti: trace + repeat-run data + regression table |

## P7 — Release/deploy/operasi

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-057 | Immutable release and rollback contract<br>release | HEP-006, HEP-021, HEP-038, HEP-040, HEP-043 | Artifact/source/env/test/review/target binding dan migration rollback explicit<br>Bukti: release schema + gate tests |
| HEP-058 | Dedicated executor target/action allowlist<br>executor | HEP-003, HEP-020, HEP-021, HEP-057 | Typed actions only; nonroot/host-key pin; coding worker cannot call privileged path<br>Bukti: executor denial tests |
| HEP-059 | Deploy dry-run/no-op dan receipt protocol<br>executor | HEP-039, HEP-057, HEP-058 | No actual effect in dry run; expected revision/idempotency/receipt recovery verified<br>Bukti: dry-run deployment evidence |
| HEP-060 | Staging canary dengan immutable digest<br>release | HEP-040, HEP-049, HEP-057, HEP-059 | Exact build digest, authorized scope, dependency/readiness/smoke checks all recorded<br>Bukti: staging release receipt + smoke results |
| HEP-061 | Production approval and just-in-time recheck<br>release | HEP-021, HEP-038, HEP-057, HEP-060 | Changed digest/env/revision/expired approval rejected; target lock enforced<br>Bukti: production-gate negative tests |
| HEP-062 | Rollback/migration/backup rehearsal<br>operations | HEP-043, HEP-057, HEP-059, HEP-060 | Code vs DB restore differentiated; irreversible migration explicitly blocked without recovery<br>Bukti: rollback and restore rehearsal |
| HEP-063 | VPS/TrueNAS read-only then bounded action<br>operations | HEP-003, HEP-020, HEP-021, HEP-039, HEP-058 | Registered target/service, evidence before-after, max action/cooldown; no expanded NAS/storage scope<br>Bukti: observer and bounded-action tests |
| HEP-064 | Production readiness decision<br>reviewer | HEP-054, HEP-056, HEP-060, HEP-061, HEP-062, HEP-063 | All gates/evidence mapped; production still requires Commander execution scope<br>Bukti: readiness matrix and unresolved list |

## P8 — Acceptance dan canary

| ID | TODO / owner | Depends | Acceptance / evidence |
| --- | --- | --- | --- |
| HEP-065 | Metrics, audit and actionable alerts<br>operations | HEP-029, HEP-039, HEP-043, HEP-049, HEP-059 | Sanitized usage/lease/evidence/receipt/stale metrics, no secrets/prompts in alerts<br>Bukti: observability and redaction tests |
| HEP-066 | Scheduler WITA and single dispatcher proof<br>operations | HEP-002, HEP-022, HEP-031, HEP-065 | Timezone explicit, missed job policy/idempotency, one board dispatcher, no UI cron runner<br>Bukti: schedule/restart tests |
| HEP-067 | Emergency stop/revoke and incident runbook<br>security | HEP-021, HEP-039, HEP-058, HEP-065, HEP-066 | Global/project/profile/connector stop tested; resume reconcile; no self-unlock by Oracle<br>Bukti: incident drill results |
| HEP-068 | Pinned update/canary/rollback skill lifecycle<br>skills | HEP-019, HEP-023, HEP-056, HEP-067 | No production floating update; new bundle license/scan/eval, rollback maintained<br>Bukti: skill upgrade scorecard |
| HEP-069 | 100+ catalogue scaling/resource eval<br>registry | HEP-016, HEP-022, HEP-056, HEP-065 | Profile 101+ works with bounded metadata/context/concurrency; no 100 process requirement<br>Bukti: scaling/cost report |
| HEP-070 | Final end-to-end policy/chaos regression<br>reviewer | HEP-032, HEP-040, HEP-049, HEP-054, HEP-064, HEP-067, HEP-068, HEP-069 | Contract, replay, injection, cancellation and permission tests zero critical bypass<br>Bukti: final gate report |
| HEP-071 | Controlled cutover to Hermes ownership<br>integration | HEP-013, HEP-014, HEP-043, HEP-064, HEP-066, HEP-070 | Old operational engine disabled; reversible flag/migration; no automatic replay<br>Bukti: cutover/rollback receipts |
| HEP-072 | Acceptance and next backlog<br>commander-review | HEP-065, HEP-069, HEP-070, HEP-071, HEP-080 | Commander can trace request→decision→job→run→evidence→release; gaps documented, not hidden<br>Bukti: acceptance record + versioned backlog |
| HEP-080 | Acceptance tujuh skill aktif dan token benchmark<br>reviewer | HEP-075, HEP-077, HEP-078, HEP-079, HEP-056 | Each installed/load/canary receipt exists; routing scope/minimal bodies enforced; unsupported=blocked or explicit gap; rollback exercised<br>Bukti: per-profile skill audit + routing/token scorecard + rollback receipt |

