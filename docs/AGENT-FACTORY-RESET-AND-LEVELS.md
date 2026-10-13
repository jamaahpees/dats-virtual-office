# Agent Factory 0.4.0 — roster, Oracle dan level

## Keputusan Commander

Reset menggunakan `update/DATS-Agent-Factory-100 (1).zip`. Karyawan lama diarsipkan, tidak dihapus fisik; task, chat, kandidat dan versi historis tetap tersedia. CEO mendapat versi SOUL/kontrak baru. Empat belas posisi operasional existing dibuat ulang sebagai instance `emp-<template>-1`, memakai nama dan persona template. Posisi standby tetap nonaktif. Delapan puluh lima spesialis lainnya tetap katalog; tidak dibuat menjadi proses/model request.

Katalog memuat 100 template (CEO dan 99 spesialis), berbeda dari instance karyawan maupun avatar 3D. Reset tidak mengubah avatar, masjid, layout atau database aplikasi. Nama template menjadi default; Commander dapat memilih nama sendiri.

## Membuat karyawan sesuai kebutuhan

1. Buka **Tim → Agent Factory**, pilih template/persona, isi ID unik dan nama. Nama kosong menggunakan nama template.
2. **Buat draft** menyimpan kandidat tanpa menyalakan worker. SOUL, misi, keluaran, scope dan kontrak berasal dari template.
3. Bila perlu, gunakan **Minta usulan CEO** untuk menyusun nama, SOUL, instruksi atau combo. Usulan tercatat sebagai kandidat berversi.
4. Review, evaluasi, lalu aktifkan versi secara eksplisit. Evaluasi fixture tidak membuktikan akses VPS atau kemampuan runtime live.

Oracle memilih staf aktif sesuai kebutuhan Commander. Bila tidak ada staf yang relevan, Oracle harus melaporkan kebutuhan karyawan baru, menyarankan template/persona dan nama, lalu memberi pilihan pembuatan manual atau dibantu CEO. Jangan memaksakan pekerjaan ke persona yang tidak cocok. Tidak ada perekrutan atau perluasan tools diam-diam.

## Oracle, kompleksitas dan izin

CEO selalu `dashboard-ceo-oracle`. Task spesialis dapat menyimpan `complexity: low|medium|high`, dipetakan persis ke `dashboard-low`, `dashboard-medium`, `dashboard-high`. Backend memeriksa pilihan terhadap policy template. Default mengikuti combo profil; pilihan per tugas tidak mengubah versi profil. Tugas kecil memiliki target, instruksi, kriteria penerimaan dan dependency eksplisit. Output spesialis memerlukan review CEO sebelum backend menandai selesai.

Oracle boleh memperbaiki rencana, memilih kompleksitas, mengusulkan peningkatan SOUL dan menilai perkembangan staf. Izin efektif tetap irisan scope profil, kemampuan backend terverifikasi dan grant yang berlaku. XP tidak memberikan credential, tools, deploy, migrasi atau transaksi live. Aksi fatal/perluasan hak keamanan tetap Commander. Gate governance bawaan paket adalah referensi offline, selalu `execute:false`; belum menjadi sistem grant/budget terdistribusi.

## XP dan level 1–999

Setiap instance baru mulai level 1, XP 0. Setiap 100 XP naik satu level; maksimum 999. Task low/medium/high memberi 25/50/100 XP, tambahan 50 untuk bukti pengujian sandbox yang lulus. Tidak ada XP dari animasi, chat, task berjalan, kegagalan, atau klaim model tanpa bukti. Satu task hanya dapat memberi XP sekali; state dan riwayat reward tersimpan.

Task analitis memerlukan artifact sesuai task dan review CEO; pekerjaan kode memerlukan pengujian sandbox; health memerlukan HTTP/service/errors/dependencies terverifikasi. Review CEO dapat menyertakan `staffDevelopment` berupa rekomendasi kompleksitas, catatan dan fokus belajar dalam scope. Penilaian ini ikut review existing, tanpa request model tambahan; planner membacanya pada pekerjaan berikutnya. Level, XP dan pencapaian terlihat di Factory. Level adalah rekam kompetensi, bukan kenaikan privilege OS.

## Reset lokal dan pemulihan

Hentikan server lokal terlebih dahulu. Preview tidak mengubah roster:

```powershell
node scripts/reset-agent-factory.cjs
node scripts/reset-agent-factory.cjs --apply
npm run dev
```

CLI memakai lock runtime existing, menolak task nonterminal/worker aktif, membuat backup privat di `logs/office-runtime/backups/factory-reset-<uuid>/`, dan membatalkan rencana yang belum dikonfirmasi. Task/history lama tidak ditulis ulang. Reset dengan hash paket yang sama adalah no-op. Kegagalan penulisan memulihkan kedua file state. Jangan menjalankan reset melalui model atau endpoint publik.

