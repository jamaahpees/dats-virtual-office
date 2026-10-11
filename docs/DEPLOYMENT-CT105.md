# Panduan Deployment CT105 (Port 12801 & Cloudflare Tunnel)

Aplikasi dipasang sebagai systemd service di CT105 (`aftershock`), berjalan di loopback port `12801`, dan diekspos melalui Cloudflare Tunnel yang sudah ada ke `https://dats.hanzserver.web.id/`.

## Arsitektur & Keamanan

1. **Auth Gate Wajib:** Endpoint publik (`dats.hanzserver.web.id`) **menolak** semua akses tanpa login Commander (`scripts/auth-gate.cjs`). Jika `DATS_AUTH_PASSWORD_HASH` belum diset, service merespons HTTP 503 (fail closed) dan menolak publikasi.
2. **Single User:** Sesuai keputusan arsitektur, hanya akun Commander yang memiliki akses.
3. **CSRF & Cookie Protection:** Cookie session bertipe `HttpOnly`, `SameSite=Strict`, dan `Secure`. Mutasi data wajib menyertakan header `X-DATS-CSRF`.
4. **Isolasi Service:** Service berjalan di `/opt/dats-command-center` dengan batasan `NoNewPrivileges=true`, `PrivateTmp=true`, `ProtectSystem=full`, dan direktori `logs/` terisolasi.

## Langkah Deployment ke CT105

### 1. Buat Hash Password Commander
Di terminal lokal:
```powershell
node scripts/auth-gate.cjs --hash
# Ketik password Commander, tekan Enter lalu Ctrl+Z (Windows) atau Ctrl+D (Linux)
```
Salin string `scrypt$...` yang dihasilkan.

### 2. Konfigurasi Lingkungan di CT105
Buat berkas `/opt/dats-command-center/.env.local` di CT105 (hanya dibaca oleh root, `chmod 600`):
```bash
DATS_AUTH_USER=commander
DATS_AUTH_PASSWORD_HASH=scrypt$16384$8$1$...hasil-hash-di-atas...
DATS_PUBLIC_ORIGIN=https://dats.hanzserver.web.id
DATS_PORT=12801
HERMES_SSH_DOC=/root/...path-doc-vps...
HERMES_SSH_HOSTKEY_SHA256=SHA256:...
HERMES_PYTHON=/usr/bin/python3
```

> Ubuntu/CT105 tidak menyediakan binary `python` polos. Selalu set `HERMES_PYTHON=/usr/bin/python3`, atau pasang `python-is-python3`. Modul Node di repo sudah default ke `python3` pada non-Windows, tetapi env eksplisit lebih aman.

> Kredensial awal Commander **tidak** disimpan di dalam `/opt/dats-command-center`, karena `install-ct105.sh` memakai `rsync --delete`. Simpan di luar aplikasi, mis. `/root/.dats-commander-initial-password` (mode 600).

### 3. Pemasangan & Menjalankan Service
```bash
# Dari direktori release di CT105:
bash deploy/install-ct105.sh /tmp/dats-release-xyz

# Jalankan service:
systemctl restart dats-command-center
systemctl status dats-command-center
```

### 4. Verifikasi Publik
1. Buka browser: `https://dats.hanzserver.web.id/`
2. Halaman form login `DATS Command Center · Masuk` akan muncul.
3. Masukkan username `commander` dan password yang telah di-hash.
4. Dashboard Virtual Office akan dimuat dengan session aktif.
