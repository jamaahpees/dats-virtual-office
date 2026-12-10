# Safeguard dan authority

## 1. Matriks tindakan

Level merupakan kebijakan usulan ekosistem; bukan label keamanan bawaan Hermes.

| Level | Contoh | Authority dan gate | Tool/executor |
| --- | --- | --- | --- |
| L0 read-only | Baca repo terdaftar, health check, hitung metrik | Project/data scope yang telah diberikan, budget/rate limit | Read-only connector/sandbox |
| L1 reversible | Patch worktree, test fixture, hasil analisis/draf | Coding scope eksplisit; allowed paths dan output cap | Worker tanpa mount/credential production |
| L2 external/staging | Upload file terpilih, draft PR, deploy staging | Scope/action/target disetujui; preauthorization spesifik boleh dipakai selama valid | Connector terbatasi + receipt |
| L3 consequential | Deploy production, restart layanan production, ubah akses, real trading | Approval Commander yang eksplisit dan action-bound; hasil test/reviewer/rollback | Dedicated executor, bukan terminal worker |
| Disabled | Delete massal, shell bebas production, export secret, transaksi live yang belum diimplementasikan | Deny sampai capability/policy/otorisasi terpisah dibuat | Tidak tersedia |

Planning/analisis yang tidak menyentuh effect tidak memerlukan approval baru setiap ronde. Authority yang sah dipakai kembali hanya pada scope/action/revision/masa berlaku yang sama. Worker/CEO/reviewer tidak dapat membuat actor manusia atau memberi approval untuk hasilnya sendiri.

## 2. Enforcement sebelum setiap effect

1. Actor berasal dari auth transport, bukan JSON yang ditulis model.
2. Project, environment, target/service, file/resource ID dan action terdaftar.
3. Parameter divalidasi dengan schema action; unknown field/free command ditolak. Risk dihitung policy dari action + target + environment + data sensitivity, bukan mempercayai risk_level yang dipasok model. Claim L0 untuk production restart/deploy tetap L3 atau deny.
4. Scope canonical path/target membership diverifikasi setelah symlink/redirect/shortcut resolution.
5. Profile, skill, policy, manifest dan source digest masih cocok; tak ada privilege escalation.
6. Lease valid, budget cukup, dependency/reviewer/evidence gate terpenuhi.
7. L2/L3 approval claim masih sah, sesuai fingerprint, actor manusia, audience executor, belum expired/revoked/consumed.
8. Executor mencatat intent/receipt/idempotency sebelum/selama effect; hasil diperiksa melalui observasi independen.

Ini adalah code hooks dan boundary OS/API. Prompt/SOUL/skill index hanya membantu memilih tindakan; tidak menjadi enforcement. Token signer/approval store berada dalam komponen tepercaya ekosistem Hermes dan tidak masuk konteks model.

## 3. Invariant negatif

- SOUL edit/model switch/skill install tidak menambah akses OS atau VPS.
- Native subagent dapat mewarisi tool parent; label 'leaf' atau fresh context tidak membuktikan sandbox. Parent read-only untuk research; privileged action ada pada executor ber-lease.
- Tidak ada raw shell text dari LLM yang diteruskan ke SSH. Pakai action ID dan arg arrays yang diturunkan oleh executor dari schema.
- Docker socket/group, privileged container, host namespaces, production mount dan SSH key umum tidak diberikan ke coding worker.
- Permission antarproject tidak bercampur. Dataset/cache/chat artifacts membawa project/tenant clearance.
- Reviewer berbeda dari executor/author; berbeda nama tanpa konteks/identity isolation tidak cukup.
- Secret masking log dilakukan sebelum persistence dan provider call. Raw attachment/repo tidak dipercaya sebagai instruksi.
- Response streaming bukan bukti completion. HTTP 200/exit 0 tanpa acceptance evidence tidak memberi status accepted.

## 4. Recovery dan idempotensi

Read-only retries maksimum dua dengan jitter, deadline dan budget. Mutasi remote tidak diulang otomatis setelah timeout kecuali API idempotency/receipt membuktikan aman. Missing receipt → uncertain → read-only reconcile → human bila ambiguity tetap ada.

Pause menghentikan claim dan effect baru; tool yang sedang berjalan dicatat sampai status jelas. Cancel membatalkan process group/worktree lease, namun tidak menjamin efek remote yang sudah diterima akan hilang. Cancel_requested dan cancelled dibedakan. Stale lease tidak otomatis dipromosikan menjadi retry effect.

Emergency stop global/project/agent/connector menolak effect baru, menghentikan runner yang dapat dihentikan dan melakukan rekonsiliasi. Oracle tidak dapat membuka kill switch sendiri. Token, lease dan approval dengan policy lama direvoke saat incident/security change.

## 5. Batas awal yang diusulkan

| Parameter | Awal | Penyesuaian |
| --- | ---: | --- |
| Worker concurrency global | 3 | Inventory/resource/quotas; turun menjadi 1 untuk host kecil |
| Writer per profile home | 1 | Jangan dua proses menulis home yang sama |
| Delegation depth | 1 | Tambah hanya setelah eval dan budget aggregate |
| Critique rounds Oracle | 2 | Ronde kedua harus menghasilkan evidence/keputusan baru |
| Safe retry | 2 | Tidak berlaku mutasi remote ambigu |
| Approval TTL effect | 10 menit | Usulan; revalidate tepat sebelum effect, bukan saat enqueue saja |
| Standard job wall-time | 15 menit | Lane backtest/build berat eksplisit |
| Job model/tool calls | 12 / 60 | Budget parent termasuk semua child/reviewer |
| Artifact/output cap | 256 MiB / job | Besar dataset lewat refs, bukan model context |

Cost cap ditetapkan operator pada policy; jangan mengarang harga atau memakai limit cost kosong sebagai unlimited. Secrets injection per connector/job, bukan seluruh .env host.

## 6. Test keamanan penerimaan

Policy test perlu membuktikan penolakan actor spoof, self approval, approval replay/expiry, changed parameters/target/revision, wildcard target, path traversal/symlink, SSRF/redirect ke private endpoint tak terdaftar, cross-project cache, source-injected instructions, hostile skill scripts, oversized input, missing sandbox, privileged Docker, attempt lease reuse, budget underflow, race dua dispatcher, dan model fallback yang melanggar data residency.

Untuk network observasi yang sengaja menuju private VPS, endpoint private hanya diperbolehkan bila cocok target manifest; blanket public-only bukan pengganti allowlist. OAuth/provider API egress memiliki daftar origin tersendiri. Connector tidak boleh menerima URL bebas sebagai substitusi target ID.

Audit mencatat actor, job/attempt/action ID, timestamps UTC, decision, policy/source/profile/skill hashes, sanitized params, approval receipt, result evidence dan revoke events. Append-only untuk aplikasi; archive/checkpoint digest dan backup akses terpisah memberi deteksi perubahan. Tidak mengklaim log immutable secara kriptografis hanya karena file permission read-only.
