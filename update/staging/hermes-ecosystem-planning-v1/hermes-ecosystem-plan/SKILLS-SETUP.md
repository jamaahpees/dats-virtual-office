# Repository skill eksternal dan setup selektif Hermes

## 1. Pilihan utama

Kurasi ini berbasis sumber maintainer, kegunaan untuk job, kompatibilitas dan popularitas; bukan rating keamanan atau benchmark kualitas yang sudah dijalankan. Snapshot jumlah GitHub stars dari halaman yang dibaca pada 13 Oktober 2026 bersifat perkiraan dan dapat berubah. Detail `mattpocock/skills` diprioritaskan sesuai permintaan Commander.

| Repo | Popularitas yang terbaca | Pilihan/fungsi | Posisi |
| --- | ---: | --- | --- |
| mattpocock/skills | sekitar 289k | grilling, grill-with-docs, to-spec, to-tickets; tdd/code review untuk coding | Utama: Oracle telaah/sintesis/spec/ticket |
| obra/superpowers | sekitar 298k | systematic-debugging, verification-before-completion | Pendukung worker; plugin memiliki petunjuk Hermes, bukan alasan load semua workflow |
| googleworkspace/cli | sekitar 31k | gws-shared, gws-drive; Docs/Sheets bila job perlu | Tool/data connector; repo menyatakan bukan produk Google yang didukung resmi |
| trailofbits/skills | sekitar 7k pada hasil lookup | differential-review, insecure-defaults, property-based-testing | Reviewer security pada scope yang relevan; audit path/dependencies dahulu |
| vercel-labs/agent-skills | sekitar 32k | react-best-practices | Hanya app yang memang React/Next; tidak dimuat untuk job backend/backtest |
| anthropics/skills | sekitar 181k | webapp-testing, mcp-builder; dokumen bila diperlukan | Opsional; lisensi diperiksa per skill, document skills source-available |

MIT pada Matt/Obra, Apache-2.0 pada gws, CC-BY-SA-4.0 pada Trail of Bits tercantum di repositori yang diperiksa. Vercel README menyebut MIT. Jangan menganggap semua skill Anthropic berlisensi Apache; per-skill license dan third-party notices dicatat sebelum distribusi/adaptasi. Paket ini hanya berisi manifest/panduan, tidak menyalin bundle skill pihak ketiga.

## 2. Matt Pocock: pemetaan utama

Path berdasarkan repo yang dibaca; commit pin masih harus diselesaikan sebelum install.

| Tahap Hermes | Skill upstream | Adaptasi yang diperlukan |
| --- | --- | --- |
| Telaah keputusan | skills/productivity/grilling | Fakta dijawab Oracle dari evidence; keputusan/izin penting tetap dari Commander |
| Dokumentasi domain | skills/engineering/grill-with-docs + domain-modeling | GLOSSARY/ADR sebagai artifact/job-scoped docs berversi; bukan menimpa global tanpa review |
| Sintesis | skills/engineering/to-spec | Spec lokal/registry Hermes; publishing tracker eksternal tidak otomatis |
| TODO/DAG | skills/engineering/to-tickets | Ticket IDs, blocking edges dan acceptance dipetakan ke queue native Hermes |
| Implementasi kode | skills/engineering/tdd | Worker sandbox, regresi penting dan trusted test harness |
| Review | code-review dari kategori engineering | Reviewer terpisah, diff+spec refs; audit body dan dependencies pada pinned revision |

`grill-with-docs` mengacu pada grilling dan domain-modeling; pemasangan wrapper saja tidak cukup. Upstream memisahkan user-invoked wrappers dan model-invoked primitives. Adapter Hermes harus memetakan invocation semantics serta tool bernama Skill/subagent/issue tracker; tidak menganggap Claude/Codex slash command native ada di Hermes.

Default issue tracker dalam adaptasi: native Hermes board + docs/artifacts lokal. Doc location/version mengikuti project manifest. Jangan menjalankan setup wizard yang membuat/mempublikasikan GitHub issue/PR tanpa connector authority. Pilih satu workflow TDD/review utama; jangan menggandakan Matt dan Obra untuk setiap job.

## 3. Urutan setup yang harus diimplementasikan

