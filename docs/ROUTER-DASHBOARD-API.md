# 9router untuk Dashboard Lokal

Status terbaru: chat/delegasi CEO menggunakan `/api/office/plan`, ruang diskusi memakai `/api/office/discussion`, antrean persisten, dan worker Hermes. Lihat [HERMES-ORCHESTRATION.md](HERMES-ORCHESTRATION.md) sebagai acuan alur aktif. `/api/router/chat` tetap sebagai konsultasi combo terpisah; endpoint ini bukan jalur CEO atau delegasi.

Chat dan delegasi utama di **CEO → Percakapan** memakai `POST /api/office/plan`; diskusi advisory memakai `POST /api/office/discussion`. Keduanya berjalan lewat Hermes dan tetap melalui guard backend. Semua delegasi menunggu konfirmasi Commander. **Konsultasi combo lain** adalah fitur terpisah dan tidak membuat task.

Dashboard lokal: `http://127.0.0.1:12801`. Uji konsultasi mandiri memakai `GET /api/router/status` dan `POST /api/router/chat` dengan JSON `{ "combo": "dashboard-low", "prompt": "..." }`. Chat memakai profil Hermes Router aktif dengan tools mati. Endpoint kompatibilitas `POST /api/router/plan` memakai Oracle Hermes dan memvalidasi rencana, tetapi chat CEO utama memakai `/api/office/plan`. Browser tidak mengakses provider langsung atau menerima credential.

Jalankan `npm ci`, `npm test`, lalu `npm run dev -- --port 12801`. Untuk akses dari perangkat Tailnet, gunakan `npm run dev -- --host <IP-Tailscale> --port 12801`; server menolak Host publik dan peer bukan Tailnet. `.env.local` harus memuat `HERMES_SSH_DOC` dan `HERMES_SSH_HOSTKEY_SHA256` untuk bridge Hermes CT105. Endpoint memakai Origin sama, empat combo tetap, pesan maksimal 4.000 karakter, dan maksimal 12 permintaan per menit per klien. Model tidak memiliki tools. Endpoint plan hanya menghasilkan usulan; tombol Delegasikan mencatat tugas melalui OfficeCore.

## Perilaku dan safeguard

- Pesan biasa memakai Oracle terstruktur, bukan planner kata kunci. Perintah `/` serta demo lokal tetap memakai alur simulasi existing.
- Backend dan core memvalidasi whitelist skill, schema, batas parameter, dan urutan dependensi (maksimal enam langkah). Resolusi staf memakai kewenangan Soul; model tidak dapat mengaktifkan standby, menyetujui, mengubah policy, menjalankan shell, atau mengeksekusi transaksi.
- “Preskal aman?” termasuk typo tanda baca berarti pemeriksaan operasional read-only melalui `application_health`, target `preskal` (CT104), bukan heartbeat HR. Cakupan yang dipilih Commander: akses aplikasi, service, error, dependensi. Audit keamanan/CVE terpisah.
- Worker aplikasi lintas repo belum tersedia. Setelah konfirmasi, tugas eksternal tercatat `blocked` dengan penanggung jawab target dan pesan hambatan yang terhubung task; tidak membuat run, artifact, atau klaim sehat. CEO menyimpan koordinasinya tanpa menambah slot avatar. Skill kantor tetap simulasi. Approval simulasi tidak berlaku untuk production.
- Balasan terhubung pesan sumber dan idempotent; pembatalan tidak dapat dipulihkan oleh balasan ulang. Teks model di-escape dan tidak menjadi instruksi eksekusi.
- Setiap konsultasi mengirim prompt terakhir beserta instruksi tetap. Histori percakapan, isi repo, inventory NOC, credential, dan snapshot kantor tidak otomatis disertakan. Jika diperlukan, tuliskan konteks yang relevan tanpa secret pada pertanyaan.
- Maksimal dua konsultasi berlangsung bersamaan di seluruh server lokal; batas 12/menit dihitung per IP loopback dan kembali kosong saat server dimulai ulang. Body JSON dibatasi 8 KiB dan jawaban 12.000 karakter. Batas token saat ini berasal dari pemanggilan Hermes: 2.600 untuk chat Router dan 2.400 untuk planner Oracle.
- Batas runtime saat ini berbeda per adapter: sesi Factory chat mempunyai budget AIAgent 95 detik, sesi planner 85 detik; remote alarm 120 detik, SSH 130 detik, dan proses lokal 135 detik. Ini batas lapisan transport, bukan jaminan waktu respons. Gangguan dapat menghasilkan HTTP 429, 502, 503, atau 504; tidak ada delegasi otomatis saat model gagal. Rujuk `scripts/hermes-factory-ssh.py`, `scripts/hermes-worker-ssh.py`, `scripts/factory-worker.cjs`, dan `scripts/hermes-workers.cjs` bila nilai berubah.
- `GET /api/router/status` menunjukkan konfigurasi dan combo yang diizinkan. Nilai `configured` hanya memeriksa keberadaan variabel konfigurasi, bukan membuktikan CT105, CT101, atau model sedang sehat.

## Pemeriksaan manual

Muat ulang dashboard setelah perubahan source. Buka **CEO → Percakapan**, kirim pertanyaan singkat, lalu pastikan status menunggu berakhir dan balasan berlabel model muncul. Jika gagal, baca status kegagalan di panel. Pemeriksaan API atau DOM saja tidak membuktikan chat bekerja di browser; catat pengujian browser secara terpisah.

## Hasil pemeriksaan historis — 11 Oktober 2026

Catatan ini mendokumentasikan pekerjaan dan hasil sebelum Router Advisor dipindahkan ke Hermes; bukan bukti implementasi saat ini. Pekerjaan saat itu dibagi ke lima subagent. `npm test` gabungan dilaporkan lulus, termasuk error HTTP/JSON/jawaban kosong/jaringan, pemulihan form, escaping, tautan pesan sumber, pengiriman ganda, dan larangan menghasilkan task/approval dari teks model.

QA Chrome desktop 1366×900 dan mobile 390×844 sebelumnya memakai backend model tiruan; WebGL memakai SwiftShader. Catatan live di bawah juga berasal dari adapter sebelum migrasi. Semua hasil itu historis dan perlu diuji ulang untuk jalur Hermes aktif; jangan dianggap sebagai status live sekarang.

## Verifikasi planner historis

Sebelum migrasi, uji live `POST /api/router/plan` untuk `preskal aman}` dilaporkan mengembalikan satu usulan `application_health` target `preskal`. Itu hanya membuktikan respons planner pada saat pengujian, bukan kondisi production. Jalur tersebut bukan pemanggilan Router langsung lagi; gunakan hasil tes terbaru di laporan kerja untuk status verifikasi saat ini.

## Verifikasi migrasi Hermes — 13 Oktober 2026

`npm ci`, `npm test`, dan `git diff --check` lulus. Smoke lokal mendapatkan HTTP 200 untuk halaman dashboard dan status Router mengiklankan empat combo melalui Hermes. Status `configured: true` hanya berarti variabel bridge ada; model live, CT105, dan browser visual tidak diuji pada pemeriksaan ini. Tes adapter memakai transport tiruan.
