# Tujuh skill untuk ekosistem Hermes — penerapan pada planning v1.1

## Status yang dapat dibuktikan

**Mapped, belum installed/active.** Paket ini memperbarui katalog, routing proposal, dependency checklist, gate dan TODO. Tidak ada akses ke instance/source Hermes terpasang, sehingga tidak ada installation/load/canary receipt. Tidak mengisi `enabled=true` atau menyebut skill sudah aktif. Validasi routing hanya memeriksa konsistensi proposal statis.

Daftar Commander memakai judul bab video James NoCode. Sumber video persis belum dikonfirmasi; Sentry adalah alternatif yang Commander pilih. skills.sh digunakan untuk discovery. Source of truth install adalah repo maintainer dengan exact commit dan bundle hash, bukan jumlah stars atau judul video.

## Pemetaan ke perintah dan role

| Skill | Hermes role dan pemicu | Keluaran wajib | Tidak dimuat untuk |
| --- | --- | --- | --- |
| Grill Me | CEO/Oracle: kebutuhan, rencana, keputusan sebelum coding | Question ledger + evidence + unknowns + input sintesis | Heartbeat, status job sederhana |
| Improve Codebase Architecture | Architect: telaah struktur/refactor yang masuk scope | Hotspot paths, alternatives, seams/tests, konflik ADR, rekomendasi | Seluruh repo tanpa alasan perubahan |
| Frontend Design | Frontend worker: membangun/merombak UI | Intent desain, diff UI, screenshot/state coverage | Backend, VPS, trading/backtest |
| Performance | Performance reviewer: perubahan web atau keluhan lambat | Trace repeatable, baseline/candidate, kondisi tes, regresi | Jaminan kecepatan Hermes inference/token |
| Security Review | Reviewer independen: auth/API/secrets/worker/permission/data-flow | Finding dengan input penyerang dan bukti; needs-verification; coverage gaps | Sertifikasi aman atau approval deploy |
| Web Design Guidelines | UI reviewer: audit interface/menu/chat/forms | Temuan scoped file/line + versi aturan | Penentu arsitektur Hermes atau keamanan OS |
| Accessibility | Accessibility reviewer: UI dan alur interaksi | Audit rendered + keyboard/focus/motion/manual limits | Klaim WCAG dari skor Lighthouse saja |

Perintah Commander → Oracle memilih job → worker melakukan scoped work → review terpisah → acceptance. Ketujuh skill tidak menjadi tujuh agent baru secara otomatis. Role memakai profile dinamis yang sesuai; author dan reviewer wajib berbeda. Direct chat tetap boleh, semua effects mengikuti policy yang sama.

## 1. Grill Me: primitive bukan approval bot

Source `skills/productivity/grill-me/SKILL.md` adalah wrapper user-invoked (`disable-model-invocation: true`) yang memanggil `grilling`. Wrapper tanpa primitive tidak lengkap. Pada Hermes, invocation eksplisit Commander memakai wrapper; alur otomatis Oracle memakai primitive melalui mapping terdokumentasi. Jangan menghapus metadata upstream lalu menganggap behavioral adaptation native.

Oracle menjawab fakta dari source/jawaban Commander/evidence terverifikasi, merekam provenance dan confidence, menandai asumsi, serta meminta hanya keputusan yang belum bisa diselesaikan. Auto-answer bukan menirukan persetujuan manusia. Sintesis dan pemecahan ticket tetap memakai to-spec/to-tickets yang sudah direncanakan; output review tidak menggantikan JobSpec.

## 2. Architecture: telaah sebelum refactor

Source memanggil codebase-design, grilling dan domain-modeling, serta support file HTML-REPORT.md. Recursive dependency closure harus diperiksa pada exact commit; daftar ini direct dependencies yang teramati, belum full closure. ADR/GLOSSARY dibaca dengan project ACL. Review dimulai dari scope/hotspots; proposal tidak otomatis menjalankan refactor, menulis ADR, membuka desktop browser atau mempublikasikan laporan.

