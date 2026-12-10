# Native profile mapping

## Kontrak implementasi

Agent Factory existing tetap authoritative untuk katalog, ID employee, SOUL, versi, aktivasi, drain, arsip, restore dan histori. Adapter mapping native tidak membuat registry kanonik kedua dan tidak menyimpan credential.

`createHermesProfileRegistry({factory, map?, provisionedProfiles?})` menerima instance Agent Factory existing dan allowlist backend. `.resolve(agentId, {expectedVersion?, expectedDigest?})` membaca versi aktif saat dipanggil, memvalidasi template/model/pemetaan runtime, dan menghasilkan binding backend immutable: agent/template/native profile, key reference, model, version/digest, SOUL/instructions, serta tools disabled. ID/path tidak valid, owner profile tidak aktif, versi berubah, atau runtime belum diprovision harus ditolak. Key reference adalah nama environment variable saja; nilai credential diselesaikan adapter backend pemanggil.

`.describe(id)` dan `.snapshot()` menghasilkan metadata tersanitasi tanpa SOUL, instructions, key reference, atau nilai credential. Status `existing` berarti employee kanonik belum memiliki mapping native; `proposed` berarti mapping usulan belum diprovision; `provisioned` berarti target ada pada allowlist inventory backend, bukan bukti live availability pada setiap request. Template katalog tanpa instance tetap inert. Model/SOUL yang diedit tidak mengubah mapping profile/key atau memberi tools/target.

Baseline mapping hanya 15 `dats-*` existing dari `config/agent-profiles.json`; root Hermes tidak menjadi employee target. Profil tambahan memerlukan provisioning operator terpisah dan inventory backend yang diverifikasi. Tidak ada endpoint provisioning REST yang diasumsikan, tidak ada secret copy otomatis, dan 100 template bukan 100 runtime profile aktif.

Acceptance lokal: per-profile key/model/ID benar; unknown/inactive/proposed/unprovisioned ditolak; versi/digest drift ditolak; SOUL/model tidak melonggarkan izin; metadata publik tanpa key reference/secret; ID employee ke-101+ tetap bekerja dalam batas Agent Factory 300; mapping tidak menulis histori/versi; archive/restore tetap melalui Factory. Pengujian runtime/provisioning live dicatat terpisah.

## API backend

```javascript
const {createHermesProfileRegistry}=require('./hermes-profile-registry.cjs');
const registry=createHermesProfileRegistry({factory:existingOffice.factory});
const profile=existingOffice.factory.profile(employeeId);
const binding=registry.resolve(employeeId,{
 expectedVersion:profile.version,
 expectedDigest:profile.digest
});
// binding.nativeProfile/keyRef/model hanya untuk adapter backend.
```

Binding berisi `{agentId,templateId,nativeProfile,keyRef,model,version,digest,soul,instructions,mission,deliverables,allowedTools:[],toolPolicy:'disabled'}` dan dibekukan secara rekursif. Resolver tidak membaca environment, menjalankan model, atau membuktikan key tersedia. Chat adapter tetap harus memvalidasi auth/owner, memeriksa tools native nonaktif, menyelesaikan key backend dan menerapkan batas request/session.

Pemetaan memakai template ID yang telah dikenal Factory; tiap employee yang memakai template provisioned dapat memakai runtime profile sama dengan session berbeda yang mengikat actor, employee, versi dan digest. Adapter chat harus menjaga pemisahan session ini. Draft baru tidak aktif otomatis. Candidate/revisi baru belum dipakai sampai aktivasi eksplisit Factory. Restore menghasilkan versi baru dengan histori tetap; key/native target tidak ikut berubah oleh SOUL/model.

`config/hermes-ecosystem/native-profile-map.json` adalah allowlist server tepercaya dengan field persis `{schemaVersion,source,profiles}`. Entry hanya `{templateId,nativeProfile,keyRef,defaultModel,status}`. Target harus `dats-<templateId>` dan key reference `HERMES_NATIVE_<TEMPLATE_ID_UPPER_UNDERSCORE>_API_KEY`, termasuk `HERMES_NATIVE_CEO_API_KEY` existing. Default model sesuai inventory awal; model aktif resolver berasal dari Factory dalam `allowedPresets` policy template. Root, URL/path arbitrary, secret literal, key profil lain dan field grant/tool/target tambahan ditolak.

Untuk entry `provisioned`, inventory backend harus memuat template/native target/default model yang cocok. Default inventory berasal dari 15 profil terkonfigurasi existing. Entry `proposed` tetap inert meskipun employee sudah aktif; penambahan allowlist tanpa inventory yang sesuai ditolak. Inventory tambahan hanya input operator backend setelah provisioning terverifikasi; mengisi metadata sendiri bukan bukti runtime berhasil diprovision.

## Batas dan verifikasi

Maksimum mapping/template 1000, employee 300 mengikuti batas existing Factory; ukuran map 256 KiB, binding 64 KiB, snapshot metadata 128 KiB. State Factory tidak disalin/disimpan menjadi authority kedua: `.snapshot()` hanya proyeksi metadata pada saat dibaca. Directory, file versi, histori, task dan persona tetap ditangani Factory; adapter ini tidak membuat migrasi storage baru atau menjalankan proses per template.

`node --test tests/hermes-profile-registry.test.cjs` pada checkpoint 14 Oktober 2026 mencatat **14/14 lulus**, termasuk regresi label sumber yang mengandung credential. Tes memakai Factory nyata dengan state sementara, menguji employee ke-101 pada total 116 employee tanpa membuat runtime profile baru, version/digest conflict, archive/drain/draft, restore/reload history, penolakan mapping/key/grant, batas metadata, dan tanpa write pada proyeksi.

Status implementasi: registry telah dihubungkan ke native employee chat di `scripts/office-orchestrator.cjs`, melalui `scripts/office-chat.cjs` dan `scripts/hermes-native-chat.cjs`. Mode ini opt-in `HEP_NATIVE_CHAT=true`; nilai bawaan contoh konfigurasi tetap `false`. Adapter memeriksa toolsets nonaktif sebelum submit dan memakai combo versi profil aktif. Endpoint/key/model yang gagal tidak dialihkan ke engine lama atau profil root.

Receipt [native-chat-live.json](evidence/native-chat-live.json) mencatat enam pemeriksaan canary development: auth/CSRF, idempotensi PresKal, konflik payload, isolasi PresKal/Router, ingatan sesi setelah restart lokal, dan nol task operasional. Ini bukti terbatas dua profil dengan tiga request model; bukan verifikasi semua 15 profil, provisioning tambahan, skalabilitas, atau pemindahan task/queue ke Hermes. Tidak ada perubahan produksi, commit/push/deploy pada checkpoint ini.

## Pengoperasian chat

Ikuti [LOCAL-CHAT-SKILLS-SANDBOX.md](LOCAL-CHAT-SKILLS-SANDBOX.md) untuk konfigurasi backend, key reference per profil, batas lampiran dan pembatalan. Riwayat yang dibaca browser terikat actor autentikasi dan employee; sesi native juga mengikat versi/digest profil. Edit SOUL/combo melalui versi Factory sehingga konteks versi lama tidak digunakan diam-diam pada versi baru. Pembatalan pemantauan HTTP tidak menghentikan run native; gunakan request ID yang sama untuk rekonsiliasi.
