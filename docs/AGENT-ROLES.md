# Rancangan Peran Agent

## Struktur kendali

CEO menjadi koordinator utama tugas dan mendelegasikan pekerjaan ke agent spesialis sebagai rekan sejajar. Commander manusia tetap satu-satunya pihak yang menyetujui credential dan tindakan fatal/berisiko. Orkestrasi backend, antrean persisten, 15 profil Hermes, worker analisis/observasi terbatas, dan workspace Fixer sudah ditambahkan. Batas integrasi production terdapat dalam [HERMES-ORCHESTRATION.md](HERMES-ORCHESTRATION.md); bagian rencana di bawah merupakan keputusan produk, bukan bukti semua akses live tersedia.

Keputusan wawancara: setiap tugas yang didelegasikan CEO menunggu konfirmasi Commander, termasuk tugas baca-saja. Pembacaan pasif untuk menampilkan inventaris/monitor bukan izin menjalankan tugas agent. Konfirmasi tugas tidak menggantikan dua konfirmasi khusus untuk credential atau tindakan berisiko. Penerapan gate untuk seluruh tugas baca-saja masih perlu dicocokkan dengan alur UI/relay.

## Target deployment

Dashboard dan backend orkestrasi akan ditempatkan di CT105 bersama Hermes, sebagai service tersendiri; port dashboard `12801`. Komunikasi antar-VPS menggunakan Tailscale. Akses publik direncanakan melalui Cloudflare Tunnel yang sudah tersedia; Commander akan menyiapkan konfigurasi domain/tunnel di Cloudflare. Deployment dan publikasi belum dilakukan.

## Identitas dan login

Office menggunakan login bawaan dengan pola NOC. Keputusan Commander: Office dan NOC memakai identitas serta username/password yang sama, dengan satu sumber autentikasi dan sekali login untuk mengakses keduanya. Ini kebutuhan target, belum implementasi SSO. Jalur identitas, TOTP/captcha, pertukaran sesi antar-aplikasi, dan logout perlu dipetakan terhadap API NOC yang ada; jangan menduplikasi password atau mengirim token NOC ke browser. Perubahan autentikasi production memerlukan persetujuan Commander sesuai safeguards.

Tahap pertama hanya memiliki satu pengguna manusia: Commander. Ralat ini menggantikan pilihan multiuser pada wawancara; peran Viewer/Operator tidak termasuk tahap pertama. Seluruh konfirmasi tugas dan persetujuan berisiko berada pada Commander.

## Pemisahan divisi

Keputusan Commander terbaru: Hermes CT105 menjadi runtime bersama untuk seluruh agent aplikasi sesuai peran dashboard. Setiap agent memiliki setup tersendiri (persona, scope proyek, skill, safeguard, preset model, dan sesi); worker tidak ditempatkan sebagai runtime terpisah di setiap VPS aplikasi. NOC tetap broker akses infrastruktur dan agent aplikasi melapor langsung kepada CEO. Pemisahan Production, Development/Fixer, dan Release tetap berlaku.

Inspeksi awal CT105 menemukan hanya profil `default`, model `hermes-aftershock`. Setelah instruksi implementasi Commander, 15 profil `dats-*` diprovision terpisah dan diverifikasi melalui API profil Hermes. Adapter worker tetap tanpa tools; observasi dan workspace dibatasi backend. Default Hermes/gateway tidak diubah. Antrean dan delegasi lokal sudah tersedia; akses NOC lengkap dan deployment tetap belum aktif.

- **Production/NOC** menangani pemantauan dan operasi layanan aktif melalui NOC. Semua mutasi melalui rencana CEO Hermes, termasuk tombol kontrol; credential dan aksi berisiko menunggu dua konfirmasi Commander serta safeguard upstream. Login production saat ini terhalang sitekey Turnstile kosong, sehingga kendali live belum diverifikasi.
- **Development** memperbaiki source dan menguji melalui worker di CT105 dengan workspace terpisah per repo. Hasil tugas berupa draft pull request GitHub dengan penjelasan perubahan dan hasil pengujian. Tidak memperoleh sesi NOC, credential production, atau hak deploy. Fixer tetap dibatasi pada repo proyek masing-masing. Ini target implementasi; worker dan pengiriman draft PR belum diaktifkan.
- **Release** menerima hasil Development untuk rencana pembaruan production. Deployment/update bukan pekerjaan otomatis Development; perubahan berisiko memerlukan approval Commander dan verifikasi terpisah. Worker Release belum tersedia.

