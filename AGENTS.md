# DATS Virtual Office — instruksi untuk Codex

Baca README.md, docs/LANJUTKAN-DI-CODEX.md, docs/REVIEW-STRUKTUR-MENU.md, dan bagian 16 docs/DATS-OFFICE-BLUEPRINT.md. Bagian V2/V3 adalah riwayat; keputusan V4 di bawah menjadi acuan terbaru.

Proyek ini HTML/CSS/JavaScript buildless dengan Three.js 0.128.0 yang sudah divendor. Folder dist/ adalah source aplikasi yang diedit langsung. Tidak perlu migrasi framework untuk memperbaiki UI. Jalankan npm ci, npm test, dan npm run dev.

## Keputusan produk

- Base menjadi halaman awal dan memenuhi layar di bawah menu atas Base / Tim / Pekerjaan.
- CEO menjadi pintu komunikasi/delegasi utama; chat dan tugas langsung staf tetap tersedia.
- Exterior DATS adalah kantor. Tidak ada interior HQ atau ruangan tambahan.
- CEO tetap di lantai 2 tengah, lengkap dengan desk, floating TV dan panel holografik.
- Semua karyawan memakai avatar manusia. Nama Soul adalah codename. Jangan memasukkan kembali model karyawan Craniamon/Omegamon/Alphamon. Delapan statue Digimon tetap menjadi dekorasi sepanjang pagar lantai 2.
- Palet navy/graphite/slate dengan aksen cyan/amber; jangan kembali menjadi dominan putih.
- Pertahankan Low / Mid / High, gathering dengan jarak rapi, furniture interaktif, balon dan akses alternatif HTML.
- Panel Tim dan CEO dibuka saat diperlukan, dapat ditutup dan bisa digunakan lewat keyboard. Hindari sidebar permanen yang menyempitkan base.

## Soul Core dan sumber kebenaran

OfficeCore memiliki state kanonik task/run/approval/request/report/meeting/chat/job/artifact/event. UI dan scene membaca snapshot yang sama. Jangan membuat counter atau hasil kerja palsu pada layer visual.

Validasi whitelist, schema parameter, hard limits, otonomi, rate limit, standby/suspend, fingerprint/expiry approval, dependency dan cancellation tetap wajib. CEO boleh memperketat otonomi dan mendelegasikan; hanya Commander manusia yang menyetujui aksi berisiko. Standby tidak diaktifkan diam-diam. Persona berasal dari Soul pada office-config.json.

Delegasi CEO atomik dan tidak boleh diproses dua kali. Laporan harus terhubung ke task/output sumber. Gerak menuju CEO dan kembali memakai spine tangga existing. Callback kedatangan hanya memajukan fase laporan, bukan menyelesaikan task teknis. Pertahankan fallback data link saat WebGL tidak tersedia.

Semua tindakan masih simulasi lokal. Jangan mengklaim LLM, harga/berita live, eksekusi server, transaksi nyata atau posting sosial sudah aktif. Secret adapter live disimpan di backend, bukan browser. Approval dummy bukan otorisasi produksi.

## Peta kode

- dist/index.html, style.css: layout, top bar, panel dan responsif.
- dist/app.js: UI, CEO/staf, formulir dan routing.
- dist/office-core.js: Soul policy, lifecycle, koordinator deterministik.
- dist/viewer.js: renderer, kamera, quality, pemilihan objek dan balon.
- dist/assets/office.js: manusia, furniture, rute, animasi, callback laporan.
- dist/assets/base.js, statues.js, quality.js: exterior, patung, profile render.
- dist/assets/office-config.json: Soul, agen, skill, safeguard, jadwal.
- tests/: guards, koordinator, geometri/rute, kualitas dan DOM.

Jalankan pemeriksaan yang sesuai perubahan dan catat hasilnya. Geometri/DOM bukan bukti rendering WebGL atau performa GPU; lakukan QA browser bila lingkungan mendukung. Pertahankan timezone Asia/Makassar serta compatibility localStorage dats-office-v2, atau buat migrasi eksplisit jika schema berubah.

Kerjakan bertahap sesuai permintaan pengguna. Paket lokal ini tidak terikat remote Git atau deployment otomatis. Jangan mengaktifkan backend live atau mengubah publikasi hanya karena membuka proyek ini.
