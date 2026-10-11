// ============================================================
// Hermes - Laporan Kendala Handler
// Parsing & penyimpanan laporan kendala dari format WhatsApp
// ============================================================

/**
 * Parse pesan LAPORAN KENDALA APLIKASI menjadi struktur data.
 *
 * Format yang dikenali:
 * ```
 * LAPORAN KENDALA APLIKASI
 * ---------------------------------------
 * Kategori: Error / Permasalahan
 * Uraian Kendala: ...
 * ```
 *
 * @param {string} message - Raw message from WhatsApp
 * @returns {{ kategori: string, uraian: string, mediaUrl: string } | null}
 */
function parseLaporan(message) {
  // Normalisasi: ubah newlines, hapus BOM/whitespace berlebih
  const normalized = message
    .replace(/\r\n/g, '\n')
    .replace(/\r/g, '\n')
    .trim();

  // Split by lines
  const lines = normalized
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean);

  let kategori = '';
  let uraian = '';
  let mediaUrl = '';

  for (const line of lines) {
    // Skip header dan separator
    if (
      line.toUpperCase().includes('LAPORAN KENDALA APLIKASI') ||
      line.match(/^[-]{3,}$/) ||
      line.match(/^[_]{3,}$/) ||
      line.toLowerCase().includes('mohon tambahkan') ||
      line.toLowerCase().includes('lampiran') ||
      line.toLowerCase().includes('screenshot') ||
      line.toLowerCase().includes('foto')
    ) {
      continue;
    }

    // Parse kategori (case-insensitive)
    const kategoriMatch = line.match(/^[Kk]ategori\s*:\s*(.+)$/);
    if (kategoriMatch) {
      kategori = kategoriMatch[1].trim();
      continue;
    }

    // Parse uraian (case-insensitive)
    const uraianMatch = line.match(/^[Uu]raian\s+[Kk]endala\s*:\s*(.+)$/);
    if (uraianMatch) {
      uraian = uraianMatch[1].trim();
      continue;
    }

    // Jika tidak ada prefix kategori/uraian, append ke uraian
    // (menangani multi-line description)
    if (kategori && !line.startsWith('Kategori') && !line.startsWith('kategori')) {
      if (uraian) {
        uraian += ' ' + line;
      }
    }
  }

  // Validasi
  if (!kategori) return null;
  if (!uraian) return null;

  // Bersihkan uraian dari template placeholder
  uraian = uraian
    .replace(/\.{3,}/g, '')
    .replace(/\.\.\.titik-titik\.\.\./gi, '')
    .trim();

  return { kategori, uraian, mediaUrl };
}

/**
 * Validasi kategori apakah masuk dalam daftar yang diizinkan.
 * @param {string} kategori
 * @returns {string} Normalized kategori
 */
function normalizeKategori(kategori) {
  const lower = kategori.toLowerCase();

  if (lower.includes('error') || lower.includes('eror')) return 'Error';
  if (lower.includes('permasalahan') || lower.includes('masalah') || lower.includes('problem')) return 'Permasalahan';
  if (lower.includes('saran') || lower.includes('masukan') || lower.includes('usul')) return 'Saran';
  if (lower.includes('lain') || lower.includes('other')) return 'Lainnya';

  // Default: gunakan input asli
  return kategori;
}

/**
 * Generate response sukses untuk laporan yang diterima.
 * @param {object} laporan - Parsed laporan data
 * @param {string} laporanId - Generated laporan ID
 * @returns {string} Formatted response
 */
function generateSuccessResponse(laporan, laporanId) {
  const time = new Date().toLocaleString('id-ID', {
    timeZone: 'Asia/Makassar',
    dateStyle: 'medium',
    timeStyle: 'short',
  });

  return [
    `✅ *Terima kasih!* Laporan kendala Anda sudah diterima.\n`,
    `📋 *ID Laporan:* ${laporanId}`,
    `📂 *Kategori:* ${laporan.kategori}`,
    `📝 *Uraian:* ${laporan.uraian.slice(0, 200)}${laporan.uraian.length > 200 ? '...' : ''}`,
    `⏰ *Waktu:* ${time} WITA\n`,
    `Tim teknis kami akan segera menindaklanjuti.`,
    `Anda akan menerima update melalui WhatsApp ini.`,
  ].join('\n');
}

/**
 * Generate response error untuk format yang tidak valid.
 * @returns {string} Formatted error response
 */
function generateErrorResponse() {
  return [
    `❌ *Format laporan tidak valid.*\n`,
    `Gunakan format berikut:\n`,
    `LAPORAN KENDALA APLIKASI`,
    `---------------------------------------`,
    `Kategori: Error / Permasalahan`,
    `Uraian Kendala: (jelaskan masalah Anda)\n`,
    `Contoh: ketik "cara lapor" untuk melihat contoh lengkap.`,
  ].join('\n');
}

/**
 * Main handler untuk laporan kendala.
 * Return structured data agar bot bisa forward ke admin.
 *
 * @param {string} message - Raw WhatsApp message
 * @param {string} sender - Sender's WhatsApp ID
 * @param {string} senderName - Sender's display name
 * @param {object} msg - WhatsApp message object (for media handling)
 * @param {object} db - Supabase client
 * @returns {Promise<{ success: boolean, userReply: string, data?: object }>}
 */
export async function laporanHandler(message, sender, senderName, msg, db) {
  const laporan = parseLaporan(message);

  if (!laporan) {
    return { success: false, userReply: generateErrorResponse() };
  }

  laporan.kategori = normalizeKategori(laporan.kategori);

  let mediaUrl = '';
  if (msg.hasMedia) {
    try {
      const media = await msg.downloadMedia();
      mediaUrl = `[Media terkirim: ${media.mimetype}]`;
    } catch (err) {
      mediaUrl = '[Gagal mengunduh media]';
    }
  }

  const waNumber = sender.replace('@c.us', '').replace('@s.whatsapp.net', '');
  const nama = senderName || 'Tidak diketahui';

  try {
    const result = await db.insertLaporan({
      waNumber,
      senderName: nama,
      kategori: laporan.kategori,
      uraian: laporan.uraian,
      mediaUrl: mediaUrl || laporan.mediaUrl,
    });

    return {
      success: true,
      userReply: generateSuccessResponse(laporan, result.laporanId),
      data: {
        laporanId: result.laporanId,
        waNumber,
        senderName: nama,
        kategori: laporan.kategori,
        uraian: laporan.uraian,
        mediaUrl: mediaUrl || laporan.mediaUrl,
      },
    };
  } catch (error) {
    console.error('[LaporanHandler] Database error:', error);
    return {
      success: false,
      userReply: [
        `⚠️ *Laporan diterima* tapi gagal disimpan ke database.`,
        `Tim kami akan segera menindaklanjuti.\n`,
        `📂 Kategori: ${laporan.kategori}`,
        `📝 Uraian: ${laporan.uraian.slice(0, 200)}`,
      ].join('\n'),
    };
  }
}
