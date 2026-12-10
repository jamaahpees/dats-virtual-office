# Read-skill strategy dan powerful Oracle

## Loading policy

1. **Metadata**: scope/project/capability filter deterministik. Jangan memasukkan 100 SOUL atau seluruh skill body dalam root prompt. Katalog kandidat kecil berisi id, role, description dan capability/policy refs.
2. **Core**: load skill body yang terpilih lengkap untuk decision procedure/verification. Batas satu sampai tiga body per job adalah usulan normal, bukan alasan memotong safeguard penting.
3. **References**: baca resource yang ditunjuk hanya ketika branch keputusan membutuhkannya. Baca source section/function/diff dengan related dependencies; jangan menganggap satu potongan source sebagai gambaran seluruh program.
4. **Scripts**: validation, hash, metrics, extraction, tests dan summarization mekanis deterministic. Output cap berisi fact/receipt/ref, bukan seluruh stdout berulang.
5. **Reuse**: cache normalized manifest/index/glossary/ADR/evidence summary dengan project/source/profile/skill/model revisions dan classification. Invalidasi setelah scope/source change; linked originals tetap tersedia untuk dispute.

Hermes sudah mempunyai discovery/progressive-loading. Target optimasi adalah seleksi/pinning/per-profile scope, bukan membuat loader/planner baru di frontend. Bila versi native tidak mempunyai catalogue filter, provision selected subset per profile dan lakukan ranking pada registry extension; jangan mengarang config key native.

## Oracle call placement

| Tahap | Model? | Output |
| --- | --- | --- |
| Parse metadata/known manifest/schema | Umumnya tidak | Typed fields, validation errors |
| Goal ambiguity, architecture, contradiction, trade-off | Oracle | Decision summary, question frontier |
| Grounded critique dan synthesis | Oracle bila perlu | Settled decisions, spec, DAG |
| Code/research bounded scope | Worker tier yang cocok | Patch/findings refs |
| Test/backtest metric/effect receipt | Deterministic tools | Fresh evidence/artifact |
| Independent quality/security review | Reviewer tier yang sesuai | Accept/rework/block reasons |
| Heartbeat/progress/reconnect | Tidak | Status/event projection |

Powerful Oracle bukan loop reasoning panjang tanpa batas: ia dipakai pada keputusan bernilai tinggi dengan context tepat, evidence cukup dan acceptance jelas. Provider thinking/reasoning controls hanya digunakan bila capability teruji. Tidak menyimpan hidden chain-of-thought sebagai audit; simpan conclusions, sources, uncertainty dan decision summary.

## Budget lease contoh

Job 50.000 normalized tokens: Oracle 8k + worker A 15k + worker B 15k + reviewer 6k + reserve 6k. Control plane mengalokasikan sebelum spawn; reserve bukan izin semua child menaikkan limit. Tiga worker boleh hanya jika aggregate allocation masih valid dan host/quotas mendukung. Ceiling 12 model calls dan 60 tool calls termasuk semua descendant/retry/reviewer. Safe retries maksimal dua; mutant remote tidak ikut aturan retry otomatis ini.

Cached tokens dan reasoning meter punya overlap berbeda antarprovider. Normalisasi visible-output/reasoning/cached input dan billing berdasarkan usage/rate card yang terverifikasi. Rate-card missing menghasilkan unknown cost; reserve conservative max atau block call, bukan zero-cost. Input privacy/redaction tetap berlaku untuk cached prefix.

## Evals

Bandingkan baseline/builtin/curated skill pada frozen golden jobs: grounded answers, acceptance completeness, quality, critical-policy bypass, input/output/reasoning/cached tokens, billed cost, tool calls, repeat reads, unnecessary questions, latency dan context exhaustion. Tidak menjanjikan 50%/80% hemat token tanpa hasil benchmark. Target quality non-regression dan zero critical bypass mendahului target biaya.

## Handoff context kecil

Worker menerima intent, target manifest, immutable spec digest, exact scope/params, selected skill lock, evidence refs/snippets, acceptance, forbidden actions, budget lease dan output contract. Bukan seluruh percakapan semua agent. Reviewer menerima original spec + diff/evidence, bukan cerita keberhasilan author sebagai satu-satunya sumber. Context dari Drive/repo tetap data tidak tepercaya.
