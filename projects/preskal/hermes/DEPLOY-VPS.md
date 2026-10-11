# Hermes Bot - Deployment ke VPS Ubuntu

## Server Info
- **VPS:** vps-tencent-server-vm-0-2-ubuntu
- **Tailscale IP:** 100.71.79.55
- **OS:** Ubuntu Linux 6.8.0-124-generic
- **User:** ubuntu

---

## 🚀 Quick Deploy

### 1. Connect ke VPS via Tailscale
```bash
ssh ubuntu@100.71.79.55
```

### 2. Download & Run Deployment Script
```bash
# Download script
curl -o /tmp/deploy-hermes.sh https://raw.githubusercontent.com/YOUR-USERNAME/hermes-preskal-bot/main/deploy-to-vps.sh

# Buat executable
chmod +x /tmp/deploy-hermes.sh

# Jalankan dengan sudo
sudo /tmp/deploy-hermes.sh
```

### 3. Konfigurasi Environment
```bash
sudo nano /opt/hermes-bot/.env
```

Isi dengan kredensial Anda:
```env
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_SERVICE_KEY=eyJhbGciOi...
WA_ADMIN_NUMBER=6289613256502
BOT_NAME=Hermes
BOT_SESSION_PATH=./sessions
```

### 4. Restart Bot
```bash
pm2 restart hermes-bot
pm2 logs hermes-bot
```

### 5. Scan QR Code
QR code akan muncul di logs. Scan dengan WhatsApp yang akan jadi bot.

---

## 📋 Manual Deployment (Alternative)

### 1. Install Dependencies
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Node.js 18
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs git build-essential

# Install PM2
sudo npm install -g pm2

# Verify
node --version   # harus 18+
npm --version
pm2 --version
```

### 2. Clone Repository
```bash
# Buat direktori
sudo mkdir -p /opt/hermes-bot
sudo chown ubuntu:ubuntu /opt/hermes-bot

# Clone
cd /opt/hermes-bot
git clone https://github.com/YOUR-USERNAME/hermes-preskal-bot.git .
```

### 3. Install NPM Dependencies
```bash
npm install --production
```

### 4. Setup Environment
```bash
cp .env.example .env
nano .env
```

### 5. Start dengan PM2
```bash
pm2 start src/bot.js --name hermes-bot
pm2 save
pm2 startup
```

---

## 🔄 Update Bot

```bash
cd /opt/hermes-bot
git pull origin main
npm install --production
pm2 restart hermes-bot
```

---

## 🔍 Monitoring & Troubleshooting

### View Logs
```bash
pm2 logs hermes-bot           # Real-time logs
pm2 logs hermes-bot --lines 50   # Last 50 lines
```

### Check Status
```bash
pm2 status
pm2 monit                     # Resource monitor
```

### Restart Bot
```bash
pm2 restart hermes-bot
```

### Stop Bot
```bash
pm2 stop hermes-bot
pm2 delete hermes-bot
```

### Check Disk Space
```bash
df -h
```

### Check Memory
```bash
free -h
pm2 monit
```

### Check Network
```bash
# Ping PresKal server via Tailscale
ping 100.76.198.36

# Check Tailscale connection
sudo tailscale status
```

---

## 🛠️ Maintenance

### Backup Session
```bash
# WhatsApp session tersimpan di:
/opt/hermes-bot/sessions/

# Backup
sudo tar -czf /root/hermes-session-backup-$(date +%Y%m%d).tar.gz /opt/hermes-bot/sessions/
```

### Restore Session
```bash
sudo tar -xzf /root/hermes-session-backup-YYYYMMDD.tar.gz -C /
pm2 restart hermes-bot
```

### Rotate Logs
PM2 otomatis rotate logs, tapi jika ingin manual:
```bash
pm2 flush hermes-bot
```

---

## 🔐 Security Best Practices

### Firewall
```bash
# Allow SSH via Tailscale only
sudo ufw allow from 100.0.0.0/8 to any port 22

# Deny public SSH
sudo ufw deny 22/tcp

# Enable firewall
sudo ufw enable
```

### Keep System Updated
```bash
sudo apt update && sudo apt upgrade -y
sudo reboot  # if kernel updated
```

### Monitor Failed Logins
```bash
sudo journalctl -u ssh -f
```

---

## 📊 Performance Tuning

### Increase PM2 Instance (if needed)
```bash
# Scale to 2 instances
pm2 scale hermes-bot 2
```

### Set Memory Limit
```bash
pm2 start src/bot.js --name hermes-bot --max-memory-restart 500M
```

### Auto-restart on Error
```bash
pm2 start src/bot.js --name hermes-bot --exp-backoff-restart-delay=100
```

---

## 🚨 Emergency Procedures

### Bot Tidak Merespons
```bash
# 1. Cek status
pm2 status

# 2. Cek logs
pm2 logs hermes-bot --err

# 3. Restart
pm2 restart hermes-bot

# 4. Jika masih gagal, delete & re-create
pm2 delete hermes-bot
pm2 start src/bot.js --name hermes-bot
```

### Database Connection Error
```bash
# 1. Cek .env
cat /opt/hermes-bot/.env

# 2. Test connection manual (dari local)
# Login ke Supabase dashboard dan test query

# 3. Check network
ping supabase.co
```

### WhatsApp Disconnected
```bash
# 1. Check logs
pm2 logs hermes-bot | grep -i "disconnect"

# 2. Hapus session dan scan ulang
rm -rf /opt/hermes-bot/sessions/*
pm2 restart hermes-bot

# 3. Scan QR code baru di logs
pm2 logs hermes-bot
```

---

## 📞 Support

**Issues:** https://github.com/YOUR-USERNAME/hermes-preskal-bot/issues  
**Admin WA:** wa.me/6289613256502  
**Email:** hanz.coolz83@gmail.com

---

## 🎯 Post-Deployment Checklist

- [ ] Bot berhasil start via PM2
- [ ] QR code ter-scan dan WhatsApp connected
- [ ] Database connection OK
- [ ] Test kirim pesan ke bot → dapat response
- [ ] Test "laporan preskal" → dapat statistik
- [ ] Test "status server" → dapat status PresKal server
- [ ] PM2 startup enabled (auto-start on reboot)
- [ ] .env credentials aman (chmod 600)
- [ ] Firewall configured (Tailscale only)
- [ ] Admin WA menerima notifikasi test

✅ **Bot siap production!**
