# Penghapusan QuantDinger — selesai

Permintaan Commander: hapus total QuantDinger sebelum melanjutkan implementasi orkestrasi dashboard. Inspeksi read-only melalui SSH Tailscale terpin pada 11 Oktober 2026 menemukan stack aktif di CT105 Aftershock.

## Cakupan terverifikasi

- Docker Compose project `quantdinger`, working directory `/root/quantdinger`, compose file `/root/quantdinger/docker-compose.ghcr.yml`.
- 17 container, termasuk backend, frontend, mobile, worker trading, scheduler, Kafka, Redis, dan PostgreSQL. Semua memiliki label project `quantdinger`; inventaris saat inspeksi tidak menampilkan container lain.
- Lima named volume: `quantdinger_backend_data`, `quantdinger_backend_logs`, `quantdinger_postgres_data`, `quantdinger_celery_redis_data`, `quantdinger_kafka_data`; tiga anonymous volume terpasang pada PostgreSQL/Kafka. Nama dan kepemilikan harus diperiksa ulang tepat sebelum penghapusan.
- Network `quantdinger_quantdinger-network` dan image khusus `ghcr.io/openbyteinc/quantdinger-*` yang tidak dipakai container lain.
- Tidak ditemukan referensi QuantDinger dalam konfigurasi nginx, Caddy, Cloudflared, systemd lokal, atau root cron pada direktori yang diperiksa. Konfigurasi akun Cloudflare di luar CT105 belum diperiksa.

## Urutan eksekusi setelah konfirmasi

1. Verifikasi kembali label project, mount, pemilik volume/network, dan canonical path. Hentikan bila ada perubahan scope atau resource dipakai layanan lain.
2. Hentikan dan hapus container project yang terverifikasi; hapus volume spesifik terkait, termasuk data database/log, serta network khusus.
3. Hapus image khusus QuantDinger yang sudah tidak terpakai. Jangan gunakan global prune atau menghapus image generik bersama.
4. Hapus hanya canonical directory `/root/quantdinger` setelah validasi; jangan mengikuti symlink ke luar target.
5. Periksa tidak ada container/resource target tersisa dan Hermes tetap dapat diakses. Catat hasil per tahap, bukan sekadar perintah telah dikirim.

Penghapusan database/data bersifat permanen. Cakupan yang diajukan adalah tanpa backup baru. Hermes `/root/.hermes`, `/usr/local/lib/hermes-agent`, gateway, credential layanan lain, dan source dashboard tidak termasuk penghapusan.

## Status

Commander mengonfirmasi cakupan permanen tanpa backup melalui jawaban “ya”. Penghapusan dijalankan lewat adapter SSH terpin yang membatasi resource secara eksplisit; peninjauan inferensi Hermes sebelumnya gagal dan bukan sumber otorisasi.

Hasil terverifikasi: 17 container, delapan volume, satu network, tiga image khusus, dan `/root/quantdinger` terhapus; tidak ada resource target tersisa. Direktori Hermes dan runtime dipertahankan; `hermes --version` tetap berhasil (v0.21.4). Bukti lokal: `logs/quantdinger-before-removal.json` dan `logs/quantdinger-removal-result.json`. Profil spesialis DATS kemudian diprovision terpisah; gateway/default Hermes tidak diubah.