Alur perbaikan yang dipilih Commander: ambil snapshot/clone source aktual dari production melalui akses NOC yang disetujui → workspace Development terisolasi di CT105 → perbaikan dan pengujian → draft PR GitHub → review serta persetujuan Commander → Release deploy ke production. GitHub tidak boleh diasumsikan sudah sama dengan source yang berjalan; catat identitas snapshot awal dan periksa perubahan production sebelum Release. Snapshot source tidak memberikan akses runtime production kepada fixer.

Kriteria sebelum deployment: tes otomatis dan pemeriksaan fungsi utama aplikasi di staging terisolasi wajib lulus, lalu Commander meninjau hasilnya. Release hanya melakukan rollback otomatis apabila kondisi pemicu, versi pemulihan, serta langkah rollback yang spesifik telah disetujui Commander bersama rencana deployment. Tindakan pemulihan di luar rencana tersebut memerlukan persetujuan baru.

Hermes yang ada di CT105 dipakai sebagai oracle keputusan tanpa tools eksekusi pada adapter dashboard. Kebijakan divisi diperiksa ulang di backend: usulan Development/Release tidak boleh berisi aksi NOC. Lihat [NOC-INTEGRATION.md](NOC-INTEGRATION.md).

Commander telah membuat empat combo 9router: `dashboard-ceo-oracle`, `dashboard-low`, `dashboard-medium`, dan `dashboard-high`; semuanya diisi pada 11 Oktober 2026 dan diuji dengan permintaan sintetis tanpa tools. Ejaan aktual `dashboard-medium` menggantikan salah ketik pada usulan awal. Urutan serta hasil verifikasi tercatat di [MODEL-ROUTING.md](MODEL-ROUTING.md) dan [9ROUTER-VERIFICATION.md](9ROUTER-VERIFICATION.md). Dashboard Office belum memakai combo sebagai worker live. Kebijakan pemanggilan oracle untuk semua keputusan atau hanya eskalasi masih terbuka.

## Antrean worker dan eskalasi — keputusan Commander

- Konfigurasi setiap agent disimpan permanen di Hermes CT105; worker aktif ketika mendapat tugas. Preset agent yang idle dapat diubah tanpa menjalankan tugas.
- Maksimal tiga worker menjalankan tugas bersamaan; tugas berikutnya mengantre. CEO tetap tersedia untuk komunikasi dan pengambilan keputusan. Antrean Node dan batas remote Linux telah diimplementasikan serta diuji.
- Gangguan production mendapat prioritas pada slot worker berikutnya, tanpa menghentikan tugas yang sudah aktif. Prioritas tidak melewati gate konfirmasi Commander.
- CEO memakai konteks tugas/proyek terakhir untuk pesan lanjutan seperti “cek lagi” atau “lanjut perbaiki”. Jika terdapat beberapa kemungkinan target, minta klarifikasi sebelum membentuk delegasi; konteks tidak memperluas izin tugas sebelumnya.
- Permintaan dengan tujuan dan target yang sama ketika tugas masih aktif merujuk ke tugas tersebut dan menampilkan progres, bukan membuat tugas duplikat. Tugas baru untuk pemeriksaan ulang setelah tugas selesai tetap mengikuti gate konfirmasi.
- Pada tahap pertama, pemeriksaan aplikasi dilakukan atas perintah melalui CEO; pemantauan berkala oleh worker belum diaktifkan.
- Setelah restart atau gangguan koneksi, pulihkan antrean, riwayat, serta checkpoint tugas. Lanjutkan tugas terputus secara otomatis dari progres terakhir menggunakan konfirmasi yang masih berlaku, tanpa meminta ulang Commander untuk scope yang sama. Scope baru, persetujuan kedaluwarsa/dicabut, atau aksi berisiko di luar persetujuan sebelumnya memerlukan persetujuan yang sesuai.
- Jika aksi sudah dikirim tetapi hasilnya belum diketahui, periksa kondisi aktual atau status operasi sebelum melanjutkan. Jangan langsung mengirim ulang. Bila status belum dapat dipastikan, tugas menunggu rekonsiliasi dan CEO menangani eskalasinya; jangan menandai berhasil atau mengulangi mutasi secara spekulatif.
- Agent segera mengeskalasi kepada CEO Oracle ketika menyatakan tidak mampu menyelesaikan tugas atau menemui batas kewenangan. Sertakan tujuan, bukti, langkah yang sudah dicoba, dan hambatannya; jangan memperluas akses sendiri.
- CEO menganalisis ulang dan menentukan langkah penyelesaian. Jika belum mampu, CEO meminta analisis tambahan dari agent sesuai bidang: spesialis aplikasi untuk fungsi, NOC untuk infrastruktur, atau Fixer untuk kode, dengan scope masing-masing.
- Maksimal tiga putaran analisis tambahan per masalah. Jika tetap belum selesai, CEO melapor kepada Commander dengan bukti, hambatan, dan pilihan tindakan; batas eskalasi tidak direset hanya karena agent berganti.
- Eskalasi dan analisis tambahan tidak memberikan approval baru atau izin di luar scope. Gate konfirmasi tugas dan persetujuan credential/fatal tetap berlaku. Mekanisme ini telah diimplementasikan untuk worker terbatas; keberhasilan analisis tidak dianggap keberhasilan operasi production.

