# Perintah implementasi masjid dan animasi salat — DATS

Status: spesifikasi/perintah untuk AI pengembang. Aset 3D, scene masjid dan integrasi jadwal salat belum dibuat dalam paket ini.

Tambahkan fasilitas masjid 3D dan aktivitas salat karyawan pada dashboard DATS Virtual Office. Implementasikan dengan mengikuti struktur source, scene, dan sistem animasi yang sudah tersedia. Baca AGENTS.md dan dokumentasi proyek sebelum mengedit.

## 1. Penempatan masjid

Letakkan masjid di **lantai dua, sisi kanan base**, berdasarkan arah kanan pada kamera utama/default dashboard. Periksa koordinat scene sebelum menentukan posisi; jangan menganggap sumbu X positif selalu berarti sisi kanan tampilan.

Sesuaikan ukuran dengan ruang yang tersedia. Sisakan koridor menuju tangga, akses ruang CEO, dan jalur karyawan. Jangan menimpa furnitur atau menghalangi akses existing. Buat pintu masuk menghadap koridor lantai dua agar alur berjalan masuk akal.

Masjid harus menjadi bagian dari bangunan kantor, dengan lantai dan fondasi yang menempel pada platform lantai dua. Tambahkan pembatas atau railing pada sisi yang berbatasan dengan tepi lantai.

## 2. Arah desain

Gunakan gaya **masjid Arab yang elegan, dengan detail geometris Islam dan sentuhan futuristik ringan** agar sesuai dengan DATS.

Palet utama: sandstone, krem hangat, emerald gelap, turquoise, serta aksen brass atau emas matte. Batasi warna putih polos. Gunakan pencahayaan hangat, material batu halus, kayu gelap, dan kaca berwarna lembut.

Proporsi arsitektur harus terasa sebagai masjid yang utuh, bukan sekadar kubah diletakkan di atas kotak. Bentuk harus tetap terbaca pada kamera isometrik dan kualitas grafis rendah.

## 3. Aset eksterior lengkap

Buat kelompok aset modular yang mencakup kubah utama dengan drum penyangga, ornamen puncak sederhana, dua menara ramping yang proporsional, parapet dekoratif, serta pintu masuk berlengkung.

Tambahkan pilar, arcade pendek pada teras, panel pola geometris, jendela lengkung dengan kisi mashrabiya, pintu kayu berornamen, lampu lentera Arab, dan papan nama “Masjid DATS”.

Sediakan teras transisi, rak sepatu, bangku kecil, planter, serta pencahayaan lantai yang memperjelas pintu masuk. Menara dan kubah tidak boleh mendominasi seluruh base atau menghalangi pandangan ke CEO.

Gunakan ornamen geometris yang rapi. Jangan menghasilkan tulisan Arab atau kaligrafi acak yang terlihat seperti teks asli.

## 4. Aset interior lengkap

Interior harus mencakup ruang salat utama, mihrab sebagai penanda arah kiblat, mimbar kayu berukuran proporsional, karpet dengan garis saf yang jelas, dan posisi imam di depan saf.

Tambahkan chandelier atau lampu gantung bergaya Arab, lampu dinding, panel dekoratif, rak mushaf, beberapa rehal, jam dinding, serta panel digital waktu salat.

Buat area wudu kecil yang terpisah dari karpet: keran, tempat duduk rendah, lantai bertekstur antiselip, saluran drainase, dan pembatas visual. Hubungkan area wudu ke pintu masuk dengan jalur yang tidak memotong saf.

Sediakan ruang sirkulasi, area melepas alas kaki, dan tempat menunggu. Gunakan detail seperlunya agar interior terbaca dari kamera dashboard.

## 5. Transparansi dan visibilitas

Sediakan tiga mode tampilan:

- **Normal:** bangunan utuh.
- **Transparan:** atap, kubah, dan dinding penghalang menjadi semi-transparan.
- **Interior:** atap disembunyikan dan bagian dinding tertentu dipotong secara visual.

Ketika karyawan masuk atau masjid dipilih, gunakan mode transparan secara otomatis jika pengaturan tersebut aktif. Kembalikan mode sesuai pilihan pengguna setelah fokus berakhir.

Gunakan transisi opacity yang halus. Pertahankan lantai, karpet, karakter, dan penanda jalur agar tetap terlihat jelas. Tangani depth sorting dan bayangan material transparan agar tidak berkedip atau membuat karakter menghilang.

## 6. Waktu Makassar dan jadwal salat

Jam dashboard menggunakan **Asia/Makassar, WITA, GMT+8**, termasuk tanggal dan pergantian hari.

Jadwal Subuh, Zuhur, Asar, Magrib, dan Isya harus mengikuti **lokasi yang dikonfigurasi**, bukan ditentukan hanya dari zona waktu. Zona Asia/Makassar tidak otomatis berarti koordinat Kota Makassar.

Gunakan lokasi kantor yang sudah tersimpan jika tersedia. Jika belum ada, sediakan pengaturan kota atau koordinat. Tampilkan status “Lokasi jadwal salat belum diatur” sampai informasi tersedia; jangan mengarang jadwal.

Gunakan sumber jadwal atau metode perhitungan yang dapat diverifikasi. Simpan sumber, tanggal, lokasi, metode bila relevan, dan waktu pembaruan. Cache jadwal harian dan perbarui saat tanggal lokal berganti.

Jika pengambilan jadwal gagal, jangan menampilkan jadwal kemarin sebagai jadwal hari ini. Tampilkan status kegagalan secara jelas dan gunakan fallback hanya jika tersedia metode lokal yang sudah dikonfigurasi.

