# Review struktur menu DATS Office — V4

Keputusan terbaru pengguna: Base memenuhi layar, menu sederhana di atas, dan komunikasi operasional berpusat pada CEO. Struktur ini menggantikan sidebar empat menu dan daftar agen permanen pada V3. Referensi `3d.png` dipakai untuk komposisi scene besar, bar gelap, dan panel mengambang; posisi menu mengikuti permintaan eksplisit pengguna.

Review mencakup struktur HTML/CSS, route, handler, state engine, dan aksesibilitas DOM. Inspeksi GPU dalam browser nyata belum tersedia.

## Struktur yang diterapkan

| Menu utama | Akses utama | Alasan |
| --- | --- | --- |
| Base | Scene exterior memenuhi viewport di bawah bar atas | Kantor menjadi halaman awal dan konteks utama |
| Tim | Panel daftar staf, pencarian, filter, chat, lokasi, tugas; tautan Direktori & Soul Core | Akses individu tersedia ketika diperlukan, tanpa menyempitkan base secara permanen |
| Pekerjaan | Misi, Persetujuan, Jadwal, Briefing, Hasil, Riwayat | Siklus kerja dan bukti hasil terkelompok dalam satu tujuan |

Bicara ke CEO merupakan tindakan utama pada bar atas dan launcher di sudut bawah base. Di ponsel, launcher menjadi akses CEO agar bar atas tetap ringkas. Avatar membuka pengaturan, informasi simulasi, dan ekspor workspace. Lonceng hanya menunjukkan jumlah persetujuan, tugas tertahan, dan staf ditangguhkan yang benar-benar ada dalam state.

Riwayat mempunyai Aktivitas dan Ringkasan. Route lama `#agents`, `#meetings`, `#approvals`, `#jobs`, `#outputs`, `#activity`, dan `#overview` tetap berlaku. Back/Forward mengikuti route modul. Scene Base dan Ringkasan memakai satu viewer.

## Hierarki komunikasi

| Panel CEO | Isi | Hubungan ke state |
| --- | --- | --- |
| Percakapan | Permintaan Commander, respons CEO, rencana dengan staf dan parameter, tindakan Delegasikan/Batal | `chats.ceo` dan `requests`; pesan biasa belum menjalankan tugas |
| Delegasi | Seluruh rencana, urutan prasyarat, status tugas, detail dan hasil | `requests.taskIds` → task → run → artifact |
| Laporan | Laporan staf, status perjalanan/penyerahan, hasil, rapat aktif dan notulen | `reports.taskId/outputId` dan `meetings` |

Klik CEO di 3D atau daftar Tim membuka panel komando. Klik staf membuka desk dengan Soul Core dan percakapan individual. Staf tetap dapat diberi tugas langsung, tetapi tombol permintaan global dan demo kantor memakai CEO sebagai koordinator.

Permintaan bebas dipetakan oleh aturan, bukan LLM. Intent yang tersedia: diagnosis/perbaikan VPS dummy, berita dan ringkasan, berita menjadi draf konten, absensi/KPI, analisis paper/sinyal, laporan tim, briefing dan demo operasional. Permintaan yang tidak dipahami meminta tujuan lebih spesifik. Parameter transaksi yang belum lengkap tidak ditebak; form paper trading tetap tersedia pada staf terkait.

Rencana menampilkan penanggung jawab, urutan, parameter, dan kebutuhan persetujuan. Delegasikan mengajukan seluruh langkah ke engine secara atomik. Agen standby tidak diaktifkan diam-diam. Skill, otonomi, schema, hard limits, dan batas laju divalidasi ulang saat delegasi dan eksekusi. CEO tidak menyetujui aksi berisiko sendiri.

## Siklus kantor dan animasi

