# 🤖 HERMES BOT - INSTRUKSI SETUP VIA WHATSAPP

Kirim pesan ini ke WhatsApp Anda sendiri untuk copy-paste step by step.

---

## 📱 STEP 1: Connect ke Server

```bash
ssh -i C:/Users/hanzc/.ssh/id_rsa_natanetwork ubuntu@100.71.79.55
```

---

## 📦 STEP 2: Download & Install

```bash
# Install Node.js 18 (jika belum)
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs

# Install PM2
sudo npm install -g pm2

# Buat direktori
sudo mkdir -p /opt/hermes-bot
sudo chown ubuntu:ubuntu /opt/hermes-bot
cd /opt/hermes-bot
```

---

## 📂 STEP 3: Copy Files dari Windows

**Di Windows PowerShell:**

```powershell
# Copy hermes folder ke server
scp -i C:/Users/hanzc/.ssh/id_rsa_natanetwork -r "D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\hermes\*" ubuntu@100.71.79.55:/tmp/hermes-upload/

# Copy SQL migration
scp -i C:/Users/hanzc/.ssh/id_rsa_natanetwork "D:\coding\aplikasi absensi pegawai bws kv\aplikasiabsensi\sql_dispensasi\07_create_table_laporan_kendala.sql" ubuntu@100.71.79.55:/tmp/
```

**Kembali ke SSH server:**

```bash
# Move files
cp -r /tmp/hermes-upload/* /opt/hermes-bot/
cd /opt/hermes-bot

# Install dependencies
npm install --production
```

---

## 🔧 STEP 4: Setup Database

1. Buka Supabase Dashboard
2. SQL Editor
3. Upload & run: `/tmp/07_create_table_laporan_kendala.sql`
4. Verify tabel `laporan_kendala` created

---

## 🔐 STEP 5: Configure Environment

```bash
cd /opt/hermes-bot
cp .env.example .env
nano .env
```

**Isi dengan:**
```
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_SERVICE_KEY=eyJ...
WA_ADMIN_NUMBER=6289613256502
BOT_NAME=Hermes
BOT_SESSION_PATH=./sessions
```

**Save:** Ctrl+O, Enter, Ctrl+X

---

## 🚀 STEP 6: Start Bot

```bash
pm2 start src/bot.js --name hermes-bot
pm2 save
pm2 startup
```

Copy-paste command yang muncul dari `pm2 startup`.

---

## 📱 STEP 7: Scan QR Code

```bash
pm2 logs hermes-bot
```

Scan QR code dengan WhatsApp yang akan jadi bot.

---

## ✅ STEP 8: Test Bot

Kirim ke nomor WhatsApp yang sudah di-scan:

```
apa itu preskal
```

Jika bot balas dengan info aplikasi → **SUCCESS!**

Test lainnya:
```
status server
```

Harus balas dengan status server PresKal (100.76.198.36).

---

## 🔍 Monitoring

```bash
# View logs
pm2 logs hermes-bot

# Check status
pm2 status

# Restart
pm2 restart hermes-bot

# Stop
pm2 stop hermes-bot
```

---

## 🆘 Troubleshooting

### QR Code tidak muncul
```bash
pm2 restart hermes-bot
pm2 logs hermes-bot --lines 50
```

### Database error
```bash
# Check .env
cat /opt/hermes-bot/.env

# Pastikan SERVICE_KEY, bukan anon key
```

### WhatsApp disconnected
```bash
# Hapus session & scan ulang
rm -rf /opt/hermes-bot/sessions/*
pm2 restart hermes-bot
pm2 logs hermes-bot
```

---

## 📞 Support

Admin WA: wa.me/6289613256502

---

**SELESAI!** Bot Hermes siap melayani 24/7 🎉
