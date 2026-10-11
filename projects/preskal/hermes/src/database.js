// ============================================================
// Hermes - Database Client Lokal (SQLite)
// Hermes membuat & mengelola databasenya sendiri di VPS
// ============================================================

import Database from 'better-sqlite3';
import path from 'path';
import { fileURLToPath } from 'url';
import fs from 'fs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

class HermesDatabase {
  constructor() {
    this.db = null;
    this.initialized = false;
  }

  /**
   * Inisialisasi database SQLite lokal.
   * Hermes membuat file .db sendiri di folder data/.
   */
  initialize() {
    const dbPath = process.env.HERMES_DB_PATH || path.join(__dirname, '..', 'data', 'hermes.db');
    const dbDir = path.dirname(dbPath);

    if (!fs.existsSync(dbDir)) {
      fs.mkdirSync(dbDir, { recursive: true });
    }

    this.db = new Database(dbPath);
    this.db.pragma('journal_mode = WAL');
    this.db.pragma('foreign_keys = ON');

    this._createTables();
    this.initialized = true;

    console.log(`✅ Database lokal: ${dbPath}`);
  }

  /**
   * Buat tabel-tabel yang diperlukan.
   * Hermes auto-create semua tabel di first run.
   */
  _createTables() {
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS laporan_kendala (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        laporan_id      TEXT    UNIQUE NOT NULL,
        wa_number       TEXT    NOT NULL,
        sender_name     TEXT    DEFAULT '',
        kategori        TEXT    NOT NULL DEFAULT 'Error',
        uraian          TEXT    NOT NULL DEFAULT '',
        media_url       TEXT    DEFAULT '',
        status          TEXT    NOT NULL DEFAULT 'pending',
        admin_notes     TEXT    DEFAULT '',
        created_at      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
        updated_at      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
        resolved_at     TEXT
      );

      CREATE TABLE IF NOT EXISTS conversation_logs (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        wa_number       TEXT    NOT NULL,
        sender_name     TEXT    DEFAULT '',
        issue_category  TEXT    NOT NULL,
        user_query      TEXT    NOT NULL,
        bot_response    TEXT    NOT NULL,
        escalated       INTEGER DEFAULT 0,
        session_date    TEXT    DEFAULT (date('now')),
        created_at      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
      );

      CREATE INDEX IF NOT EXISTS idx_laporan_wa ON laporan_kendala(wa_number);
      CREATE INDEX IF NOT EXISTS idx_laporan_status ON laporan_kendala(status);
      CREATE INDEX IF NOT EXISTS idx_laporan_created ON laporan_kendala(created_at DESC);
      CREATE INDEX IF NOT EXISTS idx_conversation_wa ON conversation_logs(wa_number);
      CREATE INDEX IF NOT EXISTS idx_conversation_category ON conversation_logs(issue_category);
      CREATE INDEX IF NOT EXISTS idx_conversation_date ON conversation_logs(session_date DESC);
    `);
  }

  /**
   * Generate laporan_id: LK-YYYYMMDD-NNN
   */
  _nextLaporanId() {
    const today = new Date();
    const y = today.getFullYear();
    const m = String(today.getMonth() + 1).padStart(2, '0');
    const d = String(today.getDate()).padStart(2, '0');
    const prefix = `LK-${y}${m}${d}-`;

    const last = this.db.prepare(
      `SELECT laporan_id FROM laporan_kendala WHERE laporan_id LIKE ? ORDER BY laporan_id DESC LIMIT 1`
    ).get(`${prefix}%`);

    let nextNum = 1;
    if (last) {
      const lastNum = parseInt(last.laporan_id.split('-')[3], 10);
      nextNum = lastNum + 1;
    }

    return `${prefix}${String(nextNum).padStart(3, '0')}`;
  }

  /**
   * Insert laporan kendala baru.
   */
  insertLaporan({ waNumber, senderName, kategori, uraian, mediaUrl = '' }) {
    const laporanId = this._nextLaporanId();

    const stmt = this.db.prepare(`
      INSERT INTO laporan_kendala (laporan_id, wa_number, sender_name, kategori, uraian, media_url)
      VALUES (?, ?, ?, ?, ?, ?)
    `);

    stmt.run(laporanId, waNumber, senderName, kategori, uraian, mediaUrl);

    return {
      laporanId,
      status: 'pending',
      createdAt: new Date().toISOString(),
    };
  }

  /**
   * Insert conversation log (1 record per session).
   */
  insertConversationLog({ waNumber, senderName, issueCategory, userQuery, botResponse, escalated = false }) {
    const stmt = this.db.prepare(`
      INSERT INTO conversation_logs (wa_number, sender_name, issue_category, user_query, bot_response, escalated)
      VALUES (?, ?, ?, ?, ?, ?)
    `);

    const result = stmt.run(waNumber, senderName, issueCategory, userQuery, botResponse, escalated ? 1 : 0);

    return { id: result.lastInsertRowid };
  }

  /**
   * Get report summary untuk admin.
   */
  getReportSummary(days = 7) {
    const cutoff = new Date();
    cutoff.setDate(cutoff.getDate() - days);
    const cutoffStr = cutoff.toISOString();

    const rows = this.db.prepare(`
      SELECT * FROM laporan_kendala WHERE created_at >= ? ORDER BY created_at DESC
    `).all(cutoffStr);

    if (rows.length === 0) return { total: 0 };

    const statusCount = { pending: 0, in_progress: 0, resolved: 0, closed: 0 };
    const kategoriCount = {};

    for (const row of rows) {
      if (statusCount[row.status] !== undefined) statusCount[row.status]++;
      kategoriCount[row.kategori] = (kategoriCount[row.kategori] || 0) + 1;
    }

    const kategoriArray = Object.entries(kategoriCount)
      .map(([k, c]) => ({ kategori: k, count: c }))
      .sort((a, b) => b.count - a.count);

    return {
      total: rows.length,
      pending: statusCount.pending,
      in_progress: statusCount.in_progress,
      resolved: statusCount.resolved,
      closed: statusCount.closed,
      kategori: kategoriArray,
    };
  }

  /**
   * Update status laporan.
   */
  updateStatus(laporanId, status, adminNotes = '') {
    const updates = { status };
    if (status === 'resolved') {
      updates.resolved_at = new Date().toISOString();
    }
    if (adminNotes) {
      updates.admin_notes = adminNotes;
    }

    const stmt = this.db.prepare(`
      UPDATE laporan_kendala SET status = ?, updated_at = datetime('now', 'localtime')
      ${status === 'resolved' ? ', resolved_at = ?' : ''}
      ${adminNotes ? ', admin_notes = ?' : ''}
      WHERE laporan_id = ?
    `);

    const params = [status];
    if (status === 'resolved') params.push(updates.resolved_at);
    if (adminNotes) params.push(adminNotes);
    params.push(laporanId);

    stmt.run(...params);
    return true;
  }

  /**
   * Health check.
   */
  healthCheck() {
    try {
      this.db.prepare('SELECT 1').get();
      return true;
    } catch {
      return false;
    }
  }

  /**
   * Close database connection.
   */
  close() {
    if (this.db) {
      this.db.close();
      this.initialized = false;
    }
  }
}

export const dbClient = new HermesDatabase();
