# Checkpoint lokal: chat, skill, dan sandbox

Dokumen ini menjelaskan implementasi per 14 Oktober 2026. Chat native bersifat teks/advisory dengan tools nonaktif. Dua belas adaptasi skill sudah dipasang serta diuji scanner/discovery/load pada 15 profil Hermes development LAN; detail di [panduan instalasi](NATIVE-SKILLS-INSTALLATION.md). Sandbox development belum terbukti berjalan pada host yang tersedia. Ketiganya tidak memberi izin produksi, transaksi, atau deploy.

## Native employee chat

Salin nama pengaturan dari `.env.example` ke konfigurasi backend privat. Gunakan `HEP_HERMES_BASE_URL` yang sudah diverifikasi lewat LAN/Tailscale dan aktifkan `HEP_NATIVE_CHAT=true` setelah target profil serta key masing-masing tersedia. CEO Discussion memakai flag terpisah `HEP_NATIVE_ADVISORY` dan `HEP_HERMES_CEO_KEY_REF`.

Key reference yang tersedia adalah `HERMES_NATIVE_CEO_API_KEY`, `HERMES_NATIVE_PRESKAL_API_KEY`, `HERMES_NATIVE_FOREX_API_KEY`, `HERMES_NATIVE_CRYPTO_API_KEY`, `HERMES_NATIVE_STORE_API_KEY`, `HERMES_NATIVE_NOC_API_KEY`, `HERMES_NATIVE_CVE_API_KEY`, `HERMES_NATIVE_ROUTER_API_KEY`, `HERMES_NATIVE_TRUENAS_API_KEY`, `HERMES_NATIVE_FIXER_PRESKAL_API_KEY`, `HERMES_NATIVE_FIXER_FOREX_API_KEY`, `HERMES_NATIVE_FIXER_CRYPTO_API_KEY`, `HERMES_NATIVE_FIXER_STORE_API_KEY`, `HERMES_NATIVE_FIXER_VPS_API_KEY`, dan `HERMES_NATIVE_RELEASE_API_KEY`. Isikan nilai hanya di backend; key profil native berbeda dari key provider 9Router. Jangan mengganti key employee dengan key root.

Mapping operator berada di `config/hermes-ecosystem/native-profile-map.json`. Resolver menggunakan profil Factory aktif dan versinya. Combo tetap `dashboard-ceo-oracle`, `dashboard-low`, `dashboard-medium`, atau `dashboard-high` sesuai policy profil; adapter mengirim `model` combo tersebut dan `provider: custom` ke API native yang telah dikonfigurasi.

POST `/api/office/chat/{employeeId}` menerima `{text, attachmentIds?}` dengan sesi Commander, CSRF, dan `X-DATS-Request-ID` stabil. Actor berasal dari sesi backend. Reservasi disimpan sebelum submit; actor, employee, versi, digest, native target dan payload terikat pada request. Retry payload berubah ditolak 409. Riwayat dipisahkan per actor/employee; sesi native juga dipisahkan per versi/digest. Profil nonaktif, mapping belum diprovision, drift versi, atau tools aktif ditolak. Tidak ada fallback ke engine/profil lain ketika native gagal.

Lampiran native ditolak **415** sebelum submit; berkas yang telah diunggah tetap tersimpan mengikuti retensi. Kemampuan foto/video/image generation belum diaktifkan oleh jalur ini. Tombol batal atau koneksi tertutup menghentikan polling lokal, **bukan** run Hermes; lanjutkan request ID yang sama. Tidak ada endpoint native stop employee yang diimplementasikan pada adapter chat ini.

## Bundle skill terpin dan karantina

`config/hermes-ecosystem/skills.lock.json` mengikat 63 berkas, 478.858 byte, 14 entry dari enam repository ke commit immutable, SHA-256 dan bukti Git blob. Original disimpan di `skills/quarantine/`; jangan diedit agar pemeriksaan provenance tetap valid.

Jalankan dari root repository:

```powershell
python -B -X utf8 scripts/hermes-skill-bundle.py inspect
python -B -X utf8 scripts/hermes-skill-bundle.py route --role oracle --tag requirements --explicit
python -B -X utf8 scripts/hermes-skill-bundle.py route --role architect --tag architecture_review --phase analysis
```

`inspect` memverifikasi byte dan melaporkan temuan/coverage. `route` memilih metadata menurut role/tag tepercaya, membatasi maksimal tiga body per fase, dan menghitung batas token konservatif berdasarkan byte UTF-8. `--budget` maksimal 32.768 dan `--consumed` meneruskan konsumsi sebelumnya. Helper ini **belum dikonsumsi otomatis oleh backend**; hasilnya `executable:false`, tanpa tools/env grants. Jangan memperlakukan tag bebas dari model sebagai otoritas routing.

