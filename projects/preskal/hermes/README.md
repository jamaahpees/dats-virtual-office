# Hermes PresKal Bot

AI Chatbot Assistant untuk helpdesk aplikasi PresKal (Absensi Pegawai BWS Kalimantan V).

## Features

- 🤖 Automated helpdesk (6+ scenarios)
- 📋 Incident reporting system with auto-ID
- 🚨 Real-time admin notifications via WhatsApp
- 🔍 PresKal server health monitoring (Tailscale: 100.76.198.36)
- ⚠️ Automatic escalation when bot can't help
- 📊 Admin dashboard via WhatsApp commands
- 📱 24/7 availability

## Quick Start

### 1. Installation
```bash
npm install
```

### 2. Configuration
```bash
cp .env.example .env
# Edit .env with your credentials
```

Required environment variables:
- `SUPABASE_URL` - Supabase project URL
- `SUPABASE_SERVICE_KEY` - Service role key (not anon key)
- `WA_ADMIN_NUMBER` - Admin WhatsApp number

### 3. Database Setup
Run the migration file in Supabase SQL Editor:
```
sql_dispensasi/07_create_table_laporan_kendala.sql
```

### 4. Start Bot
```bash
npm start
```

Scan the QR code with WhatsApp when prompted.

## Documentation

- [`README-HERMES.md`](./README-HERMES.md) - Complete documentation (650+ lines)
- [`PRESKAL_INFO.md`](./PRESKAL_INFO.md) - PresKal app manual (800+ lines)
- [`SETUP-COMPLETE.md`](./SETUP-COMPLETE.md) - Setup summary
- [`DEPLOY-VPS.md`](./DEPLOY-VPS.md) - VPS deployment guide

## Deployment

### Ubuntu VPS (Recommended)
```bash
# Download and run deployment script
curl -o /tmp/deploy-hermes.sh https://raw.githubusercontent.com/bokirbeling/hermes-preskal-bot/main/deploy-to-vps.sh
chmod +x /tmp/deploy-hermes.sh
sudo /tmp/deploy-hermes.sh
```

See [`DEPLOY-VPS.md`](./DEPLOY-VPS.md) for detailed instructions.

## Usage Examples

### User Interactions

**Get help:**
```
User: sinyal tidak stabil
Bot:  📶 Gunakan Mode Offline:
      1. Buka aplikasi PresKal
      2. Matikan paket data
      3. Lakukan absensi...
```

**Report issue:**
```
User: LAPORAN KENDALA APLIKASI
      ---------------------------------------
      Kategori: Error
      Uraian Kendala: Tidak bisa login...

Bot:  ✅ Laporan diterima, ID: LK-20260721-001
Admin: 🚨 LAPORAN BARU DITERIMA (via WhatsApp)
```

### Admin Commands

**Check reports:**
```
Admin: laporan preskal
Bot:   📊 LAPORAN KENDALA PRESKAL
       Total: 12 laporan
       Pending: 3 ⚠️
       Completion: 75%
```

**Check server status:**
```
Admin: status server
Bot:   🟢 Server PresKal: ONLINE
       Response Time: 234ms
       Tailscale IP: 100.76.198.36
```

## Architecture

```
User WhatsApp → Hermes Bot → Supabase Database
                     ↓
              Admin WhatsApp (notifications)
                     ↓
              PresKal Server (health check)
```

**Components:**
- `bot.js` - Main entry point & message router
- `laporanHandler.js` - Incident report parser & saver
- `helpdeskHandler.js` - Automated responses + escalation
- `reportGenerator.js` - Admin report generator
- `serverHealthCheck.js` - PresKal server monitoring
- `supabaseClient.js` - Database operations

## Server Monitoring

Hermes automatically monitors PresKal server status:
- **Tailscale IP:** 100.76.198.36:22999
- **Public URL:** https://preskal.hanzserver.online
- **Check frequency:** On-demand (when user reports connection issues)

When server is down:
- Bot notifies user immediately
- Admin receives escalation alert
- Bot provides fallback instructions

## Tech Stack

- **Runtime:** Node.js 18+
- **WhatsApp:** whatsapp-web.js
- **Database:** Supabase PostgreSQL
- **Logging:** pino + pino-pretty
- **Process Manager:** PM2 (production)

## Development

```bash
npm run dev    # Start with hot reload (--watch)
npm test       # Run tests (if any)
```

## Contributing

This is a private project for BWS Kalimantan V. Contact admin for access.

## License

Private - All rights reserved

## Support

- **Admin WhatsApp:** wa.me/6289613256502
- **Email:** hanz.coolz83@gmail.com
- **Issues:** GitHub Issues tab

## Changelog

### v1.0.0 (2026-07-21)
- ✨ Initial release
- ✅ Incident reporting system
- ✅ Automated helpdesk (6 scenarios)
- ✅ Admin notifications
- ✅ Server health monitoring
- ✅ Escalation system
- ✅ Comprehensive documentation

---

Built with ❤️ for BWS Kalimantan V