Upstream meminta subagent dan report memakai CDN. Adapter headless Hermes menyimpan artifact terisolasi; report escaped/sanitized, tidak memuat source secrets, diagram tidak mengeksekusi code. Gunakan local approved renderer/resources dengan digest bila laporan harus offline. Spawn/parallel hanya jika dispatcher, tool policy dan budget mengizinkan. Report-only tersedia sebelum keputusan kandidat; kandidat yang dipilih dapat berasal dari Commander yang sudah eksplisit, bukan persetujuan buatan Oracle.

Empat body wrapper/dependency tidak dimuat sekaligus melewati limit tiga. Fase analysis membaca architecture + codebase-design; fase keputusan berikutnya grilling + domain-modeling saat diperlukan. Counter mencakup dependency body dan total budget lintasfase; reset fase bukan reset budget.

## 3. Frontend Design: intent pengguna mengikat

Skill upstream membantu arah visual. Adaptasi harus menghormati produk DATS: tampilan base fullscreen, menu atas sederhana, komunikasi utama CEO, employee chat tetap ada, offline/live jelas. Pekerjaan ini tidak membuat model 3D. Terapan UI mengikuti design system project; tidak memaksakan hero landing page, font/CDN baru atau animasi berlebihan untuk dashboard operasional. Aset, screenshot, typography dan palette dicatat sebagai artifact scope UI.

State wajib: loading, empty, offline/stale, error/retry, streaming, queued, blocked, review, accepted, cancelled/uncertain. Controls tidak memberi false-success; kirim pesan dan keputusan approval berbeda. Kualitas visual tidak boleh menyembunyikan ketidakpastian job. Rules ini adaptasi proyek, bukan klaim isi upstream.

## 4. Performance: ukur web, pisahkan engine

Skill ini untuk web quality. Ukur reproducible lab baseline/candidate dengan browser/version, device/network, build digest dan warm/cold cache yang sama; repeat runs dan catat distribusi. Field data dan lab tidak disamakan. Tool Chrome DevTools/Lighthouse hanya dipakai jika capability tersedia; fallback yang didukung tercatat. Tidak meng-install tool/binary sembarang dari isi skill.

Untuk Hermes: metrik queue wait, model latency, tool latency, token/cost, backend p95 dan resource worker dibuat terpisah dari Core Web Vitals. UI: reconnect/event burst, bounded logs/chat, hidden-tab work dan input responsiveness; trace menuntun fix. Lazy-load/code splitting sesuai stack nyata, bukan memaksa React pada UI buildless. Target/release threshold disepakati dari baseline; klaim persen penghematan butuh benchmark.

## 5. Security Review: finding dan safeguard berbeda

Source Sentry menekankan high-confidence exploitable findings, konteks data-flow, dan needs-verification. Terapkan pada diff/scope job; pembacaan konteks pendukung dibatasi repo/project/lease/budget. Direct references mencakup references/, languages/ dan infrastructure/ yang dipilih sesuai stack; support-file closure belum ditentukan sampai pin.

Hasil `no high-confidence findings` bukan `safe`. Maintain ledger safeguard terpisah: missing sandbox/approval enforcement/untested API isolation tetap gagal gate meskipun tidak masuk format finding upstream. Uncertainty dan unsupported coverage tidak diubah menjadi pass. Map allowed-tools Read/Grep/Glob/Bash/Task ke actual Hermes tools: metadata tidak memberikan shell/task authority. Tidak melakukan pentest target eksternal, membongkar credentials, atau memberi deploy approval hanya karena skill security dipilih.

Gateway/worker quality gates: actor spoofing, cross-profile/project access, CSRF/origin, tool injection, SOUL escalation, secret leakage, SSRF, arbitrary command, lease revoke, uncertain replay dan malicious test evidence. Reviewer adalah job read-only terpisah; reproduksi dilakukan pada fixture/sandbox yang scope-nya sah.

## 6. Web Design Guidelines: pin sumber turunan

Source Vercel meminta fetch aturan terbaru dari `vercel-labs/web-interface-guidelines/main/command.md`. Ini mutable remote include. Proposal Hermes mengubahnya menjadi snapshot review: fetch/review pada setup/update lane, exact commit + content hash + license + source URL tercatat. Worker review membaca snapshot terverifikasi; tidak mengganti instruksi saat job berlangsung. Adaptation diff wajib karena upstream behavior berbeda.

