# Integrasi ke DATS existing

Dokumen ini adalah rencana implementasi. Tidak ada source DATS selain README dalam input.
Pertahankan Node/CommonJS, UI buildless di dist/, Three.js vendor dan kontrak API existing.

## Registry satu sumber

Pisahkan katalog template dari instance agent yang dibuat pengguna dan profil runtime Hermes.
Template `social-copywriter` dapat menghasilkan instance `social-copywriter-kaliman`.
Satu instance mengacu pada templateVersion, profileName dan activeVersion.
Katalog tidak otomatis mengaktifkan instance. Existing 15 profile tetap memakai konfigurasi lama
sampai migrasi eksplisit, tidak ditimpa template generik pada paket ini.

Record instance produksi perlu: id, templateId, displayName, division, lifecycle, desiredConfig,
effectiveCapabilities, profileName, activeVersion, candidateVersion, runtimeVerifiedAt,
revision, createdBy, dependencies, outstandingTasks dan audit reference.

Grant efektif = irisan policy role, capability konektor yang tersedia, dan grant task.
Badge kemampuan UI harus berasal dari grant efektif serta hasil verifikasi, bukan katalog keinginan.
Template publisher default analyze-only; posting baru tersedia setelah adapter dan grant diimplementasikan.

## UI sederhana

Menu utama tetap Base / Tim / Pekerjaan. Kelola Agent menjadi panel dalam Tim.
Tombol: Tambah, Kembangkan, Nonaktifkan, Arsipkan, Riwayat Versi.
Tambah menampilkan katalog, filter divisi, pencarian, nama instance, scope dan preview tugas.
Kartu agent menampilkan status profil, status task, versi aktif, kandidat development dan capability nyata.
Jangan menampilkan semua 100 karakter 3D secara permanen. Gunakan roster aktif/favorit dan representasi
divisi sesuai kapasitas scene. ID visual harus dipetakan eksplisit ke instance backend.

CEO chat dapat membuka draft form yang sama dengan menu Tim. Semua jalur memakai service backend sama.
Chat langsung ke karyawan tetap tersedia, sedangkan lintas divisi diarahkan kembali melalui CEO/queue DATS.

## Kontrak API usulan — belum tersedia

| Method/path usulan | Tujuan |
|---|---|
| GET /api/office/agent-templates | Katalog template dan kemampuan yang tersedia |
| GET /api/office/agents | Instance serta status terverifikasi |
| POST /api/office/agents | Draft instance dari template |
| POST /api/office/agents/:id/candidates | Kandidat perubahan, expectedRevision wajib |
| POST /api/office/agents/:id/evaluations | Enqueue suite pada backend evaluator |
| POST /api/office/agents/:id/activate | Aktivasi digest kandidat yang ditinjau Commander |
| POST /api/office/agents/:id/disable | Stop dispatch lalu drain |
| POST /api/office/agents/:id/retire | Arsipkan tanpa menghapus evidence |
| POST /api/office/agents/:id/restore-version | Jadikan versi terdahulu sebagai kandidat baru |

Cek tabrakan dengan API existing sebelum memilih path final. Semua mutasi memakai sesi Commander,
CSRF, schema, rate limit dan revisi seperti pola aplikasi. Peran aktor berasal dari auth/context backend.
Jangan menerima `actor=backend`, `approved=true` atau `evaluation.passed=true` dari output model/browser.
Backend evaluator menyimpan hasil tes, ID suite, hash artifact dan waktu; approval mengikat evidence itu.

## Runtime dan persistence

- Tetap satu orchestrator DATS. Jangan menambahkan daemon delegasi Hermes yang melewati queue existing.
- Pertahankan tiga worker global. Kunci profil agar chat dan task yang menulis home sama tidak bertabrakan.
- Simpan registry/versi/evaluation secara atomik di data private yang tidak di-commit.
- Gunakan existing process lock, deduplikasi, idempotency key dan recovery; class referensi tidak menggantikannya.
- Jangan replay posting, deploy, repair atau remote mutation yang hasilnya belum diketahui setelah timeout.
- Queue task mematok version dan target. Perubahan persona dilakukan saat idle; sesi baru wajib memakai versi benar.
- Profile home bukan sandbox. Eksekusi kode tetap melalui sandbox/adapter terisolasi.
- Profil baru belum boleh menerima kerja bila provider, model, policy atau health probe belum lolos.
- Isi lampiran harus diekstrak dan diteruskan secara terkontrol; nama berkas tidak membuktikan pembacaan.

## Kebutuhan konektor sosial media

| Peran | Fitur awal tanpa konektor | Tambahan setelah konektor tersedia |
|---|---|---|
| Manager/Strategist | Kalender dari brief dan data yang diberikan | Membaca inventaris konten kanal |
| Copywriter/Brand Editor | Draft dan review caption | Membaca brand knowledge terotorisasi |
| Graphic Designer | Brief desain dan layout | Generasi gambar atau editing aset |
| Video Producer/Editor | Naskah, storyboard, subtitle, edit plan | Rendering video dan akses media |
| Publisher | Paket posting dan jadwal usulan | Publikasi kanal melalui scope API tertentu |
| Community Manager | Draft respons dari komentar yang diberikan | Membaca dan membalas komentar/DM sesuai izin |
| Analyst/Social Listening | Analisis CSV atau snapshot | Pengambilan insight dan mention akun |
| Ads Planner | Draft kampanye dan batas biaya usulan | Adapter iklan dengan persetujuan spend |

Tidak ada konektor media sosial dalam paket ini. Jangan mengarang scope, endpoint atau kuota API provider.
Pada implementasi baca dokumentasi resmi platform yang dituju. Simpan credential di backend.
Approval publikasi mengikat akun, kanal, teks, media, jadwal dan digest. Perubahan materi membatalkan approval lama.
Setiap pengiriman mencatat platform ID, waktu dan hasil; status terkirim perlu konfirmasi dari provider.
Penjadwalan persisten harus memakai scheduler backend, tidak bergantung tab browser tetap terbuka.

## Rollout yang disarankan

1. Import katalog tanpa mengubah existing profiles; tampilkan data statis.
2. Tambah draft/disable/version storage dan UI Tim, pakai lifecycle tests referensi sebagai acceptance input.
3. Uji create satu profil baru di staging CT105 dan mapping preset/provider existing.
4. Tambah kandidat pengembangan oleh CEO serta evaluator sandbox; bandingkan baseline.
5. Integrasikan satu alur sosial media draft-only dari brief ke paket konten.
6. Tambah konektor satu kanal yang dipilih Commander dengan uji no-op/read-only dulu.
7. Aktifkan publikasi hanya setelah kontrak approval, idempotensi dan hasil provider teruji.

Tidak perlu mengaktifkan seluruh katalog sekaligus. Agent tidak aktif tidak perlu menjadi proses latar.
