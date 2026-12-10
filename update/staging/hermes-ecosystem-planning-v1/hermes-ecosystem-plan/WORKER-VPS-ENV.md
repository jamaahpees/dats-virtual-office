# Setup worker, app coding, VPS dan ENV

## 1. Pemisahan lokasi

| Zona | Isi | Boundary |
| --- | --- | --- |
| CT105/control plane | Hermes profiles/gateway/queue, extension policy, connector broker | Private listener, secure storage, tidak menerima shell production bebas |
| Worker pool | Runner coding/test/backtest | Rootless sandbox, project-scoped volumes, resource/time limits |
| Staging | App/environment penerimaan | Deploy hanya artifact terverifikasi; data nonproduction |
| Production/VPS/TrueNAS | Target operasi | Dedicated executor/action allowlist, approval, receipt/rollback |
| Dashboard gateway | Auth UI dan relay same-origin | Tidak menyimpan provider/SSH secret di browser |

CT105 dan listener dashboard 12801 berasal dari README pengguna; alamat IP, resource dan status host saat ini belum diverifikasi. Port Hermes API 8642 adalah default dokumentasi, bukan hasil probe host. Cloudflare Tunnel tetap menuju loopback; akses administrasi/worker melalui channel privat yang dikonfigurasi.

## 2. Inventory yang wajib sebelum setup

Rekam OS/architecture, CPU/RAM/disk tersedia, service user/UID/GID, Hermes revision dan fitur/API yang tersedia, provider credentials readiness tanpa menampilkan nilainya, profile list, board owner, data directories, runner support, project repo/ref, image digest, tool versions, target/host keys, quotas serta backup/restore proof.

Profiles persistent ber-home terpisah. Shared skill mirror dipasang read-only dengan owner tersendiri; permission filesystem penting karena external skill dirs bukan write-protection. Skill dan memory update memakai review/version policy. Shared knowledge via scoped artifact/index, bukan menyatukan semua profile home.

## 3. Lifecycle coding worker

1. Terima immutable job, resource lease, target project manifest dan expected source SHA.
2. Checkout/worktree terisolasi dari commit itu; pastikan path/bare repo aman, tidak menjalankan git hooks upstream yang tak ditinjau.
3. Buat workspace source/outputs/cache/tmp terpisah; ambil dependency yang terkunci melalui step provisioning yang diizinkan. Network off pada test setelah dependensi tersedia.
4. Mount hanya source/job input dan output path yang diperlukan. Tidak memasang .env production, host home, socket container daemon, key SSH atau runtime state/control DB.
5. Pilih image toolchain yang tersedia dan digest-pinned. Jangan docker pull image arbitrer dari string model.
6. Terapkan nonroot UID, no-new-privileges, read-only rootfs bila didukung, capability drop, seccomp, CPU/memory/pids/time/io/output cap. Validasi mekanisme CT/LXC/rootless runner nyata sebelum mengklaim isolation.
7. Worker membuat patch sesuai allowed paths. Acceptance command berasal dari manifest tepercaya; model boleh mengusulkan perubahan tests tetapi verifier tepercaya tetap independen.
8. Runner menjalankan command arrays tanpa shell interpolation. Tampilkan sanitized command/exit status, capture stdout/stderr capped, simpan evidence digest.
9. Reviewer menguji diff dan acceptance terhadap original spec. Test yang diubah agar selalu lulus tidak menjadi bukti sendiri; trusted harness/golden regressions harus dipertahankan.
10. Emit patch/artifact refs. Bersihkan workspace setelah retention; release merupakan job terpisah.

## 4. App manifest

Minimum: project ID, repo origin dan source revision, owner, language/runtime/tool versions, package lock refs, allowed files, forbidden paths, provisioning command allowlist, trusted test/build/smoke commands, required nonsecret env, secret refs untuk connector yang benar-benar perlu, artifact types, staging/production target refs, backup/migration/rollback plan.

PresKal/Store/Forex/Crypto memiliki manifest sendiri. Jangan menebak npm run build, Python environment atau Dockerfile hanya dari nama app. Baseline failing tests dicatat sebelum patch; known failure berbeda dari regression baru. Aplikasi terkunci pada manifest revision selama attempt berjalan.

## 5. ENV namespaces

| Namespace | Pemilik | Contoh |
| --- | --- | --- |
| API_SERVER_* | Hermes native, sesuai versi yang terpasang | enable/key/port/host |
| DATS_* yang ada | Gateway pengguna | host/port/public origins/data dir/auth |
| HEP_* | **Variabel desain extension ini, belum native Hermes** | job budget/ledger/worker/approval/skill pin/connector refs |
| GEMINI_API_KEY / OAuth credentials | Connector broker | Inject hanya ke proses adapter yang memerlukan |
| Per-app nonsecret env | Worker manifest | APP_ENV=test, TZ=Asia/Makassar, FEATURE_FLAGS fixture |

ENV example berisi nilai kosong/placeholder. Jangan memasukkan file example langsung ke service production tanpa compiler/validation. secret_ref di contoh adalah identifier, bukan secret. Profile worker tidak mendapat ENV native control-plane/signing/token secara menyeluruh.

## 6. Parameter target VPS

Target registry minimum: target ID, project/environment, protocol HTTPS/SSH, hostname/IP yang diizinkan, port, account nonroot, credential_ref, host-key/TLS verification, service IDs, allowed read actions, approved mutate actions, timeout/rate cap, action cooldown, before/after health probes, rollback and owner.

Read actions dapat meliputi health endpoint, service status dan bounded sanitized log. Restart memerlukan service ID exact dan action recipe. Tidak ada parameter arbitrary_command. SSH host key tidak memakai auto-accept. Sudo, jika dibutuhkan dedicated executor, terbatas command exact yang diaudit; coding worker tidak memilikinya.

TrueNAS baseline dua tunnel existing tidak diperluas otomatis ke dataset/storage/SMB/DNS. Perubahan scope memerlukan manifest/policy/authority baru, walaupun model tahu command teknisnya.

## 7. Resource, operasi dan rollout

Usulan worker standar 1 CPU/1 GiB/15 menit/256 MiB output; build berat/big backtest perlu lane khusus dan reservasi. Scheduler menahan job jika headroom/resource tidak cukup. Maintain reserve control plane; concurrency efektif mengikuti cgroup/free capacity dan budget.

Stage service config di worktree/config artifact → validate tanpa secret → dry-run capability probe read-only → single-profile canary → worker concurrency satu → observasi/restart/recovery tests → naik sampai tiga bila data resource mendukung. Tidak membuka listener publik atau port untuk setiap profile secara default. Hundred-profile registry/eval dilakukan tanpa menyalakan seratus model loops.
