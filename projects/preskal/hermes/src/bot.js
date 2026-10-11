// ============================================================
// Hermes - WhatsApp Bot for PresKal Helpdesk
// Main entry point
// ============================================================
import 'dotenv/config';
import { Client, LocalAuth, MessageMedia } from 'whatsapp-web.js';
import qrcode from 'qrcode-terminal';
import pino from 'pino';
import { laporanHandler } from './laporanHandler.js';
import { helpdeskHandler } from './helpdeskHandler.js';
import { reportGenerator } from './reportGenerator.js';
import { dbClient } from './database.js';
import { checkServerHealth, generateServerDownMessage, generateServerStatusReport, getLastCheckResult } from './serverHealthCheck.js';

// ─── Logger ─────────────────────────────────────────────────
const logger = pino({
  transport: {
    target: 'pino-pretty',
    options: {
      colorize: true,
      translateTime: 'HH:MM:ss',
      ignore: 'pid,hostname',
    },
  },
  level: process.env.LOG_LEVEL || 'info',
});

// ─── Configuration ──────────────────────────────────────────
const CONFIG = {
  botName: process.env.BOT_NAME || 'Hermes',
  adminNumber: process.env.WA_ADMIN_NUMBER || '6289613256502',
  privilegedAdmin: process.env.WA_PRIVILEGED_ADMIN || '6285246442982',
  sessionPath: process.env.BOT_SESSION_PATH || './sessions',
  sessionTimeoutMs: 2 * 60 * 60 * 1000, // 2 jam
};

const userSessions = new Map();

function getOrCreateSession(senderNumber, senderName) {
  const now = Date.now();
  const existing = userSessions.get(senderNumber);

  if (existing && (now - existing.lastActivity) < CONFIG.sessionTimeoutMs) {
    existing.lastActivity = now;
    return { session: existing, isNew: false };
  }

  if (existing && (now - existing.lastActivity) >= CONFIG.sessionTimeoutMs) {
    logger.info(`♻️ Session ${senderNumber} expired (>2jam), reset`);
    userSessions.delete(senderNumber);
  }

  const session = {
    senderNumber,
    senderName,
    messages: [],
    startTime: now,
    lastActivity: now,
    hasReported: false,
    laporanId: null,
  };

  userSessions.set(senderNumber, session);
  return { session, isNew: true };
}

function updateSessionActivity(session) {
  session.lastActivity = Date.now();
}

function closeSession(senderNumber) {
  const session = userSessions.get(senderNumber);
  if (session) {
    userSessions.delete(senderNumber);
    return session;
  }
  return null;
}

// ─── WhatsApp Client ─────────────────────────────────────────
const client = new Client({
  authStrategy: new LocalAuth({ dataPath: CONFIG.sessionPath }),
  puppeteer: {
    headless: true,
    args: [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
      '--disable-accelerated-2d-canvas',
      '--no-first-run',
      '--no-zygote',
      '--disable-gpu',
    ],
  },
});

// ─── Helper Functions ─────────────────────────────────────────
async function notifyAdminNewLaporan(client, adminNumber, data) {
  try {
    const formattedNumber = adminNumber.includes('@') ? adminNumber : `${adminNumber}@c.us`;
    const time = new Date().toLocaleString('id-ID', {
      timeZone: 'Asia/Makassar',
      dateStyle: 'medium',
      timeStyle: 'short',
    });

    const adminMsg = [
      `🚨 *LAPORAN BARU DITERIMA*\n`,
      `📋 *ID:* ${data.laporanId}`,
      `👤 *Pengirim:* ${data.senderName}`,
      `📞 *WA:* ${data.waNumber}`,
      `📂 *Kategori:* ${data.kategori}`,
      `⏰ *Waktu:* ${time} WITA\n`,
      `📝 *Uraian Kendala:*`,
      `${data.uraian}\n`,
      data.mediaUrl ? `📎 *Media:* ${data.mediaUrl}\n` : '',
      `─────────────────────────`,
      `Balas "laporan preskal" untuk lihat semua laporan.`,
    ].filter(Boolean).join('\n');

    await client.sendMessage(formattedNumber, adminMsg);
    logger.info(`✅ Notifikasi admin terkirim: ${data.laporanId}`);
  } catch (error) {
    logger.error('❌ Gagal kirim notifikasi ke admin:', error.message);
  }
}

