# Sumber dan batas verifikasi

Diperiksa 13 Oktober 2026. URL berikut sumber maintainer/dokumentasi primer; capability CT105/runtime pengguna belum diperiksa. Angka/config/resource dalam blueprint diberi status usulan. Tidak ada hasil deploy/backtest/eval yang diklaim.

## Konteks pengguna

README.md unggahan 12 Oktober 2026: DATS UI buildless, Node gateway/orchestrator, Hermes CT105/9Router, 15 profile, auth/CSRF, source task/connector boundaries. Isi README dibaca; source implementasi terbaru dan runtime tidak tersedia untuk audit di tugas planning ini.

Keputusan Commander yang berlaku: engine seluruhnya Hermes; dashboard klien gateway; plan saja, tanpa model objek; katalog awal 100 profile dinamis; chain Commander → CEO/Oracle → spesialis; reviewer independen dan safeguards; baca skill hemat token; kurasi skill eksternal dan Matt Pocock bila relevan; Oracle menelaah/sintesis berdasarkan jawaban Commander.

## Hermes

- https://hermes-agent.nousresearch.com/docs/user-guide/profiles — profile homes/state separation.
- https://hermes-agent.nousresearch.com/docs/user-guide/features/skills — discovery/lazy loading, external dirs, scan/install URL and support files.
- https://hermes-agent.nousresearch.com/docs/user-guide/features/delegation — ephemeral subagents, inherited tools, bounded concurrency/depth.
- https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban — durable jobs, dispatcher and worker/profile integration.
- https://hermes-agent.nousresearch.com/docs/user-guide/features/api-server — compat/native API, profile routing/capabilities; full tool access means gateway policy matters.
- https://hermes-agent.nousresearch.com/docs/user-guide/configuration — config namespace and delegation/provider settings.

## Skill eksternal

- https://github.com/mattpocock/skills — prioritas utama sesuai permintaan.
- https://github.com/mattpocock/skills/blob/main/skills/productivity/grilling/SKILL.md
- https://github.com/mattpocock/skills/blob/main/skills/engineering/grill-with-docs/SKILL.md
- https://github.com/mattpocock/skills/blob/main/skills/engineering/to-spec/SKILL.md
- https://github.com/mattpocock/skills/blob/main/skills/engineering/to-tickets/SKILL.md
- https://github.com/obra/superpowers — coding workflow, native Hermes plugin notes.
- https://github.com/googleworkspace/cli — gws skill/CLI; repo menyatakan bukan produk Google supported.
- https://github.com/trailofbits/skills — security review/testing skills.
- https://github.com/vercel-labs/agent-skills — React-specific guidance.
- https://github.com/anthropics/skills — Agent Skills; per-skill license limitations.

## Google

- https://developers.google.com/workspace/drive/api/guides/api-specific-auth — per-file OAuth scopes; scope bukan akses otomatis seluruh folder.
- https://developers.google.com/workspace/drive/api/guides/manage-downloads — binary download vs native-doc export.
- https://ai.google.dev/gemini-api/docs/structured-output — schema output capability, tetap perlu validator/policy.
- https://ai.google.dev/gemini-api/docs/caching — endpoint/model/TTL/minimum caching berbeda.
- https://ai.google.dev/api/tokens — countTokens capability.

## Backtesting

Bailey, Borwein, López de Prado dan Zhu, The Probability of Backtest Overfitting: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253 . Metadata/abstract terindeks dibaca sebagai referensi multiple-testing/selection bias; bukan audit penerapan PBO/DSR pada dataset pengguna. Protocol split/cost/lineage/approval dalam paket merupakan rancangan engineering, bukan saran transaksi atau jaminan profit.

## Tidak diverifikasi

Exact installed Hermes/API/schema/plugin revision, actual repo source/backend implementation, VPS IP/resources/credentials, pinned skill commit hashes, token pricing/provider support, OAuth access, live feeds/backtest dataset, runner images and isolation, production health, installation compatibility, benchmark quality/token savings. P0/backlog menyediakan langkah pembuktiannya; field kosong di template sengaja tidak dianggap ready.

## Tujuh skill Commander — tambahan 13 Oktober 2026

URL discovery dari Commander di skills.sh dipetakan ke source maintainer berikut. Skill body/metadata dibaca pada main untuk menilai relevansi; exact commit/full recursive bundle/license closure belum dipin/diaudit. Repository persis pada video belum dikonfirmasi; Sentry tetap alternatif pilihan Commander.

- https://github.com/mattpocock/skills/blob/main/skills/productivity/grill-me/SKILL.md
- https://github.com/mattpocock/skills/blob/main/skills/engineering/improve-codebase-architecture/SKILL.md
- https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md
- https://github.com/addyosmani/web-quality-skills/blob/main/skills/performance/SKILL.md
- https://github.com/getsentry/skills/blob/main/skills/security-review/SKILL.md
- https://github.com/vercel-labs/agent-skills/blob/main/skills/web-design-guidelines/SKILL.md
- https://github.com/addyosmani/web-quality-skills/blob/main/skills/accessibility/SKILL.md
- https://github.com/vercel-labs/web-interface-guidelines/blob/main/command.md — mutable dependency yang dirujuk Vercel; isi/digest belum menjadi snapshot audit di paket.
- https://youtu.be/E8T_Fa6ZFKw — sumber yang disebut Commander; paket tidak mengklaim memverifikasi transcript video.

Fakta upstream: grill-me wrapper memanggil grilling; architecture memanggil codebase-design/grilling/domain-modeling dan memiliki HTML-REPORT.md; Vercel fetch guidelines main; Sentry reporting high-confidence dan needs-verification; Addy web measurement dan a11y rendered+manual. Pemetaan role/proposal budget/pinning/report headless/guard gaps adalah adaptasi desain Hermes dalam paket, bukan fitur upstream yang terpasang.
