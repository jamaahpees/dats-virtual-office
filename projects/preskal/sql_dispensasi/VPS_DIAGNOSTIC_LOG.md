# VPS Diagnostic Log — Preskal Web

> **Server**: preskal.hanzserver.online (aaPanel)
> **IP**: 100.76.198.36:9345
> **OS**: Ubuntu 24.04.4 LTS
> **Dibuat**: 11 Juli 2026

---

## 1. Arsitektur Deployment

```
Cloudflare ──► Nginx :80 ──► /www/wwwroot/preskal.hanzserver.online/ (static files)
                     │
                     └── :22999 ──► Proxy ke :80 (internal)
```

**Alur Request:**
1. Browser → `https://preskal.hanzserver.online`
2. Cloudflare (SSL, cache, WAF)
3. Nginx port 80 → serve static files dari `/www/wwwroot/preskal.hanzserver.online/`
4. SPA fallback → semua `404` diarahkan ke `index.html`

**Catatan:** PM2 (`preskal-web`) jalan tapi TIDAK dipakai untuk serving production — port 22999 cuma proxy ke port 80. Nginx serve langsung.

---

## 2. Struktur Folder Penting

| Path | Fungsi |
|---|---|
| `/www/wwwroot/preskal.hanzserver.online/` | **Nginx root** — file statis yang disajikan ke publik |
| `/root/preskal-web/` | Source code (deploy scripts + dist cadangan) |
| `/root/preskal-web/web/` | Web app source (package.json, src/, node_modules/) |
| `/root/preskal-web/web/dist/` | Build output (cadangan, bukan yang disajikan) |
| `/root/.pm2/logs/` | Logs PM2 |
| `/www/server/panel/vhost/nginx/` | Konfigurasi nginx virtual host |

---

## 3. Log Files

### 3.1 Nginx Access Log
```bash
tail -f /www/wwwlogs/preskal.hanzserver.online.log
```
- Mencatat semua request HTTP
- Cari `404`, `500`, `502` untuk deteksi error
- Format: `IP - - [DATE] "METHOD /path HTTP/1.1" STATUS_CODE SIZE`

### 3.2 Nginx Error Log
```bash
tail -f /www/wwwlogs/preskal.hanzserver.online.error.log
```
- Mencatat error nginx (file tidak ditemukan, permission, dll)

### 3.3 PM2 Logs
```bash
pm2 logs preskal-web --lines 50
cat /root/.pm2/logs/preskal-web-error.log
cat /root/.pm2/logs/preskal-web-out.log
```
- **Error log**: crash, uncaught exception, rejections
- **Out log**: console.log, startup messages

### 3.4 System Logs
```bash
journalctl -xe -u nginx --no-pager -n 50
dmesg | tail -20
```

---

## 4. Cara Deteksi Bug Cepat

### 4.1 Website Error 5xx / Tidak Bisa Dibuka

```bash
# 1. Cek nginx hidup
nginx -t && systemctl status nginx --no-pager -l

# 2. Cek file statis
ls -la /www/wwwroot/preskal.hanzserver.online/
cat /www/wwwroot/preskal.hanzserver.online/index.html | grep index-

# 3. Cek disk usage
df -h /

# 4. Cek memory
free -h

# 5. Cek port 80
ss -tlnp | grep :80
```

### 4.2 Halaman Kosong / Blank White
```bash
# 1. Cek console error via browser (F12 → Console)
# 2. Cek file JS/CSS ada di server
ls -la /www/wwwroot/preskal.hanzserver.online/assets/
# 3. Cek hash cocok
curl -s https://preskal.hanzserver.online/ | grep index-
```

### 4.3 Error RPC Supabase (404 / PGRST202)
```bash
# RPC fungsi belum ada → jalankan SQL di Supabase SQL Editor
# Reconnect schema:
NOTIFY pgrst, 'reload schema';
```

### 4.4 Login Gagal
```bash
# 1. Cek webhook n8n
curl -v "$VITE_N8N_LOGIN_WEBHOOK_URL"
# 2. Cek .env
cat /root/preskal-web/web/.env.production
```

