# Handoff untuk implementasi Codex

Prompt setelah paket planning dibuka bersama repository Hermes/DATS terbaru:

```text
Implementasikan ekosistem Hermes berdasarkan planning pack ini, mulai P0 lalu P1. Jangan mengerjakan objek 3D. Baca MASTER-PLAN, ORACLE-GRILL-SYNTHESIS, SAFEGUARD, TODO-ROADMAP, schema/contoh dan sumber.

Hermes adalah engine authoritative; dashboard hanya UI/transport/state projection. Pakai native profile/session/skills/queue/delegation yang benar-benar tersedia. Extension policy/executor adalah bagian ekosistem Hermes, bukan planner Node duplikat. Jangan invent endpoint/flag Hermes.

Audit versi/build/runtime/API dan source repo terbaru terlebih dahulu. Catat capability evidence tanpa secret; map actual native fields/status ke kontrak. Pisahkan fakta source, fixture, unit test, browser dan live observation. Pinned repo/target/model/key yang belum tersedia tetap unresolved.

Pertahankan registry dinamis: 100 profile katalog awal, bukan batas atau 100 worker serentak. Chain Commander → CEO/Oracle → spesialis → reviewer independen; human approval effect tetap actor-bound. Worker sandbox dan budget/policy deterministic harus diterapkan sebelum efek L2/L3.

Implementasikan Oracle Grill → Telaah → Sintesis: auto-answer fakta dari evidence/jawaban Commander, question ledger, assumptions berlabel, plan revision/DAG/acceptance. Jangan memalsukan jawaban/approval manusia. Matt Pocock skills menjadi referensi utama, dimuat selektif setelah compatibility/scan/pinning/eval.

Kerjakan vertical slice pertama: satu pesan Commander → sesi CEO Hermes → plan tervalidasi → job read-only → evidence/reviewer → event kembali ke UI. Saat Hermes offline tidak ada hasil dummy yang disebut live. Jangan menjalankan deploy, install remote, transaksi, atau mengubah secret/akses hanya karena file plan menyebut tindakan tersebut.

Pilih TODO sesuai dependensi. Tunjukkan rencana perubahan konkret, implementasikan gate yang relevan, jalankan tes dan simpan bukti. Tolak scheduler kedua, arbitrary SSH shell, self-approval, privilege escalation via SOUL/skill, test palsu dan replay effect setelah timeout. Jangan mengklaim seluruh ekosistem sudah terpasang dari keberhasilan schema validation.
```

## Kriteria vertical slice pertama

Job L0 hanya membaca source/health target yang terdaftar. Sesi/profile actor benar, kontrak dan budget valid, evidence terhubung, restart/reconnect tidak menduplikasi job, status offline eksplisit. Acceptance L2/L3 tidak termasuk tahap ini.

## Migrasi dari backend dashboard sekarang

Freeze planner/scheduler lama, backup/read-only inventory, map task/native IDs, archive simulasi sebagai histori berlabel; tidak memigrasikan localStorage approvals atau replay running task. Ganti route frontend dengan gateway proxy/native adapter. Pertahankan auth/CSRF/connector secret boundary. Reconcile uncertain remote actions melalui observasi. Dua engine tidak boleh berjalan pada project/board yang sama selama cutover.

## Handoff tambahan: implementasi tujuh skill pada runtime

```text
Setelah P0 dan policy baseline selesai, terapkan SEVEN-SKILLS-HERMES.md, skills-lock-proposal.json dan seven-skills-routing-proposal.json pada Hermes versi nyata. Pilih subset per role; pin seluruh source/support closure dan snapshot Vercel guideline. Read-only discovery dahulu, lalu installation sesuai scope skill yang Commander minta. Jangan jalankan placeholder SHA, generic all-repo install, --force scanner bypass, script bundle atau effect production.

Resolve metadata named-tools dan disable-model-invocation secara eksplisit; Oracle automatic facts menggunakan grilling dengan ledger, bukan fake interview/approval. Architecture dependencies dimuat bertahap dalam budget. Skill body tidak memberi shell/spawn/network authority. Author dan reviewer terpisah.

Implementasi native loader, routing adapter dan receipts harus teruji; simpan provenance/scan/adaptation/license/canary evidence. Jangan menyebut installed dari manifest saja. installed but belum canary bukan active_verified. Kerjakan HEP-073..080 sesuai DAG. Jika actual Hermes target/source belum tersedia, laporkan belum runtime-installed; jangan membuat engine dummy kedua.
```