## Agent spesialis

- **NOC/CVE VPS** — pusat akses dan pemantauan seluruh VPS, termasuk status, inventory, dan jalur SSH yang disafeguard. Agent aplikasi mengajukan kebutuhan infrastruktur melalui NOC; CEO tetap menerima laporan langsung dari setiap agent. NOC adalah broker akses, bukan atasan agent aplikasi.
- **Router — satu agent untuk 9router dan 10router di VPS 101** — menangani kedua layanan dengan satu antrean tugas dan melapor kepada CEO. NOC memantau VPS sebagai pemilik akses infrastruktur; Router menangani layanan sesuai scope yang disetujui. Detail batas tugas, repo, serta tindakan yang boleh dijalankan perlu dipetakan dari dokumentasi sumber sebelum worker diaktifkan. Perubahan credential atau konfigurasi production tetap memerlukan persetujuan Commander.
- **PresKal** — memperbaiki dan menguji source aplikasi PresKal. Production web saat ini terverifikasi berjalan di Proxmox CT104; status dan akses servernya dikelola melalui NOC.
- **TrueNAS** — memantau kesehatan host, pool, kapasitas, disk, share, dan status backup. Mulai dari akses baca-saja; perubahan storage, permission, atau service memerlukan approval Commander.
- **Coding Fixer per repo** — sub-agent di bawah spesialis proyek terkait. PresKal Fixer hanya mengubah dan menguji repo PresKal; pola yang sama berlaku untuk Forex, Crypto, dan Store. Agent induk meninjau hasil dan melaporkannya ke CEO. CEO boleh mendelegasikan langsung pada fixer, tetapi scope repo dan batas aksesnya tetap sama.
- **Forex, Crypto, dan Store** — agent spesialis aplikasi masing-masing setelah source production dan safeguards dipetakan.

Panel NOC, relay lokal, antrean, profil Hermes, analisis/observasi worker terbatas, dan workspace Fixer telah diimplementasikan. Worker Release hanya merencanakan; kontrol VPS, draft PR otomatis, dan deployment belum aktif. Pengujian relay memakai upstream tiruan; keberhasilan inferensi Hermes bukan bukti keberhasilan operasi VPS. Fixer dibatasi pada repo dan verifikasi yang tersedia; deployment live tetap tugas terpisah yang perlu approval Commander.

Kredensial runtime dan sesi tetap di backend NOC/Hermes. Jangan menambahkan secret ke monorepo atau browser. Snapshot source NOC lama masih memuat nilai sensitif; status repo privat tidak menghilangkan sensitivitas riwayat tersebut. Snapshot source tidak memberikan izin untuk menjalankan aksi live.
