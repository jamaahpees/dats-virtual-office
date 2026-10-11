# Dokumentasi Arsitektur store.adnanpay.com

Platform toko produk digital (ebook dan file unduhan) self-hosted di Tencent Cloud VPS.

## 1. Spesifikasi Teknis
- **Domain**: `store.adnanpay.com`
- **Reverse Proxy**: Cloudflare Tunnel (`cloudflared` systemd service ke `127.0.0.1:7575`)
- **Backend**: Go (Echo framework v4, zero CGO, modernc.org/sqlite)
- **Database**: SQLite WAL mode (`/opt/store/data/store.db`)
- **Storage**: Lokal (`/opt/store/data/files`)
- **Process Manager**: PM2 (`store-hanzserver`)

## 2. Fitur Utama
- **Katalog & Detail**: Menampilkan produk digital, stok, preview cover, kategori, dan deskripsi lengkap.
- **Keranjang (Cookie Signed)**: Penyimpanan keranjang belanja aman via HMAC-SHA256 tanpa membebani database sebelum checkout.
- **Checkout Instan**: Form pembeli hanya membutuhkan nama dan email.
- **QRIS Dinamis**: Generator QRIS standar EMVCo TLV dengan kalkulasi CRC16-CCITT checksum.
- **Status Pembayaran Real-Time**: Polling otomatis status pesanan via AJAX setiap 3 detik.
- **Pengiriman Unduhan Terproteksi**: Token unduhan acak terenkripsi dengan limit unduhan per item dan masa kadaluwarsa token.
- **Panel Admin**:
  - Dashboard statistik omset, pesanan, dan katalog produk.
  - CRUD produk & upload file digital.
  - Manajemen kategori produk.
  - Kelola pesanan, konfirmasi pembayaran manual, dan kirim ulang email.
  - Laporan & export data penjualan dalam format CSV.
  - Konfigurasi pengaturan toko publik & mode maintenance.