Kontrak dan digest disimpan pada setiap versi. Versi lama yang belum memiliki kontrak dimigrasikan dari `legacy-contracts-v1.json`, bukan dari template baru. Restore profil memakai kontrak versi asal; tools backend tetap terkunci. Backup berisi data privat: jangan commit. Pemulihan penuh harus dilakukan saat server berhenti, menggunakan pasangan `state.json` dan `employees.json` dari backup yang sama.

## Integritas dan batas verifikasi

ZIP SHA256: `561441d9000e70a324155eb50dbad7d243bf849a2504fc57778f580510f2685f`. Paket menyebut 0.4.0/kontrak 1.1.0, tetapi manifest upstream masih 0.3.1 dan 208 hash berbeda. `config/agent-factory/package-receipt.json` mencatat hash aktual file yang dipasang; ini tidak membuktikan autentisitas penerbit. Staging asli tidak ditimpa.

Identitas planner/chat/factory berasal dari versi lokal; worker legacy memakai SOUL paket dari backend. SOUL remote lama tidak menimpa identitas chat baru. Endpoint 9Router dan credential existing tidak diubah. Adapter masih memerlukan Hermes/provider terkonfigurasi untuk inference nyata. Tes transport memakai fixture; reset dan HTTP smoke lokal bukan bukti SSH, LLM, GPU atau deployment produksi.

## Peta perubahan dan pemeriksaan

| Area | Perubahan dan alasan |
| --- | --- |
| `config/agent-factory/` | 100 SOUL/kontrak, governance, schema, contoh, kontrak historis dan receipt; konfigurasi executor existing tetap terpisah. |
| `scripts/agent-factory.cjs` | Pin kontrak per versi, nama draft, arsip/recreate roster, metadata paket dan reward tersimpan. |
| `scripts/reset-agent-factory.cjs` | Maintenance lokal ber-lock dengan backup, penolakan task aktif, rollback dan invalidasi proposal. |
| `scripts/office-orchestrator.cjs` | Routing template ke instance baru, combo per task, XP berbukti, review Oracle dan pemisahan histori arsip. |
| `scripts/office-planner.cjs` | SOUL CEO aktual, daftar staf aktif, kompleksitas dan pelaporan kebutuhan staf. |
| `scripts/factory-worker.cjs` | Eskalasi CEO→Commander, scope tetap tool-free dan penilaian perkembangan staf tervalidasi. |
| `scripts/factory-progression.cjs` | XP deterministik, deduplikasi task, batas level dan rekomendasi tanpa privilege baru. |
| `scripts/factory-governance.cjs` | Gate referensi offline dari paket; tidak tersambung langsung ke executor. |
| Adapter/chat | Identitas lokal tepercaya, metadata skill operasional dipertahankan, isi attachment tetap belum dikirim ke model. |
| `dist/factory-ui.js` | Nama saat create, versi paket, level/XP dan kontrak versi terpilih. |
| Tes/check | Reset, lock, standby, histori, kontrak, integritas, combo, XP, perkembangan dan penolakan input palsu. |

Risiko utama: migrasi identitas dan routing instance; tes end-to-end fixture memeriksa combo worker, review CEO dan XP. Gangguan maintenance memerlukan pasangan backup yang konsisten. Tidak ada deploy atau perubahan service remote pada pekerjaan ini.

```powershell
npm ci
node --test tests/factory-reset.test.cjs tests/factory-progression.test.cjs tests/factory-governance.test.cjs tests/factory-integration.test.cjs
npm test
git diff --check
```

Pelajaran integrasi: jangan menganggap template, instance runtime dan avatar sebagai ID yang sama; pin identitas/kontrak, pertahankan mapping executor lama, dan jangan menukar bukti executor dengan kepercayaan model.

## Hasil lokal 2026-10-13

- Checkpoint sebelum reset: `11c0d22`, sudah didorong ke `origin/feat/crypto-safeguard-paper`.
- `npm ci`: berhasil, audit 39 paket, tidak ada vulnerability yang dilaporkan.
- `npm test`: seluruh suite lulus, termasuk API/auth, worker, reset, governance, XP/restart, UI, masjid, saf, jadwal dan layout.
- Reset aktual: 100 template; 15 profil current (CEO + 14 instance baru); 14 profil lama diarsipkan. Dua rencana belum confirmed dibatalkan; satu task historis dan context tidak berubah. Semua instance baru level 1/XP 0/runtime unverified.
- Backup pasangan state: `logs/office-runtime/backups/factory-reset-d44d8693-4165-41d4-b674-7ee58c804b13/`; direktori privat, tidak masuk Git.
- `npm run dev -- --host 127.0.0.1 --port 12801`: berhasil start. GET `/` dan `/api/office/factory` lokal HTTP 200; API mengembalikan paket 0.4.0, 100 template, 15 current, 14 arsip.
- Invocation Hermes/9Router dan SSH produksi tidak dijalankan. Pengujian combo, delegasi, review dan XP menggunakan fixture. Tidak ada deployment produksi atau transaksi nyata.
