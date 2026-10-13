# Instruksi implementasi untuk Codex pada repository DATS

Tujuan pengguna: memiliki 100 profil spesialis yang mudah ditambah/dikurangi, termasuk sosial media,
serta CEO dapat mengembangkan agent existing melalui versi kandidat dan evaluasi.

## Baca sebelum mengedit

Baca AGENTS.md repository, README, docs/HERMES-ORCHESTRATION.md, docs/AGENT-ROLES.md,
docs/MODEL-ROUTING.md, serta blueprint V4. Telusuri config/agent-profiles.json,
scripts/hermes-workers.cjs, scripts/office-chat.cjs, scripts/office-orchestrator.cjs,
scripts/auth-gate.cjs dan dist/assets/office-config.json. Sesuaikan path dengan source nyata.

Paket ini merupakan referensi terpisah, bukan patch terhadap source yang sudah diperiksa.
Jangan menyalin keseluruhan directory config ke root aplikasi atau mengubah 15 profil lama sembarangan.

## Kerjakan secara bertahap

1. Buat importer template sesuai schema existing, preserving unknown fields pada 15 profil lama.
2. Pisahkan template, instance, versi, runtime state dan visual roster. Tambahkan schema validator.
3. Integrasikan lifecycle ke storage, auth, CSRF, lock dan queue existing.
4. Tambahkan panel Kelola Agent dalam Tim: katalog/filter, create, develop, disable, retire dan versi.
5. Tambahkan intent terstruktur di CEO yang memanggil service sama; hindari shell dari output model.
6. Integrasikan persona dan instruksi role ke Hermes dengan session/profile isolation yang terverifikasi.
7. Tambahkan evaluation worker berbasis sandbox. Jangan memakai fixture demo sebagai evidence production.
8. Pastikan perubahan kandidat tidak mempengaruhi task aktif atau mengubah capability grant.
9. Uji satu alur CEO → Social Manager → Copywriter → Brand Editor → paket konten draft.
10. Dokumentasikan kemampuan yang sudah bekerja, yang belum punya adapter dan hasil tes nyata.
11. Baca ANIMASI-NONBLOCKING-WITA.md: hubungkan queue visual ke render loop existing tanpa
    membuat task menunggu animasi. Jam memakai Asia/Makassar dan scene mengikuti canonical state.
12. Implementasikan PERINTAH-MASJID-DAN-ANIMASI-SALAT.md: tempatkan masjid Arab di lantai dua kanan
    base, lengkap dengan interior, mode transparansi, pengaturan lokasi jadwal salat dan koreografi.
    Aktivitas ibadah adalah event visual, tidak mem-pause atau menambah task worker Hermes.

Paket hanya menyediakan class in-memory dan provisioner. Persistensi, native Hermes invocation,
UI, API, konektor sosial, cron dan policy enforcement production harus diintegrasikan ke source asli.

## Acceptance criteria

- Seluruh 100 template tampil unik; existing 15 ID dan konfigurasi tetap terjaga.
- Create instance tidak menjalankan posting/deploy atau mendapatkan tools tambahan otomatis.
- Commander bisa menambah instance dan menonaktifkan agent tanpa mengubah file manual.
- Disable menolak dispatch baru; pekerjaan berjalan drain; queue existing ditangani secara eksplisit.
- Retire tidak menghapus memori, history, evidence atau artifact secara diam-diam.
- CEO bisa membuat versi kandidat, tetapi tidak mempromosikan diri atau menambah izin.
- Semua perubahan memakai expected revision/digest; mutasi stale ditolak.
- Eval report datang dari backend tepercaya dan terikat ke artifact kandidat.
- Pergantian versi menunggu idle, memakai session yang tepat, dan menyediakan kandidat rollback.
- Maksimum tiga worker global; invocation per profil tidak tumpang tindih.
- UI agent dan animasi mengikuti backend state, dengan label belum terverifikasi jika perlu.
- Capability UI sesuai kemampuan runtime, termasuk lampiran, vision, posting dan rendering.
- Semua output uji membedakan unit, fixture, sandbox dan live; tidak ada klaim palsu.

## Verifikasi

Jalankan tes yang relevan dari repository dan seluruh tests paket. Tambah tes integrasi untuk auth/CSRF,
schema, queue, recovery setelah restart, profile collision dan stale approval.
Lakukan QA browser untuk perubahan UI. Live smoke check read-only/no-op; mutasi eksternal mengikuti
otorisasi task serta mekanisme approval existing. Laporkan files changed, hasil tes dan blocker konkret.