Staging menulis adaptasi lokal dan sidecar provenance; perintah ini bukan instalasi:

```powershell
python -B -X utf8 scripts/hermes-skill-bundle.py stage --skill frontend-design
```

Terdapat 12 adaptasi di `skills/mirror/<bundle_sha256>/`: grill-me, grilling, improve-codebase-architecture, codebase-design, domain-modeling, frontend-design, performance, accessibility, core-web-vitals, web-quality-audit, seo, dan best-practices. Body merupakan adaptasi perilaku eksplisit, bukan salinan utuh upstream; support-only entries memakai panduan review generik. Sidecar mencatat pemetaan `Skill` ke `skill_view`, metadata credential/env/tool yang dihapus, dependency dan checksum. Receipt staging tetap historis `review_required`/`installed:false`; bukti instalasi development terpisah berada di [native-skills-install-live.json](evidence/native-skills-install-live.json). Jangan mengubah lock/quarantine/mirror untuk menandai keberhasilan runtime.

`security-review` tetap karantina karena tujuh referensi hilang pada commit upstream (go/java/rust serta ci-cd/cloud/kubernetes/terraform) dan temuan lokal blocked. `web-design-guidelines` memiliki snapshot guideline terpin tetapi bukti lisensi repository agent-skills hanya deklarasi MIT di README tanpa notice standalone. Jangan memaksa promosi, menghapus temuan agar lolos, atau mengambil latest/main saat runtime. Scanner lokal berbasis aturan adalah pemeriksaan awal, bukan pengganti scanner native maupun review manusia.

## Sandbox development dan batasnya

`scripts/development-fixer.cjs` menyalin source yang diizinkan ke workspace terpisah, menjaga fingerprint, dan tidak menganggap syntax check sebagai application test. Sandbox memerlukan Docker/Podman **rootless Linux**, cgroups v2/systemd, serta image lokal `name@sha256:<digest>` yang diverifikasi lewat image inspect. Adapter tidak menarik image otomatis.

Konfigurasi backend `sandbox` harus menyertakan `image`, opsional `engine`, dan `testEntrypoints`: daftar test runner, helper dan closure import yang telah direview. Daftar tersebut dilindungi fingerprint bersama package.json/lockfile agar model tidak melemahkan tes. Wiring target menggunakan `DATS_TEST_SANDBOX_IMAGE`, `DATS_TEST_SANDBOX_ENGINE`, dan `DATS_TEST_SANDBOX_TEST_ENTRYPOINTS`; yang terakhir adalah objek JSON target → array path relatif yang direview operator. Jangan mengarang daftar default dari output model. Konfigurasi image saja belum cukup. Host lokal/development yang diperiksa belum menyediakan Docker/Podman, sehingga canary sandbox nyata tetap terblokir.

Plan menjalankan source read-only, jaringan/IPC nonaktif, user 65534, capabilities kosong dan no-new-privileges. Batasnya 1 CPU, RAM 256 MiB tanpa swap tambahan, 64 PID, timeout 60 detik, output 256 KiB, tmpfs `/tmp` 64 MiB dan `/work` 128 MiB. Batas kernel diperiksa sebelum marker mulai tes dan `npm --offline --ignore-scripts test`. Tidak ada instalasi dependency jaringan atau eksekusi skrip repository di host sebagai fallback.

Evidence `sandbox-verification.json` membedakan tes belum mulai, gagal, cancelled dan cleanup tidak pasti. Container state, marker, exit code, output hash, source/patch fingerprint dan cleanup wajib cocok sebelum `passed:true`. Cleanup gagal menyimpan nama recovery untuk operator. `readyToDeploy` tetap false; deploy memerlukan alur otorisasi terpisah.

## Pemeriksaan lokal

```powershell
node --test tests/hermes-profile-registry.test.cjs tests/hermes-native-chat.test.cjs tests/native-chat-http.test.cjs tests/native-chat-ui.test.cjs
python -B -X utf8 tests/hermes-skill-bundle.test.py
python -B -X utf8 tests/hermes-skill-install.test.py
node --test tests/hermes-development-readiness.test.cjs tests/development-fixer.test.cjs
```

Tes fixture/mocked bukan bukti native installation atau sandbox live. Receipt canary chat development berada di `evidence/native-chat-live.json`; instalasi/discovery/load native dibuktikan terpisah pada E19 dan full `npm test` setelah installer pada E20. Status HEP tetap mengikuti tracking/evidence utama. Tidak ada cutover penuh atau penerimaan produksi yang dinyatakan oleh dokumen ini.