async function saveConversationLog(session, issueCategory, userQuery, botResponseType, escalated) {
  try {
    await dbClient.insertConversationLog({
      waNumber: session.senderNumber,
      senderName: session.senderName,
      issueCategory: issueCategory || 'Lainnya',
      userQuery: userQuery.slice(0, 300),
      botResponse: botResponseType || 'Helpdesk',
      escalated: escalated || false,
    });
    logger.info(`✅ Conversation log saved for ${session.senderNumber}`);
  } catch (error) {
    logger.error(`❌ Failed to save conversation log: ${error.message}`);
  }
}

async function closeAndSaveSession(senderNumber) {
  const session = closeSession(senderNumber);
  if (session && session.messages.length > 0) {
    const lastMsg = session.messages[session.messages.length - 1];
    await saveConversationLog(
      session,
      lastMsg.category || 'Lainnya',
      lastMsg.userQuery || '',
      lastMsg.botResponse || 'Session closed',
      lastMsg.escalated || false,
    );
    logger.info(`📝 Session closed & saved: ${senderNumber} (${session.messages.length} messages)`);
  }
}

setInterval(() => {
  const now = Date.now();
  for (const [number, session] of userSessions) {
    if ((now - session.lastActivity) >= CONFIG.sessionTimeoutMs) {
      logger.info(`⏰ Session expired (2h): ${number}`);
      closeAndSaveSession(number);
    }
  }
}, 60000); // Cek setiap 60 detik
  try {
    const formattedNumber = adminNumber.includes('@') ? adminNumber : `${adminNumber}@c.us`;
    const time = new Date().toLocaleString('id-ID', {
      timeZone: 'Asia/Makassar',
      dateStyle: 'medium',
      timeStyle: 'short',
    });

    const escalationMsg = [
      `⚠️ *ESKALASI KENDALA*\n`,
      `👤 *User:* ${userName}`,
      `📞 *WA:* ${userNumber}`,
      `⏰ *Waktu:* ${time} WITA\n`,
      `📝 *Masalah:*`,
      `${issue}\n`,
      `Bot telah memberikan panduan otomatis, tapi user masih butuh bantuan lebih lanjut.`,
      `Silakan hubungi user langsung atau tunggu laporan formal.`,
    ].join('\n');

    await client.sendMessage(formattedNumber, escalationMsg);
    logger.info(`⚠️ Eskalasi ke admin: ${userName}`);
  } catch (error) {
    logger.error('❌ Gagal kirim eskalasi ke admin:', error.message);
  }
}

// ─── Event Handlers ──────────────────────────────────────────
client.on('qr', (qr) => {
  logger.info('📱 Scan QR Code di WhatsApp untuk login Hermes Bot');
  qrcode.generate(qr, { small: true });
});

client.on('authenticated', () => {
  logger.info('✅ WhatsApp terautentikasi');
});

client.on('auth_failure', (msg) => {
  logger.error('❌ Autentikasi gagal:', msg);
});

client.on('ready', () => {
  logger.info(`🤖 ${CONFIG.botName} Bot siap melayani!`);
  logger.info(`📞 Nomor admin: ${CONFIG.adminNumber}`);
});

client.on('disconnected', (reason) => {
  logger.warn(`⚠️ WhatsApp disconnect: ${reason}`);
  logger.info('🔄 Mencoba reconnect dalam 60 detik...');
  setTimeout(() => client.initialize(), 60000);
});

