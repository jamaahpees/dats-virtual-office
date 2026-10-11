// ============================================================
// Hermes - Supabase Database Client
// CRUD operations for laporan_kendala table
// ============================================================

import { createClient } from '@supabase/supabase-js';

/**
 * @class SupabaseClient
 * Database client wrapper untuk Hermes bot.
 * Menggunakan service role key untuk write access.
 */
class SupabaseClient {
  constructor() {
    this.client = null;
    this.initialized = false;
  }

  /**
   * Inisialisasi koneksi Supabase.
   * Memanggil dari .env: SUPABASE_URL, SUPABASE_SERVICE_KEY
   */
  initialize() {
    const url = process.env.SUPABASE_URL;
    const key = process.env.SUPABASE_SERVICE_KEY;

    if (!url || !key) {
      throw new Error('SUPABASE_URL dan SUPABASE_SERVICE_KEY wajib diisi di .env');
    }

    if (!url.startsWith('https://')) {
      throw new Error('SUPABASE_URL harus dimulai dengan https://');
    }

    this.client = createClient(url, key, {
      auth: {
        autoRefreshToken: false,
        persistSession: false,
      },
      db: {
        schema: 'public',
      },
    });

    this.initialized = true;
  }

  /**
   * Pastikan client sudah diinisialisasi.
   */
  _checkInit() {
    if (!this.initialized || !this.client) {
      throw new Error('Supabase client belum diinisialisasi. Panggil initialize() dulu.');
    }
  }

  /**
   * Insert laporan kendala baru ke database.
   *
   * @param {object} params
   * @param {string} params.waNumber - Nomor WhatsApp pengirim
   * @param {string} params.senderName - Nama pengirim
   * @param {string} params.kategori - Kategori laporan
   * @param {string} params.uraian - Deskripsi kendala
   * @param {string} [params.mediaUrl] - URL media (opsional)
   * @returns {Promise<{ laporanId: string, status: string, createdAt: string }>}
   */
  async insertLaporan({ waNumber, senderName, kategori, uraian, mediaUrl = '' }) {
    this._checkInit();

    // Gunakan RPC untuk generate ID otomatis
    const { data, error } = await this.client
      .rpc('insert_laporan', {
        p_wa_number: waNumber,
        p_sender_name: senderName,
        p_kategori: kategori,
        p_uraian: uraian,
        p_media_url: mediaUrl,
      });

    if (error) {
      // Fallback: insert langsung ke tabel
      console.warn('[SupabaseClient] RPC insert_laporan gagal, fallback ke direct insert:', error.message);

      // Generate ID manual
      const now = new Date();
      const dateStr = now.toISOString().slice(0, 10).replace(/-/g, '');
      const randomSuffix = Math.floor(Math.random() * 999).toString().padStart(3, '0');
      const laporanId = `LK-${dateStr}-${randomSuffix}`;

      const { data: insertData, error: insertError } = await this.client
        .from('laporan_kendala')
        .insert({
          laporan_id: laporanId,
          wa_number: waNumber,
          sender_name: senderName,
          kategori: kategori,
          uraian: uraian,
          media_url: mediaUrl,
          status: 'pending',
        })
        .select('laporan_id, status, created_at')
        .single();

      if (insertError) {
        throw new Error(`Gagal menyimpan laporan: ${insertError.message}`);
      }

      return {
        laporanId: insertData.laporan_id,
        status: insertData.status,
        createdAt: insertData.created_at,
      };
    }

    return {
      laporanId: data.laporan_id,
      status: data.status,
      createdAt: data.created_at,
    };
  }