1. Commander menyampaikan tujuan kepada CEO.
2. CEO menyusun rencana; pengguna memilih Delegasikan.
3. Staf menerima tugas, menjalankan prasyarat, dan bekerja di desk. Run delegasi memakai durasi 8 detik agar fase kerja terlihat.
4. Hasil atau hambatan menghasilkan laporan dari data task/artifact, termasuk tugas langsung yang tidak berasal dari CEO.
5. Satu staf pada satu waktu mengantarkan laporan melalui tangga ke desk CEO lantai 2. Setibanya, staf menunjukkan tablet dan melapor selama 5 detik.
6. CEO menerima laporan ke percakapan dan arsip; staf kembali ke desk. Rute memakai jalur yang sama dan tidak memotong meja.
7. Briefing menunggu pekerjaan aktif atau penyerahan laporan selesai, lalu seluruh peserta berkumpul pada slot tetap. Mereka bergiliran memberi laporan dengan tautan pekerjaan sumber; notulen kembali ke CEO.

Callback kedatangan visual memajukan fase penyerahan/kembali, tetapi tidak menyelesaikan task atau membuat artifact. Bila WebGL tidak tersedia atau scene dijeda, batas waktu engine mengirim laporan melalui data link, sehingga workflow HTML tetap berjalan. Staf tidak aktif atau suspended juga menggunakan data link. Pelaporan dan briefing tidak mengaktifkan staf standby.

Gerak yang tersedia: berjalan, naik/turun tangga, duduk, mengetik, gestur percakapan CEO, menyajikan tablet, bergiliran bicara, minum, membaca dan kembali ke desk. Balon teks berasal dari status dan percakapan engine. Batas empat balon menjaga keterbacaan; tidak semua staf diberi balon bersamaan.

## Kontrol yang tetap ringkas

| Fungsi | Lokasi |
| --- | --- |
| Fokus Base / CEO / Gathering | Kontrol kamera di kiri atas scene |
| Exterior / desk / patung / gate | Pilihan Area lain |
| Kualitas Low / Mid / High | Kanan atas, tetap dapat diakses |
| Tim / Briefing / Tampilan / fullscreen | Dock bawah |
| Sudut kamera tambahan, balon, putaran, katalog objek, demo CEO | Tampilan |
| Jadwal otomatis dan percepatan jam dummy | Kontrol simulasi dalam Pekerjaan |

Fullscreen browser mencakup seluruh aplikasi, termasuk menu atas dan panel. Panel CEO dan Tim dapat ditutup, saling menggantikan, dan mengembalikan fokus keyboard. Escape menutup panel bila modal detail tidak sedang aktif. Tab CEO mendukung keyboard panah/Home/End dan relasi ARIA tab/panel.

## Menu yang tidak ditambahkan

Tidak diperlukan menu utama CEO, Rapat, Laporan, Galeri, atau Pengaturan yang berdiri sendiri. Fungsi tersebut sudah mempunyai konteks yang jelas dalam komando, pekerjaan, scene atau avatar. Pencarian global/favorit/multi-workspace tetap ditunda sampai roster dan volume kerja memerlukannya. Integrasi live, ACL, dan resource monitoring tidak ditampilkan sebagai fitur aktif tanpa backend.

## Verifikasi

Suite engine memeriksa aturan Soul dan safeguard yang lama. Suite koordinator memeriksa routing tujuan, prasyarat, transaksi atomik, delegasi sekali, klarifikasi, guard standby, persetujuan manusia, laporan dengan output sumber, fase kedatangan/penerimaan/kembali, fallback tanpa GPU, kegagalan dan restore. Suite scene mengonstruksi Three.js sebenarnya dan memeriksa rute laporan ke lantai 2, penyerahan tablet, callback, dan kembali ke desk, selain patung/gathering/furniture.

Pengujian DOM memeriksa tiga menu atas, Base sebagai beranda, panel sesuai permintaan, rencana/chat/delegasi/laporan/hasil CEO, escaping pesan, chat langsung staf, pencarian/filter, schema, approval, route, katalog objek, briefing/notulen, fokus keyboard, ID unik dan persistence. Pengaturan renderer Low/Mid/High diuji. Pemeriksaan ini bukan visual QA responsif atau pengukuran performa GPU.
