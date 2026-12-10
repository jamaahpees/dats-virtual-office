# Dashboard, NOC, dan CEO Hermes

## Jalur kendali

Browser dashboard → relay Node lokal → NOC Tencent melalui Tailscale. CEO Hermes yang sudah ada di CT105 Aftershock memberi usulan melalui SSH/Tailscale. Adapter menjalankan inferensi Hermes dengan **tools kosong**, tanpa memuat memory/Soul/AGENTS production atau menyalakan gateway baru. Provider dan model memakai setup Hermes CT105; credential provider tetap di sana.

Panel **NOC** tersedia di bar atas dan melalui **CEO → NOC live**. Chat CEO utama kini memakai orkestrasi terpisah melalui `/api/office/plan`; demo kantor existing tetap simulasi. Lihat [HERMES-ORCHESTRATION.md](HERMES-ORCHESTRATION.md). Perintah bahasa alami untuk NOC memakai formulir CEO dalam panel NOC, dengan pilihan divisi yang eksplisit. Hermes menyusun maksimum satu usulan terstruktur per permintaan; relay memvalidasi ulang aksi dan target terhadap whitelist serta inventaris aktual. Respons model tidak langsung menjalankan shell.

## Menjalankan lokal

```powershell
npm ci
npm test
npm run dev
```

Gunakan port lain bila diperlukan: `npm run dev -- --port 12802`. Server mengikat `127.0.0.1`; konfigurasi backend dibaca dari `.env.local` yang diabaikan Git. `.env.example` berisi contoh tanpa credential. Browser tidak dapat mengganti URL upstream. `NOC_BASE_URL` menerima origin Tailscale IPv4 atau loopback saja.

Sesi pengembangan saat ini memakai `http://127.0.0.1:12801`. Jalur Tailscale menghubungkan backend lokal ke VPS; server dashboard sendiri belum dipublikasikan ke tailnet atau internet.

Konfigurasi lokal mesin ini menunjuk NOC Tencent melalui `NOC_BASE_URL` dan dokumen SSH CT105 di luar repository. `.env.local` juga menyimpan path key dan pin host untuk bridge Hermes serta target Observer yang sudah tervalidasi lokal. `HERMES_SSH_HOSTKEY_SHA256` mengunci identitas host sebelum autentikasi. Python dengan Paramiko diperlukan untuk adapter; tidak perlu Hermes kedua di PC. NOC login menggunakan autentikasi interaktif relay; jangan menyalin `.env` backend NOC, password, key SSH, token sesi, atau secret ke source/browser.

Login panel menggunakan password, TOTP, dan Turnstile NOC. Token sesi upstream/trusted-device tidak dikirim ke browser. Cookie relay bersifat HttpOnly/SameSite Strict; CSRF dan pemeriksaan Origin melindungi mutasi dan handshake WebSocket. Turnstile harus mendukung hostname lokal yang digunakan; perubahan konfigurasi upstream memerlukan keputusan Commander. Jangan melewati autentikasi. Backend ini belum disiapkan sebagai server publik.

**Hambatan login saat ini:** konfigurasi publik NOC mengembalikan `captcha_enabled: true`, tetapi endpoint Turnstile tidak menyediakan sitekey. Panel menahan login sampai konfigurasi upstream lengkap. Perbaikan autentikasi production memerlukan keputusan Commander; pekerjaan lokal ini tidak mengubah atau melewati safeguard tersebut.

## Divisi dan approval

- **Production/NOC:** inventaris, monitor, metrik, pemeriksaan CVE, keputusan, rencana/apply AI NOC, serta enrollment kunci dan terminal yang dikendalikan Commander.
- **Development:** rencana perbaikan source dan tes; tidak mewarisi akses VPS atau operasi NOC. Worker Coding Fixer per repo belum diaktifkan.
- **Release:** rencana update production/handoff hasil Development; deployment otomatis belum tersedia. Perubahan berisiko wajib keputusan Commander terpisah.

Semua operasi perubahan wajib memiliki rencana CEO Hermes, termasuk tindakan melalui tombol kontrol NOC. Tombol meminta review Hermes atas metadata operasi; body/perintah dan judul bebas tidak dikirim untuk review tersebut. Bila Hermes menolak, meminta klarifikasi, atau tidak tersedia, operasi tidak diteruskan. Pemeriksaan baca-saja untuk inventaris dan monitor tidak memerlukan rencana.

Operasi credential, keputusan, apply, dan terminal meminta dua konfirmasi Commander, termasuk frasa `SAYA TAHU RISIKO`. Commander meninjau operasi dan parameter aslinya; keputusan model bukan approval manusia. Rencana berlaku lima menit. Approval berlaku paling lama dua menit, terikat ke sesi, rencana, node, rute, dan parameter, lalu habis sekali pakai. Relay tidak meneruskan approval simulasi `OfficeCore`.

Terminal menerima satu baris perintah per approval. Koneksi hanya untuk node yang disetujui; broadcast/input bebas ditolak. Protokol NOC tidak menyediakan exit status per perintah, sehingga laporan `sent` hanya berarti input diteruskan. Jangan menganggapnya bukti keberhasilan teknis.

## Hasil, gangguan, dan verifikasi

**Laporan CEO** membaca rencana/hasil kanonik dari relay. `responded` berarti NOC mengembalikan respons; periksa `ok`, `outcome`, dan hasil per langkah. Timeout perubahan ditandai `unknown` dan tidak diulang otomatis. Periksa NOC sebelum mengajukan ulang. GET CVE/metrik/key-status dapat melakukan pemeriksaan SSH baca-saja. Status inventaris dibedakan dari sampel monitor dan waktu penerimaan.

Sesi, rencana, approval, serta hasil disimpan dalam memori relay; restart/logout membatalkannya. Audit operasi tersimpan lokal di `logs/noc-audit.jsonl`, tanpa password/token/body perintah. UI tidak memasukkan hasil NOC ke counter simulasi atau localStorage. Gateway Hermes CT105, jaringan VPS, serta deployment production tidak diubah.

Tes otomatis menggunakan upstream NOC/Hermes tiruan untuk auth/CSRF/Origin, whitelist/schema, rencana CEO, dua konfirmasi, expiry, perubahan parameter, eksekusi sekali, timeout, isolasi divisi, stream/terminal, escaping UI, dan kebersihan audit/storage. Live checks terbatas pada konfigurasi login publik NOC, SSH read-only, dan satu inferensi Hermes tanpa tools. QA browser memeriksa panel login desktop/mobile serta fokus keyboard; ini bukan bukti eksekusi production. Login production masih terhalang sitekey kosong; aksi mutasi production belum diuji.

Referensi Hermes: [Windows native](https://hermes-agent.nousresearch.com/docs/user-guide/windows-native), [source resmi](https://github.com/NousResearch/hermes-agent). Hermes CT105 terverifikasi v0.21.4, model `hermes-aftershock`; tidak di-update dalam pekerjaan ini.