  /**
   * Ambil ringkasan laporan untuk periode tertentu.
   *
   * @param {number} days - Jumlah hari ke belakang (default: 7)
   * @returns {Promise<object>} Summary data
   */
  async getReportSummary(days = 7) {
    this._checkInit();

    // Hitung tanggal cutoff
    const cutoff = new Date();
    cutoff.setDate(cutoff.getDate() - days);
    const cutoffStr = cutoff.toISOString();

    // Ambil data laporan
    const { data, error } = await this.client
      .from('laporan_kendala')
      .select('*')
      .gte('created_at', cutoffStr)
      .order('created_at', { ascending: false });

    if (error) {
      throw new Error(`Gagal mengambil data laporan: ${error.message}`);
    }

    if (!data || data.length === 0) {
      return { total: 0 };
    }

    // Hitung statistik
    const statusCount = { pending: 0, in_progress: 0, resolved: 0, closed: 0 };
    const kategoriCount = {};

    for (const row of data) {
      if (statusCount[row.status] !== undefined) statusCount[row.status]++;
      kategoriCount[row.kategori] = (kategoriCount[row.kategori] || 0) + 1;
    }

    const kategoriArray = Object.entries(kategoriCount)
      .map(([k, c]) => ({ kategori: k, count: c }))
      .sort((a, b) => b.count - a.count);

    return {
      total: data.length,
      pending: statusCount.pending,
      in_progress: statusCount.in_progress,
      resolved: statusCount.resolved,
      closed: statusCount.closed,
      kategori: kategoriArray,
    };
  }

  /**
   * Update status laporan.
   *
   * @param {string} laporanId - ID laporan (LK-YYYYMMDD-NNN)
   * @param {string} status - Status baru (pending/in_progress/resolved/closed)
   * @param {string} adminNotes - Catatan admin (opsional)
   * @returns {Promise<boolean>}
   */
  async updateStatus(laporanId, status, adminNotes = '') {
    this._checkInit();

    const updateData = { status };

    if (status === 'resolved') {
      updateData.resolved_at = new Date().toISOString();
    }

    if (adminNotes) {
      updateData.admin_notes = adminNotes;
    }

    const { error } = await this.client
      .from('laporan_kendala')
      .update(updateData)
      .eq('laporan_id', laporanId);

    if (error) {
      throw new Error(`Gagal update status: ${error.message}`);
    }

    return true;
  }

  /**
   * Insert conversation log (summary, bukan per-message).
   *
   * @param {object} params
   * @param {string} params.waNumber
   * @param {string} params.senderName
   * @param {string} params.issueCategory - Koneksi, Login, GPS, dll
   * @param {string} params.userQuery - Original message
   * @param {string} params.botResponse - Response type/category
   * @param {boolean} params.escalated
   * @returns {Promise<{ id: string }>}
   */
  async insertConversationLog({ waNumber, senderName, issueCategory, userQuery, botResponse, escalated = false }) {
    this._checkInit();

    const { data, error } = await this.client
      .rpc('insert_conversation_log', {
        p_wa_number: waNumber,
        p_sender_name: senderName,
        p_issue_category: issueCategory,
        p_user_query: userQuery,
        p_bot_response: botResponse,
        p_escalated: escalated,
      });

    if (error) {
      console.warn('[SupabaseClient] RPC insert_conversation_log failed, trying direct insert:', error.message);

      const { data: insertData, error: insertError } = await this.client
        .from('conversation_logs')
        .insert({
          wa_number: waNumber,
          sender_name: senderName,
          issue_category: issueCategory,
          user_query: userQuery,
          bot_response: botResponse,
          escalated: escalated,
        })
        .select('id')
        .single();

      if (insertError) {
        throw new Error(`Gagal menyimpan conversation log: ${insertError.message}`);
      }

      return { id: insertData.id };
    }

    return { id: data };
  }

  /**
   * Cek koneksi database.
   * @returns {Promise<boolean>}
   */
  async healthCheck() {
    this._checkInit();
    const { error } = await this.client
      .from('laporan_kendala')
      .select('id', { count: 'exact', head: true });

    return !error;
  }
}

// Singleton export
export const supabaseClient = new SupabaseClient();