### 4.5 Halaman Versi Lama (Cache)
```bash
# Hard refresh browser: Ctrl+Shift+R
# Atau incognito mode
# Atau clear cache: chrome://settings/clearBrowserData
```

---

## 5. Deployment Commands

### Update dari GitHub + Build + Deploy
```bash
cd /root/preskal-web/web
git pull origin main
npm install
npm run build
cp -r dist/* /www/wwwroot/preskal.hanzserver.online/
nginx -s reload
```

### Quick Deploy (upload dist langsung)
```bash
# Dari lokal Windows:
scp -P 9345 -r dist/* root@100.76.198.36:/www/wwwroot/preskal.hanzserver.online/
```

### Rollback
```bash
# Backup otomatis tersimpan di:
ls -la /www/wwwroot/ | grep backup

# Rollback:
rm -rf /www/wwwroot/preskal.hanzserver.online
cp -r /www/wwwroot/preskal.hanzserver.online.backup.TIMESTAMP /www/wwwroot/preskal.hanzserver.online
nginx -s reload
```

---

## 6. Environment Variables

File: `/root/preskal-web/web/.env.production`

| Variable | Value |
|---|---|
| `VITE_SUPABASE_URL` | `https://cxlraxlfebxtptiswook.supabase.co` |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | `sb_publishable_teiD7yDJIYz2sahgCo2oFQ_Ku6Y_OHq` |
| `VITE_N8N_ATTENDANCE_WEBHOOK_URL` | (isi dari .env.production) |
| `VITE_N8N_LOGIN_WEBHOOK_URL` | (isi dari .env.production) |

---

## 7. Supabase RPC untuk Admin

**8 RPC Aktif** (verified via CRUD production):

| RPC | Fungsi |
|---|---|
| `admin_preview_users(p_skip_sa_approved)` | Preview semua user + attendance |
| `admin_apply_dispensasi_v4(...)` | Apply dispensasi |
| `admin_preview_fix_data_v4(...)` | Preview data yang perlu fix |
| `admin_apply_fix_data_v4(...)` | Apply fix data |
| `admin_cleaner_preview_v1(...)` | Preview conflict cleaner |
| `admin_cleaner_execute_v1(...)` | Execute cleaner |
| `admin_set_attendance_detail(...)` | Set jam masuk/pulang |
| `admin_batch_set_attendance_sa(...)` | Set/hapus SA batch (null=hapus) |

**Session Token Admin:**
```
ee5cbcc8f294ef7a3cd2a9deb15a3970043415845120ef48865f7bc903e19329
```
(berlaku sampai logout / timeout)

---

## 8. Resource Limits

| Resource | Kapasitas |
|---|---|
| CPU | (VPS) |
| RAM | 4.2 GB total ~ 2.3 GB available |
| Disk | 128 GB ~ 61 GB used (51%) |
| Node | v22.23.0 |
| Nginx | 1.24.0 |
| PM2 | 6.0.14 |

---

## 9. Troubleshooting Quick Reference

| Problem | Cek | Solusi |
|---|---|---|
| 502 Bad Gateway | `nginx -t`, `ss -tlnp` | Restart nginx |
| Blank page | F12 console, file hash | Rebuild + re-upload |
| Old version | `curl` hash vs `ls` hash | Clear cache / hard refresh |
| Login failed | `.env.production`, n8n webhook | Check webhook URL |
| RPC error 404 | Supabase SQL Editor | `NOTIFY pgrst, 'reload schema'` |
| High memory | `free -h`, `pm2 list` | Restart PM2 |
| Disk full | `df -h` | `journalctl --vacuum-size=100M` |

---

## 10. Kontak & Riwayat Deploy

| Tanggal | Versi | Keterangan |
|---|---|---|
| 11 Jul 2026 | `index-CFbR-ZH1.js` | Simplify 10→8 RPC + routing fix |
| 10 Jul 2026 | `index-Bzn-hCTL.js` | Previous build |

---

*Last updated: 11 Juli 2026*
