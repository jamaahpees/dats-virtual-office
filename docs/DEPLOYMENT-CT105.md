# Akses DATS melalui Cloudflare Tunnel

Commander membuka dashboard di `https://dats.hanzserver.web.id`. Cloudflare Tunnel pada CT105 harus meneruskan hostname itu ke `http://127.0.0.1:12801`. Aplikasi hanya bind ke loopback; tidak perlu membuka port di firewall atau router. Koneksi backend dari CT105 ke NOC, Hermes, dan VPS tetap melalui Tailscale.

## Bind dan autentikasi

`deploy/install-ct105.sh` mempertahankan `DATS_AUTH_USER`, password hash, secret TOTP, serta konfigurasi backend dari `/opt/dats-command-center/.env.local`. Helper `scripts/ct105_private_env.py` mengatur:

```env
DATS_HOST=127.0.0.1
DATS_PORT=12801
DATS_PUBLIC_ORIGINS=https://dats.hanzserver.web.id
DATS_AUTH_USER=commander
DATS_AUTH_PASSWORD_HASH=<hash-scrypt>
DATS_AUTH_TOTP_SECRET=<optional-base32-seed>
DATS_AUTH_TOTP_ENABLED=false
```

File environment harus regular file bermode `600`. Hanya hostname HTTPS tersebut diterima sebagai origin publik. Request harus datang dari loopback connector dan membawa `CF-Ray`, alamat valid `CF-Connecting-IP`, serta `X-Forwarded-Proto: https`. Host lain, request tunnel tanpa header, dan request langsung dari interface Tailnet ditolak. Deployment awal menggunakan password saja (`DATS_AUTH_TOTP_ENABLED=false`). Commander dapat mengaktifkan TOTP dari Avatar → Keamanan akun; enrollment meminta password, menampilkan secret sekali, lalu memverifikasi kode. Pengaturan disimpan server-side di `logs/office-runtime/auth-settings.json` dengan mode `600`. Perubahan mencabut semua sesi sehingga login ulang diperlukan. Session cookie memakai `HttpOnly`, `Secure`, dan `SameSite=Strict` untuk HTTPS. Batas login publik dihitung per alamat klien Cloudflare.

## Deploy dan rollback

`scripts/deploy-ct105.py` memuat hanya bridge keys dari `.env.local`; credential aplikasi tidak dimuat atau dicetak. SSH key dapat ditaruh di `env/DATS_SSH_KEY` atau diarahkan melalui `HERMES_SSH_KEY`. Seluruh `env/` diabaikan Git dan tidak dimasukkan ke arsip release. Koneksi tetap memerlukan host Tailscale dari dokumen dan pin `HERMES_SSH_HOSTKEY_SHA256`. Mode inspect hanya membaca status. Execute memerlukan perintah Commander `commit dan deploy` serta token internal `DEPLOY_DATS_CT105`; proses membuat backup sebelum mengganti aplikasi. Installer memverifikasi satu listener `127.0.0.1:12801`, sesi auth aktif dengan TOTP nonaktif untuk login awal, dan halaman login melalui request yang menyerupai Cloudflare Tunnel. Kegagalan pemeriksaan memulihkan aplikasi backup.

Jangan menyalin `.env.local`, key SSH, token tunnel, atau secret Commander ke arsip release. Installer mengecualikan file environment dari sync. Jangan mengubah tunnel global atau route layanan lain.

## Verifikasi akses

Sesudah deploy, pastikan route Cloudflare memakai service `HTTP://127.0.0.1:12801`, lalu uji URL publik dari perangkat di luar CT105. Halaman login harus terbuka dan login Commander memakai password. TOTP dapat diaktifkan dari pengaturan akun setelah login. Uji chat CEO dan halaman NOC untuk memastikan backend tetap menjangkau host melalui Tailscale. Jika publik masih `502`, cek status `cloudflared` dan origin route di CT105; jangan mengubah bind menjadi `0.0.0.0` atau membuka port publik.

Pengujian lokal yang meniru header Cloudflare membuktikan routing dan gate aplikasi, bukan koneksi Cloudflare eksternal. Catat hasil uji publik terpisah setelah konektor berjalan.
