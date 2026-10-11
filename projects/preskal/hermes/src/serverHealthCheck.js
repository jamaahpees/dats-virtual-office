// ============================================================
// Hermes - Server Health Check
// Monitor status server PresKal via Tailscale IP
// ============================================================

import https from 'https';
import http from 'http';

const PRESKAL_SERVER = {
  tailscaleIP: '100.76.198.36',
  publicURL: 'https://preskal.hanzserver.online',
  port: 22999,
  timeout: 5000,
};

let lastCheckResult = { online: true, lastCheck: null, responseTime: 0 };

/**
 * Ping server PresKal untuk cek status.
 * Coba public URL dulu, fallback ke Tailscale IP.
 *
 * @returns {Promise<{ online: boolean, responseTime: number, method: string }>}
 */
async function checkServerHealth() {
  const startTime = Date.now();

  try {
    const result = await pingHTTPS(PRESKAL_SERVER.publicURL);
    const responseTime = Date.now() - startTime;

    lastCheckResult = {
      online: result,
      lastCheck: new Date(),
      responseTime,
      method: 'public-url',
    };

    return { online: result, responseTime, method: 'public-url' };
  } catch (error) {
    try {
      const tailscaleResult = await pingTailscale(PRESKAL_SERVER.tailscaleIP, PRESKAL_SERVER.port);
      const responseTime = Date.now() - startTime;

      lastCheckResult = {
        online: tailscaleResult,
        lastCheck: new Date(),
        responseTime,
        method: 'tailscale-ip',
      };

      return { online: tailscaleResult, responseTime, method: 'tailscale-ip' };
    } catch (tailscaleError) {
      lastCheckResult = {
        online: false,
        lastCheck: new Date(),
        responseTime: Date.now() - startTime,
        method: 'failed',
      };

      return { online: false, responseTime: Date.now() - startTime, method: 'failed' };
    }
  }
}

/**
 * Ping HTTPS endpoint dengan timeout.
 */
function pingHTTPS(url) {
  return new Promise((resolve, reject) => {
    const req = https.get(url, { timeout: PRESKAL_SERVER.timeout }, (res) => {
      resolve(res.statusCode >= 200 && res.statusCode < 500);
      res.resume();
    });

    req.on('timeout', () => {
      req.destroy();
      reject(new Error('Timeout'));
    });

    req.on('error', (err) => {
      reject(err);
    });
  });
}

/**
 * Ping Tailscale IP via HTTP.
 */
function pingTailscale(ip, port) {
  return new Promise((resolve, reject) => {
    const req = http.get(`http://${ip}:${port}`, { timeout: PRESKAL_SERVER.timeout }, (res) => {
      resolve(res.statusCode >= 200 && res.statusCode < 500);
      res.resume();
    });

    req.on('timeout', () => {
      req.destroy();
      reject(new Error('Timeout'));
    });

    req.on('error', (err) => {
      reject(err);
    });
  });
}

/**
 * Format response untuk user ketika server offline.
 */
function generateServerDownMessage() {
  return [
    `🔴 *SERVER PRESKAL OFFLINE*\n`,
    `Server sedang tidak dapat diakses saat ini.`,
    `IP Tailscale: ${PRESKAL_SERVER.tailscaleIP}`,
    `URL: ${PRESKAL_SERVER.publicURL}\n`,
    `⚠️ *Dampak:*`,
    `• Tidak bisa login`,
    `• Tidak bisa absen`,
    `• Data tidak sinkron\n`,
    `📞 *Tindakan:*`,
    `• Tunggu beberapa menit`,
    `• Coba akses ulang`,
    `• Hubungi admin jika masih down\n`,
    `_Cek terakhir: ${new Date().toLocaleString('id-ID', { timeZone: 'Asia/Makassar', timeStyle: 'short' })} WITA_`,
  ].join('\n');
}

/**
 * Format status server untuk admin.
 */
function generateServerStatusReport(health) {
  const statusEmoji = health.online ? '🟢' : '🔴';
  const statusText = health.online ? 'ONLINE' : 'OFFLINE';

  return [
    `${statusEmoji} *Server PresKal: ${statusText}*\n`,
    `📊 *Detail:*`,
    `URL: ${PRESKAL_SERVER.publicURL}`,
    `Tailscale IP: ${PRESKAL_SERVER.tailscaleIP}:${PRESKAL_SERVER.port}`,
    `Response Time: ${health.responseTime}ms`,
    `Check Method: ${health.method}\n`,
    `⏰ Cek terakhir: ${new Date().toLocaleString('id-ID', { timeZone: 'Asia/Makassar' })} WITA`,
  ].join('\n');
}

/**
 * Cek cache terakhir (untuk cek cepat tanpa ping ulang).
 */
function getLastCheckResult() {
  return lastCheckResult;
}

export {
  checkServerHealth,
  generateServerDownMessage,
  generateServerStatusReport,
  getLastCheckResult,
  PRESKAL_SERVER,
};