// ─── Message Handler (Main Router) ───────────────────────────
client.on('message_create', async (msg) => {
  try {
    if (msg.fromMe) return;

    const incoming = msg.body.trim();
    const sender = msg.from;
    const senderName = msg._data?.notifyName || msg._data?.pushname || '';
    const senderNumber = sender.replace('@c.us', '').replace('@s.whatsapp.net', '');
    const { session } = getOrCreateSession(senderNumber, senderName);
    const isPrivilegedAdmin = senderNumber === CONFIG.privilegedAdmin;

    if (!incoming) return;

    logger.info(`📩 Pesan dari ${sender} (${senderName}): ${incoming.slice(0, 100)}`);

    // Cek expired sessions di setiap pesan
    if ((Date.now() - session.lastActivity) >= CONFIG.sessionTimeoutMs) {
      closeAndSaveSession(senderNumber);
      const { session: newSession } = getOrCreateSession(senderNumber, senderName);
      Object.assign(session, newSession);
    }

    updateSessionActivity(session);

    if (incoming.toUpperCase().includes('LAPORAN KENDALA APLIKASI')) {
      logger.info('  → Rute: Laporan Kendala');
      const result = await laporanHandler(incoming, sender, senderName, msg, dbClient);

      await msg.reply(result.userReply);

      if (result.success && result.data) {
        session.hasReported = true;
        session.laporanId = result.data.laporanId;
        session.messages.push({
          type: 'laporan',
          userQuery: incoming.slice(0, 200),
          botResponse: result.data.laporanId,
          category: result.data.kategori || 'Laporan',
          escalated: false,
        });
        await saveConversationLog(session, result.data.kategori, incoming.slice(0, 200), 'LaporanFormal', false);
        await notifyAdminNewLaporan(client, CONFIG.adminNumber, result.data);
      }
      return;
    }

    if (incoming.toLowerCase().includes('laporan preskal')) {
      if (!isPrivilegedAdmin) {
        logger.info('  → Rute: Laporan Preskal (Non-admin blocked)');
        await msg.reply('⚠️ Perintah ini hanya untuk admin.\nSilakan kirim laporan kendala dengan format yang tersedia.');
        return;
      }
      logger.info('  → Rute: Laporan Preskal (Admin)');
      const response = await reportGenerator(dbClient, incoming);
      await msg.reply(response);
      return;
    }

    if (incoming.toLowerCase() === 'status bot' || incoming.toLowerCase() === 'status server') {
      if (!isPrivilegedAdmin) {
        logger.info('  → Rute: Status (Non-admin blocked)');
        await msg.reply('⚠️ Perintah ini hanya untuk admin.\nSilakan kirim laporan kendala dengan format yang tersedia.');
        return;
      }
      logger.info('  → Rute: Status Bot/Server (Admin)');
      const uptime = process.uptime();
      const days = Math.floor(uptime / 86400);
      const hours = Math.floor((uptime % 86400) / 3600);
      const mins = Math.floor((uptime % 3600) / 60);

      const serverHealth = await checkServerHealth();

      const statusMsg = [
        `🤖 *${CONFIG.botName} BOT STATUS*\n`,
        `✅ Bot: Online`,
        `✅ WhatsApp: Connected`,
        `✅ Database: ${dbClient.initialized ? 'Connected' : 'Disconnected'}`,
        `✅ Uptime: ${days}d ${hours}h ${mins}m\n`,
        `━━━━━━━━━━━━━━━━━━━━━━\n`,
        generateServerStatusReport(serverHealth),
      ].join('\n');

      await msg.reply(statusMsg);
      return;
    }

    if (!isPrivilegedAdmin && !session.hasReported) {
      logger.info('  → Rute: User belum submit laporan - kirim form template');
      const templateMsg = [
        `👋 Halo! Saya *${CONFIG.botName}*, asisten helpdesk PresKal.\n`,
        `Untuk menggunakan layanan helpdesk, silakan kirim laporan kendala terlebih dahulu dengan format berikut:\n`,
        `━━━━━━━━━━━━━━━━━━━━━━`,
        `LAPORAN KENDALA APLIKASI`,
        `---------------------------------------`,
        `Kategori: Error / Permasalahan`,
        `Uraian Kendala: Izin menyampaikan, ada kendala pada ............eror ndak mau masuk absennya....................\n`,
        `(Mohon tambahkan lampiran foto/screenshot jika perlu)`,
        `━━━━━━━━━━━━━━━━━━━━━━\n`,
        `📋 *Kategori yang tersedia:*`,
        `• Error`,
        `• Permasalahan`,
        `• Saran`,
        `• Lainnya\n`,
        `Setelah mengirim laporan, Anda dapat menggunakan asisten helpdesk untuk bantuan lebih lanjut.`,
      ].join('\n');

      await msg.reply(templateMsg);
      return;
    }

    logger.info('  → Rute: Helpdesk Otomatis');
    
    const serverRelatedIssues = [
      'tidak bisa login', 'gagal login', 'tidak bisa akses', 'tidak bisa buka',
      'aplikasi tidak bisa dibuka', 'error 500', 'error 502', 'error 503',
      'timeout', 'connection refused', 'tidak bisa connect',
    ];
    const isServerIssue = serverRelatedIssues.some(keyword => incoming.toLowerCase().includes(keyword));

    if (isServerIssue) {
      logger.info('  → Cek status server (server-related issue detected)');
      const serverHealth = await checkServerHealth();
      
      if (!serverHealth.online) {
        await msg.reply(generateServerDownMessage());
        await notifyAdminEscalation(client, CONFIG.adminNumber, senderNumber, senderName, `SERVER DOWN - User issue: ${incoming}`);
        return;
      }
    }

    const helpdeskResult = await helpdeskHandler(incoming, sender, senderName);
    if (helpdeskResult) {
      await msg.reply(helpdeskResult.reply);

      session.messages.push({
        type: 'helpdesk',
        userQuery: incoming.slice(0, 200),
        botResponse: helpdeskResult.category || 'Helpdesk',
        category: helpdeskResult.category || 'Lainnya',
        escalated: helpdeskResult.escalate,
      });

      await saveConversationLog(
        session,
        helpdeskResult.category || 'Lainnya',
        incoming.slice(0, 200),
        helpdeskResult.category || 'Helpdesk',
        helpdeskResult.escalate,
      );

      if (helpdeskResult.escalate) {
        await notifyAdminEscalation(client, CONFIG.adminNumber, senderNumber, senderName, incoming);
        closeAndSaveSession(senderNumber);
      }
      return;
    }

    const fallbackMsg = [
      `👋 Halo! Saya *${CONFIG.botName}*, asisten helpdesk PresKal.\n`,
      `**Yang bisa saya bantu:**`,
      `📋 *Lapor kendala* - Kirim format:\n   "LAPORAN KENDALA APLIKASI"`,
      `💡 *Bantuan pemakaian* - Tanya seputar aplikasi`,
      ``,
      `**Contoh:** "sinyal lemah", "tidak bisa login", "gps error"`,
      `Atau kirim format laporan untuk melaporkan masalah.`,
    ].join('\n');

    await msg.reply(fallbackMsg);
  } catch (error) {
    logger.error('❌ Error processing message:', error);
    try {
      await msg.reply('⚠️ Maaf, terjadi kesalahan sistem. Silakan coba lagi.');
    } catch {
      // silent
    }
  }
});

// ─── Startup ─────────────────────────────────────────────────
logger.info(`🚀 ${CONFIG.botName} Bot starting...`);

// Inisialisasi koneksi database (SQLite lokal)
try {
  dbClient.initialize();
  logger.info('✅ Database lokal terhubung');
} catch (error) {
  logger.error('❌ Gagal inisialisasi database:', error.message);
  logger.warn('⚠️ Bot akan jalan tanpa database - laporan tidak bisa disimpan');
}

// Jalankan WhatsApp client
client.initialize();

export { client };
