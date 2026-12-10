# Pemulihan tahap lokal

Lifecycle/database/approval belum dimigrasikan. Runtime development baru telah dipasang pada host LAN; Hermes CT105 lama tidak diubah. Jangan menghapus home, profil, session atau secret saat rollback.

Untuk kembali ke runtime sebelumnya, hentikan server lokal, tinjau backup privat `.env.local` sebelum setup LAN, lalu pulihkan hanya variabel transport/doc/key/pin/native API yang sesuai. Kosongkan adapter native bila runtime lama tidak mendukungnya. Jangan memulihkan state task lama atau menjalankan dua dispatcher. Service development baru dapat dihentikan dengan `systemctl stop dats-hermes-gateway.service` jika tidak dipakai; jangan menghentikan service CT105. Backup credential remote disimpan privat saat nilainya berubah, bukan dalam Git.

1. Hentikan dev server. Jika diagnostik tidak diperlukan, kosongkan tiga variabel adapter baru; jangan menghapus env credential lain.
2. Untuk membatalkan integrasi source, tinjau diff **hanya tahap Hermes ecosystem**: native gateway import/wiring, validator/collector baru, test runner/check additions dan dokumentasi. Jangan memakai `git reset --hard`, `git clean`, atau restore seluruh file yang berisi perubahan pengguna.
3. Pertahankan `logs/office-runtime`, histori Factory/chat, `.env.local`, konfigurasi host key dan semua data produksi. Source belum mengubah schema state existing.
4. Jalankan `npm test` setelah perubahan terpilih. Legacy DATS tetap owner task; jangan memulai dispatcher lain saat pemulihan.

Rollback cutover native di masa depan harus menggunakan snapshot ID, drain/fencing dan rekonsiliasi efek eksternal. Menghidupkan scheduler lama begitu saja setelah timeout bukan strategi rollback yang aman.

## Advisory native dan recovery binding

1. Sebelum mematikan opt-in, rekonsiliasi request aktif melalui status/stop; tunggu terminal jika layanan terjangkau. Hentikan DATS lokal lalu set `HEP_NATIVE_ADVISORY=false` untuk jalur legacy. Mematikan flag tidak otomatis menghentikan run Hermes. Jangan mengirim ulang diskusi native sebagai task legacy.
2. Pertahankan direktori `logs/hermes-native-advisory/` (atau `<officeOptions.directory>/native-advisory/` pada directory override), khususnya `bindings.json`, namespace, owner/request ID, payload, fingerprint/idempotency key, session ID dan run ID. Jangan reset ledger untuk melewati error; replay memakai ID/payload asli. Reservation tanpa receipt berusia 23 jam memerlukan rekonsiliasi manual dengan runtime Hermes.
3. Lock utama `bindings.lock` dapat direcover otomatis hanya untuk PID pada host sama yang terbukti mati. Lock hidup, host berbeda, metadata rusak atau token pengganti tetap fail-closed. Jangan menghapus lock hidup.
4. Jika crash meninggalkan `bindings-acquire.lock`, hentikan semua instance DATS yang memakai direktori tersebut. Operator harus memeriksa host/PID lock utama, supervisor/service dan proses initializer; guard tidak punya metadata pemilik. Jika tidak dapat membuktikan tidak ada pemilik/initializer aktif, biarkan 503 dan selidiki. Setelah terbukti aman, backup privat direktori dan pindahkan **hanya guard acquisition** ke arsip privat, lalu start satu instance. Jangan menghapus ledger atau mengarang receipt native.
5. Periksa status request lama sebelum membuat diskusi baru. Uji auth, replay dan stop setelah recovery. Prosedur manual acquisition-guard belum diuji sebagai simulasi crash end-to-end; regresi dead-PID dan competing-lock sudah diuji.

Event reader/epoch/buffer bersifat sementara dan dibersihkan saat gateway close. Setelah restart, cursor lama memicu `reconcile:true`; jangan mengembalikan ring lama sebagai status authoritative. Native SSE konsumtif tidak menjanjikan event replay. Kehilangan progress/404 transport harus dipulihkan dengan GET snapshot binding lama, bukan model turn baru. Mematikan pembacaan events di UI tetap memungkinkan snapshot polling. E15 memverifikasi cursor reset serta session dua giliran setelah restart DATS lokal; restart layanan Hermes sendiri belum termasuk canary.