Freshness batas usulan diatur per project; snapshot kedaluwarsa menghasilkan update/coverage-gap, bukan fetch otomatis dari host arbitrary. Temuan file:line upstream diperkaya artifact source digest, rule_id, severity/confidence, evidence dan remediation. Gabungkan duplikasi dengan accessibility berdasarkan lokasi/rule; findings asli tetap punya provenance, rule tidak hilang.

## 7. Accessibility: UI kantor dapat dipakai tanpa canvas

Lakukan audit rendered DOM/accessibility tree dan interaksi keyboard bila browser/tool tersedia. Check-only source belum membuktikan interaksi. Fokus: names/roles/states, menu/chat/forms/approval dialogs, logical focus, return-focus, tidak trapping, contrast, zoom, error announcements, reduced-motion dan status yang tidak bergantung warna.

DATS base/canvas harus punya alternatif DOM untuk daftar agent/job/status/aksi utama dan chat CEO. Canvas statis tidak menjadi satu-satunya akses. Streaming chat/event tidak membanjiri aria-live; announcement dibatasi dan user focus tidak diambil. Fullscreen/menu atas tetap bisa dioperasikan keyboard. Motion/performance presets berbeda dari accessibility preferences.

Lighthouse/axe otomatis ditambah manual keyboard/screen reader sesuai capability; missing manual coverage dicatat unresolved. Skor 100 tidak menjadi WCAG-conformance statement. Gate ditentukan issue/flow acceptance dan documented exceptions, bukan angka score saja.

## Routing dan hemat token

`examples/seven-skills-routing-proposal.json` adalah metadata dan aturan calon routing; **runtime_enabled=false**. Controller/Oracle memilih role dari kebutuhan dan actual changed paths, dengan trusted scope/target/policy, bukan model tag saja. Native queue Hermes tetap authority. Test cases menguji selection proposal, bukan selector production.

Load metadata terlebih dahulu, kemudian satu sampai tiga body per step; references on-demand. Body dependency ikut limit dan budget. UI job dibagi author → UI/a11y/performance review sesuai scope; keamanan wajib untuk sensitive paths. Tidak semua tujuh skill dimuat pada setiap chat/job. Backend/backtest tanpa UI tidak mendapat web design/a11y bodies.

Jika external skill unavailable: native workflow boleh berjalan hanya dengan coverage gap eksplisit dan gate project terpenuhi; critical review yang wajib belum tersedia berarti blocked. Tidak mengklaim fallback melakukan audit yang sama. Update tidak menambah permission atau meningkatkan concurrency.

## Runbook penerapan ke Hermes nyata

1. Audit actual source/version/CLI/profile homes/loader/inspector/audit (HEP-001/002). Catat flags supported; `disable-model-invocation`/allowed-tools harus dipetakan sesuai loader nyata.
2. Resolve exact commits kelima repo; resolve remote guideline repo keenam; periksa semua dependency/support files, licenses/notices. URL main di dokumen hanya discovery.
3. Quarantine, inspect, scan, adaptation diff, offline contracts/evals; scripts tidak berjalan otomatis dan host secrets tidak diteruskan. HEP-073/074.
4. Stage ke mirror/read-only, install subset per profile memakai native commands versi aktual. Tidak menjalankan installer generik untuk semua skill. HEP-023.
5. Fresh-session skill listing/load evidence pada masing-masing profile, inventory paths/names/digests dan runtime audit receipts. Tidak cukup exit code installer.
6. Canary per flow + injection/privacy fixtures + reviewer independence + rollback previous bundle. HEP-075..080.
7. Ubah status hanya setelah receipt: mapped → install_ready → installed → active_verified. Enabled production mengikuti policy/release gate terpisah. Skill install tidak memberi izin tindakan lain.

Paket tidak menyertakan bundle upstream atau skill baru; provenance/adaptations masih design, bukan skill yang sudah diciptakan atau terpasang. CODEX-HANDOFF menyediakan prompt implementasi setelah target Hermes tersedia.