1. Capability probe `hermes ... --help`, skill inspector/audit dan native loading API pada versi terpasang. Catat unsupported flags; jangan mengarang command `--rev`.
2. Resolve exact repo commit/release dan skill paths dari maintainer URL. Manifest menyimpan commit, content hash, dependency closure, license, scan result dan evaluator version. `main` hanya untuk discovery, bukan release aktif.
3. Download ke quarantine tanpa secret/env production dan tanpa menjalankan install/postinstall scripts. Periksa path traversal, symlink, remote includes, dependency pointers dan executable files.
4. Inspect bundle lengkap; API keys/env yang diminta skill tidak diteruskan otomatis dari host. Audit licenses, telemetry/network, mutation tools dan harness-specific assumptions.
5. Buat adaptation diff yang jelas bila diperlukan. Pertahankan provenance dan license. Karena endpoint installer URL hanya mengambil referenced support paths tertentu, cross-skill dependencies dipaketkan/diregistrasikan secara eksplisit.
6. Jalankan offline contract/eval per role: apakah memilih skill tepat, tool mapping benar, output mengikuti schema dan tidak melewati policy. Kandidat yang belum kompatibel tidak diberi status ready.
7. Promote verified bundle ke skill mirror read-only. Install selected subset ke profile atau daftar external dirs yang dibatasi; tidak menginstal ratusan skill ke semua profile.
8. Audit install pada Hermes, simpan lock, start sesi baru bila perlu. Updates digated canary+eval; rollback ke bundle/digest sebelumnya. Tidak auto-update main di production.

## 4. Contoh command native, untuk verifikasi/setup nanti

Command di bawah **belum dijalankan pada CT105**. Contoh pemakaian URL SHA mengikuti pola install URL yang didokumentasikan. Ganti `<VERIFIED_SHA>` setelah resolve; jangan menjalankan placeholder.

```bash
hermes skills --help
hermes skills inspect https://raw.githubusercontent.com/mattpocock/skills/<VERIFIED_SHA>/skills/productivity/grilling/SKILL.md
hermes skills install https://raw.githubusercontent.com/mattpocock/skills/<VERIFIED_SHA>/skills/productivity/grilling/SKILL.md
hermes skills audit
```

Jika profile selection/flags didukung versi terpasang, lakukan operasi pada profile yang tepat melalui CLI global/profile route yang terdokumentasi. Instal dependency closure, bukan hanya wrapper. Jangan memakai --force sebagai default untuk melewati scanner.

Obra README juga memberikan `hermes plugins install obra/superpowers --enable`; ini contoh upstream dengan floating source. Untuk deployment terkontrol, resolve/review pinned bundle dahulu dan cek installer/plugin pin/local-path support. Hanya coding worker yang memerlukan workflow tersebut; Oracle tidak otomatis memakai bootstrap coding seluruh plugin.

GWS memerlukan binary/CLI dan OAuth terkonfigurasi selain SKILL.md. Native Hermes dapat memuat skill formatnya, tetapi auth/action enforcement tetap pada connector. Jangan menyalin token dari CLI pengguna ke semua profile worker.

## 5. Hemat token namun tetap kuat

- Profile-specific catalogue ringkas: nama/description/tags/tool requirement; body hanya saat trigger relevan.
- Scope filter deterministik dahulu, ranking metadata sesudahnya. Oracle melihat maksimal delapan kandidat dan biasanya memuat satu sampai tiga skill body.
- Read-on-demand reference yang relevan. Core safety/acceptance tidak dipotong hanya untuk mengejar penghematan.
- Scripts deterministik menangani hash, validation, backtest metrics, tests dan extraction; model menerima bounded summary + artifact refs.
- Reuse manifest/source hash and glossary/ADR summaries; sumber tetap dapat dibuka jika ada konflik. Jangan mengandalkan ringkasan stale.
- Prompt prefix stabil/prompt caching sesuai provider; cache tidak menggandakan all-repo/all-profile context.
- Satu workflow utama per job; tidak ada fan-out karena skill menyuruh paralel jika budget/tool policy tidak mengizinkan.
- Skill update tidak meningkatkan permission. Passthrough ENV, child tool access, network dan allowed actions tetap dibatasi OS/executor.

## 6. Evaluasi repository sebelum promotion

Bandingkan baseline tanpa skill, skill bawaan saja, dan curated external skill pada golden jobs yang sama. Catat provider/model revision, input/output/reasoning/cached tokens, cost, latency, unnecessary reads/questions, acceptance rate dan policy violations. Target awal: quality tidak turun, critical bypass nol; penghematan aktual dilaporkan dari benchmark, tidak dijanjikan persentase tanpa pengukuran.

Jarang dipakai → tetap tersedia dalam registry, tidak diinject tiap session. Skill yang membutuhkan tools/media/network yang belum ada berstatus unsupported, bukan 'powerful' hanya karena banyak stars.

## 7. Tujuh pilihan tambahan Commander

Pemetaan lengkap ada di SEVEN-SKILLS-HERMES.md; metadata pada examples/seven-skills-routing-proposal.json. Status semua mapped_not_installed, install_ready=false. Pilihan: grill-me, improve-codebase-architecture, frontend-design, performance, security-review, web-design-guidelines, accessibility. Kelima repo sumber dipin bersama dependencies dan remote guideline snapshot; jangan install seluruh repo demi satu skill.

Prioritas Oracle/architect bersifat on-demand sesuai intent. Frontend worker hanya author; UI/performance/a11y/security reviews adalah jobs/role berbeda. Safeguard ledger tetap terpisah dari high-confidence vulnerability findings. Semua dependency bodies masuk budget tiga per step dan total job.
