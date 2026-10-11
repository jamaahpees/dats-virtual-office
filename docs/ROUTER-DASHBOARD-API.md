# 9router untuk Dashboard Lokal

Status terbaru: chat utama telah berpindah ke `/api/office/plan`, antrean persisten dan worker Hermes. Lihat [HERMES-ORCHESTRATION.md](HERMES-ORCHESTRATION.md) sebagai acuan alur aktif. `/api/router/chat` tetap untuk konsultasi combo; `/api/router/plan` tetap tersedia sebagai planner simulasi kompatibel. Penjelasan chat utama di bawah mencatat tahap integrasi sebelumnya, bukan status worker terbaru.

Chat utama di **CEO → Percakapan** sekarang mengirim pertanyaan ke `dashboard-ceo-oracle`. Model mengembalikan rencana terstruktur yang divalidasi backend dan OfficeCore; semua delegasi menunggu konfirmasi Commander. Kegagalan koneksi ditampilkan tanpa membuat tugas baru. Detail → **Konsultasi combo lain** memungkinkan Commander memilih Low, Medium, atau High untuk pertanyaan tambahan.

Dashboard lokal: `http://127.0.0.1:12801`. Chat utama memakai `POST /api/router/plan` dengan JSON `{ "prompt": "Preskal aman?" }`, combo CEO tetap, dan respons `{reply,steps,model,combo}`. API konsultasi same-origin: `GET /api/router/status` untuk URL/status konfigurasi dan `POST /api/router/chat` dengan JSON `{ "combo": "dashboard-ceo-oracle", "prompt": "..." }`. URL upstream CT101: `https://ct101-router9.tail5b81a0.ts.net/v1` dengan endpoint OpenAI-compatible `/chat/completions`. Browser hanya memanggil API lokal. Backend memakai jalur SSH Tailscale terpin ke CT105 dan membaca kredensial 9router dari konfigurasi Hermes yang sudah ada; token tidak dikirim ke browser atau disimpan di repo.

Jalankan `npm ci`, `npm test`, lalu `npm run dev -- --port 12801`. `.env.local` harus memuat `HERMES_SSH_DOC` dan `HERMES_SSH_HOSTKEY_SHA256` seperti adapter CT105 sebelumnya. Endpoint hanya menerima host loopback, Origin sama, empat combo tetap, pesan maksimal 4.000 karakter, dan maksimal 12 permintaan per menit per klien. Model tidak memiliki tools. Endpoint plan hanya menghasilkan usulan; tombol Delegasikan mencatat tugas melalui OfficeCore. Sebelum memublikasikan dashboard lewat Cloudflare Tunnel, tambahkan autentikasi Commander pada endpoint ini; batas loopback sengaja menolak host publik.

## Perilaku dan safeguard

- Pesan biasa memakai Oracle terstruktur, bukan planner kata kunci. Perintah `/` serta demo lokal tetap memakai alur simulasi existing.
- Backend dan core memvalidasi whitelist skill, schema, batas parameter, dan urutan dependensi (maksimal enam langkah). Resolusi staf memakai kewenangan Soul; model tidak dapat mengaktifkan standby, menyetujui, mengubah policy, menjalankan shell, atau mengeksekusi transaksi.
- “Preskal aman?” termasuk typo tanda baca berarti pemeriksaan operasional read-only melalui `application_health`, target `preskal` (CT104), bukan heartbeat HR. Cakupan yang dipilih Commander: akses aplikasi, service, error, dependensi. Audit keamanan/CVE terpisah.
- Worker aplikasi lintas repo belum tersedia. Setelah konfirmasi, tugas eksternal tercatat `blocked` dengan penanggung jawab target dan pesan hambatan yang terhubung task; tidak membuat run, artifact, atau klaim sehat. CEO menyimpan koordinasinya tanpa menambah slot avatar. Skill kantor tetap simulasi. Approval simulasi tidak berlaku untuk production.
- Balasan terhubung pesan sumber dan idempotent; pembatalan tidak dapat dipulihkan oleh balasan ulang. Teks model di-escape dan tidak menjadi instruksi eksekusi.
- Setiap konsultasi mengirim prompt terakhir beserta instruksi tetap. Histori percakapan, isi repo, inventory NOC, credential, dan snapshot kantor tidak otomatis disertakan. Jika diperlukan, tuliskan konteks yang relevan tanpa secret pada pertanyaan.
- Maksimal dua konsultasi berlangsung bersamaan di seluruh server lokal; batas 12/menit dihitung per IP loopback dan kembali kosong saat server dimulai ulang. Body JSON dibatasi 8 KiB, jawaban 12.000 karakter, dan permintaan upstream memakai `max_tokens: 900`.
- Batas tunggu upstream 70 detik, deadline proses remote 80 detik, kanal SSH 90 detik, proses adapter lokal 95 detik, dan chat utama 100 detik. Gangguan dapat menghasilkan HTTP 429, 502, 503, atau 504 dengan pesan aman; tidak ada delegasi otomatis saat model gagal.
- `GET /api/router/status` menunjukkan konfigurasi dan combo yang diizinkan. Nilai `configured` hanya memeriksa keberadaan variabel konfigurasi, bukan membuktikan CT105, CT101, atau model sedang sehat.

## Pemeriksaan manual

Muat ulang dashboard setelah perubahan source. Buka **CEO → Percakapan**, kirim pertanyaan singkat, lalu pastikan status menunggu berakhir dan balasan berlabel model muncul. Jika gagal, baca status kegagalan di panel. Pemeriksaan API atau DOM saja tidak membuktikan chat bekerja di browser; catat pengujian browser secara terpisah.

## Hasil pemeriksaan 11 Oktober 2026

Lima subagent menangani chat/state CEO, adapter API, UI panel, regresi/browser, dan dokumentasi/safeguard. `npm test` gabungan lulus, termasuk balasan model, error HTTP/JSON/jawaban kosong/jaringan, pemulihan form, escaping, tautan pesan sumber, pengiriman ganda, dan larangan menghasilkan task/approval dari teks model.

Chrome desktop 1366×900 dan mobile 390×844 lulus dengan backend model tiruan terisolasi, tanpa error JavaScript halaman. Bukti visual lokal: `logs/ceo-browser-success.png`, `logs/ceo-browser-error.png`, dan `logs/ceo-browser-mobile.png`. WebGL memakai SwiftShader; performa GPU fisik dan timeout panjang belum diukur. Koneksi live diperiksa terpisah setelah restart port 12801: `dashboard-ceo-oracle` mengembalikan HTTP 200, model `gpt-6.1-sol`, jawaban `OK` untuk prompt sintetis singkat.

## Verifikasi delegasi Oracle

`npm test` lulus setelah integrasi, termasuk 11 tes Oracle baru, API planner, UI, guard, dan lifecycle existing. Uji live `POST /api/router/plan` untuk `preskal aman}` mengembalikan HTTP 200, model `gpt-6.1-sol`, dan satu langkah `application_health` target `preskal`. Ini membuktikan interpretasi dan pembuatan usulan, bukan pemeriksaan production. QA Chrome sebelumnya menguji versi chat advisory; rendering browser versi planner belum diperiksa ulang.