Jika orientasi geografis scene belum ditentukan, jadikan orientasi mihrab sebagai pengaturan visual. Jangan mengklaim arah kiblat geografis akurat tanpa lokasi serta orientasi utara yang benar.

## 7. Animasi salat karyawan

Buat alur visual: menyelesaikan gesture saat ini → berjalan menuju masjid → melepas alas kaki secara sederhana → wudu bila animasinya tersedia → masuk → mengambil posisi saf → salat → keluar → kembali ke posisi kantor.

Gerakan salat harus tenang dan menghormati aktivitas ibadah, mencakup berdiri, takbir, rukuk, iktidal, sujud, duduk, dan salam. Susun urutan serta jumlah rakaat sesuai salat yang dipilih; verifikasi sebelum mengimplementasikan koreografi. Jangan mengacak pose atau memakai animasi tarian sebagai pengganti.

Jika rig belum mendukung gerakan lengkap, gunakan animasi sederhana yang layak dan tandai keterbatasannya. Hindari tubuh menembus lantai, lutut melipat terbalik, atau karakter saling bertabrakan.

Tentukan slot imam dan saf dengan jarak yang konsisten. Masukkan karakter bertahap agar tidak menumpuk di pintu. Jika jumlah agent melebihi kapasitas, gunakan kelompok visual terbatas atau perwakilan karyawan.

Partisipasi diatur per karakter. Jangan menyimpulkan agama dari nama atau persona agent.

## 8. Animasi tidak boleh menunda task

Seluruh aktivitas masjid adalah **lapisan visual**, terpisah dari eksekusi agent.

Task tetap dapat dimulai, berjalan, selesai, dan menghasilkan laporan ketika karakter sedang berjalan atau salat. Jangan mem-pause worker, menunda API, mengunci profil Hermes, atau menunggu animasi selesai untuk melanjutkan pekerjaan.

Pisahkan status pekerjaan dari aktivitas karakter. Contoh: “Task: berjalan” dan “Aktivitas visual: salat”. Badge selesai dan hasil pekerjaan harus langsung tersedia walaupun gesture laporan belum dimainkan.

Gunakan antrean animasi existing. Animasi laporan yang menumpuk boleh diringkas atau dilewati sesuai aturan freshness. Tidak boleh ada callback gerakan yang menyetujui atau menyelesaikan task backend.

## 9. Event, deduplikasi, dan pemulihan

Buat event visual waktu salat yang terikat pada tanggal lokal, nama salat, lokasi jadwal, dan karakter. Gunakan kunci deduplikasi agar polling atau refresh tidak memicu aktivitas berulang.

Jika dashboard dibuka setelah waktu salat lewat, jangan memainkan seluruh aktivitas yang terlewat. Terapkan jendela pemicu yang dapat dikonfigurasi; di luar jendela itu cukup tampilkan keadaan dan jadwal terbaru.

Saat tab tersembunyi, hentikan rendering yang tidak diperlukan. Saat kembali aktif, rekonsiliasi waktu serta state visual tanpa mengulang perjalanan lama.

Jangan menggunakan model AI untuk mengecek jam setiap menit. Pemicu waktu dan pengaturan antrean harus deterministik.

## 10. Pengaturan dashboard

Tambahkan panel pengaturan ringkas untuk lokasi jadwal, sumber/metode, partisipasi karakter, kapasitas jamaah visual, mode transparansi, serta aktif/nonaktif animasi salat.

Tambahkan pilihan “Ikuti waktu nyata” dan “Pratinjau animasi”. Mode pratinjau harus diberi label jelas dan tidak mengubah jadwal sebenarnya.

Audio azan bersifat opsional, **default nonaktif**, dengan kontrol volume. Jangan memutar suara otomatis sebelum pengguna mengaktifkannya.

Tampilkan salat berikutnya, waktu WITA, dan countdown secara ringkas. Jangan membuat panel besar yang menutupi base.

## 11. Performa dan penerimaan hasil

Gunakan geometry bersama, material bersama, instancing untuk elemen berulang, serta detail bertingkat. Mode Low mengurangi ornamen, bayangan, dan jumlah karakter yang dianimasikan bersamaan.

Hindari membuat 100 karakter bergerak bersamaan menuju masjid. Jangan menambahkan render loop kedua atau melakukan pemuatan aset berat pada setiap event.

Verifikasi posisi lantai dua kanan, jalur masuk, kapasitas saf, transparansi, gerakan karakter, pergantian tanggal WITA, deduplikasi event, dan fallback jadwal. Pastikan task backend tetap berjalan ketika animasi dimatikan, tab ditutup, atau WebGL gagal.

Implementasikan pada scene existing dan lakukan QA visual dari kamera utama serta close-up interior. Laporkan aset yang dibuat, file yang berubah, hasil pengujian, dan keterbatasan yang masih tersisa.

## Catatan integrasi paket

Gunakan `ANIMASI-NONBLOCKING-WITA.md` sebagai dasar pemisahan state backend dan animasi.
Modul `src/office-animation.js` saat ini belum memiliki gesture/state machine salat: tambahkan dukungannya
bersama renderer, jalur masuk, slot saf dan scheduler visual saat implementasi. Jangan memasukkan
event ibadah visual sebagai pekerjaan berbayar dalam antrean worker Hermes atau daftar 122 event task.

Koreografi salat memerlukan state visual tersendiri yang terikat event jadwal. Freshness event masuk
berbeda dari durasi koreografi yang sudah dimulai: aturan stale event tidak boleh memotong setiap pose
hanya karena aktivitas berlangsung lebih dari 15 detik. Pertahankan backlog bounded dan kebijakan
rekonsiliasi saat tab kembali aktif. Task nyata tetap tidak bergantung pada state visual ini.
