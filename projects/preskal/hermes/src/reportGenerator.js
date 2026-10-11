// ============================================================
// Hermes - Report Generator for "laporan preskal" command
// Generates summary of all reports for admin WhatsApp
// ============================================================

/**
 * Parse durasi dari perintah admin.
 * Contoh: "laporan preskal 7 hari" → 7 hari
 *         "laporan preskal hari ini" → 1 hari
 *         "laporan preskal pending" → filter status
 *         "laporan preskal" → default 7 hari
 *
 * @param {string} command - Raw admin command
 * @returns {{ days: number, statusFilter: string|null }}
 */
function parseCommand(command) {
  const lower = command.toLowerCase();
  let days = 7; // default
  let statusFilter = null;

  // Parse jumlah hari
  const dayMatch = lower.match(/(\d+)\s*hari/);
  if (dayMatch) {
    days = parseInt(dayMatch[1], 10);
  } else if (lower.includes('hari ini') || lower.includes('hari')) {
    days = 1;
  } else if (lower.includes('bulan')) {
    days = 30;
  }

  // Parse filter status
  if (lower.includes('pending')) statusFilter = 'pending';
  else if (lower.includes('in progress') || lower.includes('proses')) statusFilter = 'in_progress';
  else if (lower.includes('selesai') || lower.includes('resolved')) statusFilter = 'resolved';
  else if (lower.includes('closed') || lower.includes('tutup')) statusFilter = 'closed';

  return { days, statusFilter };
}

/**
 * Format angka dengan leading zero untuk jam/menit.
 * @param {number} num
 * @returns {string}
 */
function pad(num) {
  return num.toString().padStart(2, '0');
}

/**
 * Format durasi dalam jam ke string "X jam Y menit".
 * @param {number} hours
 * @returns {string}
 */
function formatDuration(hours) {
  if (hours < 1) return `${Math.round(hours * 60)} menit`;
  const h = Math.floor(hours);
  const m = Math.round((hours - h) * 60);
  return m > 0 ? `${h} jam ${m} menit` : `${h} jam`;
}

/**
 * Generate emoji bar chart (simple visualization).
 * @param {number} count
 * @param {number} maxCount
 * @returns {string}
 */
function bar(count, maxCount) {
  const bars = maxCount > 0 ? Math.max(1, Math.round((count / maxCount) * 10)) : 1;
  return '█'.repeat(bars);
}

/**
 * Main report generator.
 *
 * @param {object} db - Supabase client
 * @param {string} command - Raw admin command text
 * @returns {Promise<string>} Formatted report response
 */
export async function reportGenerator(db, command) {
  const { days, statusFilter } = parseCommand(command);

  try {
    // Fetch summary from database
    const summary = await db.getReportSummary(days);

    if (!summary || summary.total === 0) {
      const period = days === 1 ? 'hari ini' : `${days} hari terakhir`;
      return [
        `📊 *LAPORAN KENDALA PRESKAL*\n`,
        `Periode: ${period}\n`,
        `📭 *Belum ada laporan* untuk periode ini.`,
        ``,
        `Semua laporan sudah ditindaklanjuti. 👍`,
      ].join('\n');
    }

    // Build report
    const periodDesc = days === 1
      ? `Hari ini (${new Date().toLocaleDateString('id-ID', { day: '2-digit', month: 'long', year: 'numeric' })})`
      : `${days} hari terakhir`;

    const maxKategori = summary.kategori?.length > 0
      ? Math.max(...summary.kategori.map((k) => k.count))
      : 1;

    const kategoriBlock = summary.kategori && summary.kategori.length > 0
      ? summary.kategori
          .map((k) => `${bar(k.count, maxKategori)}  *${k.kategori}*: ${k.count}`)
          .join('\n')
      : '  (data tidak tersedia)';

    // Hitung persentase
    const resolvedPct = summary.total > 0
      ? Math.round(((summary.resolved + summary.closed) / summary.total) * 100)
      : 0;

    const urgentCount = summary.pending || 0;
    const needsAttention = summary.in_progress || 0;
    const completedCount = (summary.resolved || 0) + (summary.closed || 0);

    const statusEmoji = urgentCount > 5 ? '🔴' : urgentCount > 2 ? '🟡' : '🟢';
    
    const topKategori = summary.kategori && summary.kategori.length > 0
      ? summary.kategori[0]
      : null;

    const report = [
      `📊 *LAPORAN KENDALA PRESKAL*`,
      `${statusEmoji} Status: ${urgentCount > 5 ? 'Perlu Perhatian Segera' : urgentCount > 2 ? 'Normal' : 'Baik'}`,
      `Periode: ${periodDesc}\n`,
      `━━━━━━━━━━━━━━━━━━━━━━`,
      `📈 *STATISTIK KESELURUHAN*`,
      ``,
      `📋 Total Laporan: *${summary.total}*`,
      ``,
      `⏳ *Butuh Tindakan:*`,
      `   🔴 Pending: ${summary.pending} ${summary.pending > 3 ? '⚠️' : ''}`,
      `   🟡 Diproses: ${summary.in_progress}`,
      ``,
      `✅ *Selesai:*`,
      `   🟢 Resolved: ${summary.resolved}`,
      `   ⚪ Closed: ${summary.closed}`,
      ``,
      `📊 Completion Rate: *${resolvedPct}%* ${resolvedPct >= 80 ? '✨' : resolvedPct >= 50 ? '👍' : '⚠️'}`,
      ``,
      `━━━━━━━━━━━━━━━━━━━━━━`,
      `📂 *KATEGORI MASALAH*`,
      ``,
      kategoriBlock,
      ``,
    ];

    if (topKategori) {
      report.push(`🔥 *Trending:* ${topKategori.kategori} (${topKategori.count} kasus)`);
      report.push('');
    }

    if (urgentCount > 0) {
      report.push(`━━━━━━━━━━━━━━━━━━━━━━`);
      report.push(`⚠️ *TINDAKAN DIPERLUKAN*`);
      report.push(``);
      report.push(`${urgentCount} laporan menunggu review Anda.`);
      report.push(`Prioritaskan kategori: ${topKategori ? topKategori.kategori : 'Lihat dashboard'}`);
      report.push('');
    }

    if (statusFilter) {
      report.push(`🔍 Filter aktif: *${statusFilter}*`);
      report.push('');
    }

    report.push(`━━━━━━━━━━━━━━━━━━━━━━`);
    report.push(`🔗 Dashboard Admin:`);
    report.push(`https://preskal.hanzserver.online/admin/reports`);
    report.push('');
    report.push(`💡 *Quick Actions:*`);
    report.push(`• Ketik "laporan preskal hari ini"`);
    report.push(`• Ketik "laporan preskal pending"`);
    report.push(`• Ketik "laporan preskal 30 hari"`);
    report.push('');
    report.push(`_Hermes Bot — ${new Date().toLocaleString('id-ID', { timeZone: 'Asia/Makassar', timeStyle: 'short', dateStyle: 'short' })} WITA_`);

    return report.join('\n');
  } catch (error) {
    console.error('[ReportGenerator] Error:', error);
    return [
      `⚠️ *Gagal generate laporan.*`,
      `Error: ${error.message}`,
      `Coba lagi atau hubungi developer.`,
    ].join('\n');
  }
}
