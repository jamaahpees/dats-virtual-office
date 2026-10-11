import { useEffect, useState } from 'react';
import type { AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import {
  listAdminLaporan,
  updateLaporanStatus,
  getLaporanSummary,
  type LaporanKendalaRecord,
  type LaporanSummary,
} from './adminUserClient';

export interface AdminLaporanReviewScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onBack: () => void;
}

type StatusFilter = 'all' | 'pending' | 'in_progress' | 'resolved' | 'closed';

function formatTimestamp(timestamp: string): string {
  if (!timestamp) return '-';
  try {
    const d = new Date(timestamp);
    if (Number.isNaN(d.getTime())) return timestamp;
    return d.toLocaleString('id-ID', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return timestamp;
  }
}

function getStatusColor(status: string): string {
  switch (status) {
    case 'pending':
      return '#f59e0b';
    case 'in_progress':
      return '#3b82f6';
    case 'resolved':
      return '#10b981';
    case 'closed':
      return '#6b7280';
    default:
      return '#64748b';
  }
}

function getStatusLabel(status: string): string {
  switch (status) {
    case 'pending':
      return 'Menunggu';
    case 'in_progress':
      return 'Diproses';
    case 'resolved':
      return 'Selesai';
    case 'closed':
      return 'Ditutup';
    default:
      return status;
  }
}

function getKategoriColor(kategori: string): string {
  switch (kategori) {
    case 'Error':
      return '#dc2626';
    case 'Permasalahan':
      return '#f59e0b';
    case 'Saran':
      return '#3b82f6';
    case 'Lainnya':
      return '#6b7280';
    default:
      return '#64748b';
  }
}

export function AdminLaporanReviewScreen(props: AdminLaporanReviewScreenProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('pending');
  const [laporan, setLaporan] = useState<LaporanKendalaRecord[]>([]);
  const [summary, setSummary] = useState<LaporanSummary | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ tone: 'success' | 'warning' | 'error'; text: string } | null>(
    null,
  );
  const [selectedLaporan, setSelectedLaporan] = useState<LaporanKendalaRecord | null>(null);
  const [editingStatus, setEditingStatus] = useState<'pending' | 'in_progress' | 'resolved' | 'closed'>('pending');
  const [editingNotes, setEditingNotes] = useState('');

  const clientDeps = { config: props.runtimeConfig, session: props.session };

  useEffect(() => {
    void loadData();
  }, [statusFilter]);

  async function loadData() {
    setIsLoading(true);
    setStatusMessage(null);
    try {
      const [laporanData, summaryData] = await Promise.all([
        listAdminLaporan(clientDeps, { p_status: statusFilter === 'all' ? null : statusFilter }),
        getLaporanSummary(clientDeps, { p_days: 30 }),
      ]);
      setLaporan(laporanData);
      setSummary(summaryData);
    } catch (e) {
      setStatusMessage({ tone: 'error', text: e instanceof Error ? e.message : 'Gagal memuat data.' });
    } finally {
      setIsLoading(false);
    }
  }

  function handleSelectLaporan(record: LaporanKendalaRecord) {
    setSelectedLaporan(record);
    setEditingStatus(record.status);
    setEditingNotes(record.admin_notes ?? '');
  }

  function handleCloseDetail() {
    setSelectedLaporan(null);
  }

  async function handleUpdateStatus() {
    if (!selectedLaporan) return;

    setIsLoading(true);
    setStatusMessage(null);
    try {
      await updateLaporanStatus(clientDeps, {
        p_laporan_id: selectedLaporan.laporan_id,
        p_status: editingStatus,
        p_admin_notes: editingNotes.trim() || null,
      });
      setStatusMessage({ tone: 'success', text: 'Status laporan berhasil diperbarui.' });
      setSelectedLaporan(null);
      await loadData();
    } catch (e) {
      setStatusMessage({ tone: 'error', text: e instanceof Error ? e.message : 'Gagal memperbarui status.' });
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <div className="screen-container">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Review Laporan Kendala</h1>
      </header>

      <div className="screen-body">
        {statusMessage ? (
          <div className={`status-banner ${statusMessage.tone}`} role="status">
            {statusMessage.text}
          </div>
        ) : null}

        {summary ? (
          <div className="card stack">
            <div>
              <h2>Ringkasan (30 Hari Terakhir)</h2>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: 12 }}>
              <div style={{ padding: 8, background: '#f1f5f9', borderRadius: 6, textAlign: 'center' }}>
                <div style={{ fontSize: 24, fontWeight: 700, color: '#1e293b' }}>{summary.total}</div>
                <div style={{ fontSize: 11, color: '#64748b' }}>Total</div>
              </div>
              <div style={{ padding: 8, background: '#fef3c7', borderRadius: 6, textAlign: 'center' }}>
                <div style={{ fontSize: 24, fontWeight: 700, color: '#f59e0b' }}>{summary.pending}</div>
                <div style={{ fontSize: 11, color: '#92400e' }}>Menunggu</div>
              </div>
              <div style={{ padding: 8, background: '#dbeafe', borderRadius: 6, textAlign: 'center' }}>
                <div style={{ fontSize: 24, fontWeight: 700, color: '#3b82f6' }}>{summary.in_progress}</div>
                <div style={{ fontSize: 11, color: '#1e40af' }}>Diproses</div>
              </div>
              <div style={{ padding: 8, background: '#d1fae5', borderRadius: 6, textAlign: 'center' }}>
                <div style={{ fontSize: 24, fontWeight: 700, color: '#10b981' }}>{summary.resolved}</div>
                <div style={{ fontSize: 11, color: '#065f46' }}>Selesai</div>
              </div>
            </div>
            <div>
              <h3 style={{ fontSize: 14, marginBottom: 8 }}>Per Kategori</h3>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(100px, 1fr))', gap: 8 }}>
                <div style={{ fontSize: 11 }}>
                  <span style={{ color: getKategoriColor('Error'), fontWeight: 700 }}>Error:</span> {summary.by_kategori.Error}
                </div>
                <div style={{ fontSize: 11 }}>
                  <span style={{ color: getKategoriColor('Permasalahan'), fontWeight: 700 }}>Permasalahan:</span>{' '}
                  {summary.by_kategori.Permasalahan}
                </div>
                <div style={{ fontSize: 11 }}>
                  <span style={{ color: getKategoriColor('Saran'), fontWeight: 700 }}>Saran:</span> {summary.by_kategori.Saran}
                </div>
                <div style={{ fontSize: 11 }}>
                  <span style={{ color: getKategoriColor('Lainnya'), fontWeight: 700 }}>Lainnya:</span>{' '}
                  {summary.by_kategori.Lainnya}
                </div>
              </div>
            </div>
          </div>
        ) : null}

        <div className="card stack">
          <div>
            <h2>Filter Status</h2>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {(['all', 'pending', 'in_progress', 'resolved', 'closed'] as const).map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                disabled={isLoading}
                style={{
                  fontSize: 12,
                  padding: '6px 12px',
                  background: statusFilter === status ? '#3b82f6' : '#e2e8f0',
                  color: statusFilter === status ? 'white' : '#334155',
                  border: 'none',
                  borderRadius: 6,
                  cursor: isLoading ? 'not-allowed' : 'pointer',
                  fontWeight: statusFilter === status ? 600 : 400,
                }}
              >
                {status === 'all' ? 'Semua' : getStatusLabel(status)}
              </button>
            ))}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <p style={{ fontSize: 12, color: '#64748b', margin: 0 }}>
              {isLoading ? 'Memuat...' : `${laporan.length} laporan`}
            </p>
            <button
              type="button"
              onClick={() => void loadData()}
              disabled={isLoading}
              style={{
                fontSize: 12,
                padding: '6px 12px',
                background: isLoading ? '#e2e8f0' : '#3b82f6',
                color: isLoading ? '#94a3b8' : 'white',
                border: 'none',
                borderRadius: 6,
                cursor: isLoading ? 'not-allowed' : 'pointer',
                fontWeight: 500,
              }}
            >
              {isLoading ? '⟳ Memuat...' : '🔄 Refresh'}
            </button>
          </div>
        </div>

        {isLoading ? (
          <div className="card">
            <p>Memuat data...</p>
          </div>
        ) : laporan.length === 0 ? (
          <div className="card">
            <p>Tidak ada laporan untuk filter ini.</p>
          </div>
        ) : (
          <div className="stack">
            {laporan.map((record) => (
              <div
                key={record.laporan_id}
                className="card"
                onClick={() => handleSelectLaporan(record)}
                style={{ cursor: 'pointer' }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                      <span style={{ fontSize: 13, fontWeight: 700, color: '#1e293b' }}>{record.laporan_id}</span>
                      <span
                        style={{
                          fontSize: 10,
                          fontWeight: 700,
                          color: getKategoriColor(record.kategori),
                          background: `${getKategoriColor(record.kategori)}15`,
                          padding: '2px 8px',
                          borderRadius: 4,
                        }}
                      >
                        {record.kategori}
                      </span>
                      <span
                        style={{
                          fontSize: 10,
                          fontWeight: 600,
                          color: getStatusColor(record.status),
                          background: `${getStatusColor(record.status)}15`,
                          padding: '2px 8px',
                          borderRadius: 4,
                        }}
                      >
                        {getStatusLabel(record.status)}
                      </span>
                    </div>
                    <p style={{ fontSize: 12, color: '#64748b', marginBottom: 4 }}>
                      {record.sender_name} • {record.contact_info}
                    </p>
                    <p style={{ fontSize: 13, color: '#1e293b', marginBottom: 4 }}>
                      {record.uraian.length > 100 ? `${record.uraian.slice(0, 100)}...` : record.uraian}
                    </p>
                    <p style={{ fontSize: 11, color: '#94a3b8' }}>{formatTimestamp(record.created_at)}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}

        {selectedLaporan ? (
          <div
            style={{
              position: 'fixed',
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
              background: 'rgba(0,0,0,0.5)',
              zIndex: 1000,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              padding: 16,
            }}
            onClick={handleCloseDetail}
          >
            <div
              className="card"
              style={{ maxWidth: 600, maxHeight: '90vh', overflowY: 'auto', width: '100%' }}
              onClick={(e) => e.stopPropagation()}
            >
              <div className="stack">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <h2 style={{ margin: 0 }}>{selectedLaporan.laporan_id}</h2>
                  <button
                    type="button"
                    onClick={handleCloseDetail}
                    style={{
                      background: 'none',
                      border: 'none',
                      fontSize: 24,
                      cursor: 'pointer',
                      padding: 0,
                      color: '#64748b',
                    }}
                  >
                    ×
                  </button>
                </div>

                <div>
                  <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color: getKategoriColor(selectedLaporan.kategori),
                        background: `${getKategoriColor(selectedLaporan.kategori)}15`,
                        padding: '4px 12px',
                        borderRadius: 6,
                      }}
                    >
                      {selectedLaporan.kategori}
                    </span>
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 600,
                        color: getStatusColor(selectedLaporan.status),
                        background: `${getStatusColor(selectedLaporan.status)}15`,
                        padding: '4px 12px',
                        borderRadius: 6,
                      }}
                    >
                      {getStatusLabel(selectedLaporan.status)}
                    </span>
                  </div>
                  <p style={{ fontSize: 12, color: '#64748b', marginBottom: 4 }}>
                    <strong>Pengirim:</strong> {selectedLaporan.sender_name}
                  </p>
                  <p style={{ fontSize: 12, color: '#64748b', marginBottom: 4 }}>
                    <strong>Kontak:</strong> {selectedLaporan.contact_info}
                    {selectedLaporan.wa_number ? ` (WA: ${selectedLaporan.wa_number})` : ''}
                  </p>
                  <p style={{ fontSize: 12, color: '#64748b', marginBottom: 8 }}>
                    <strong>Waktu:</strong> {formatTimestamp(selectedLaporan.created_at)}
                  </p>
                </div>

                <div>
                  <h3 style={{ fontSize: 14, marginBottom: 8 }}>Uraian</h3>
                  <p style={{ fontSize: 13, color: '#1e293b', whiteSpace: 'pre-wrap' }}>{selectedLaporan.uraian}</p>
                </div>

                {selectedLaporan.media_url ? (
                  <div>
                    <h3 style={{ fontSize: 14, marginBottom: 8 }}>Media</h3>
                    <a
                      href={selectedLaporan.media_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{ fontSize: 12, color: '#3b82f6' }}
                    >
                      Lihat Media →
                    </a>
                  </div>
                ) : null}

                {selectedLaporan.admin_notes ? (
                  <div>
                    <h3 style={{ fontSize: 14, marginBottom: 8 }}>Catatan Admin Sebelumnya</h3>
                    <p style={{ fontSize: 12, color: '#64748b', whiteSpace: 'pre-wrap' }}>
                      {selectedLaporan.admin_notes}
                    </p>
                  </div>
                ) : null}

                <div className="stack">
                  <h3 style={{ fontSize: 14, marginBottom: 8 }}>Update Status</h3>
                  <label className="field">
                    <span>Status Baru</span>
                    <select value={editingStatus} onChange={(e) => setEditingStatus(e.target.value as any)}>
                      <option value="pending">Menunggu</option>
                      <option value="in_progress">Diproses</option>
                      <option value="resolved">Selesai</option>
                      <option value="closed">Ditutup</option>
                    </select>
                  </label>
                  <label className="field">
                    <span>Catatan Admin</span>
                    <textarea
                      value={editingNotes}
                      onChange={(e) => setEditingNotes(e.target.value)}
                      placeholder="Tambahkan catatan untuk laporan ini..."
                      rows={4}
                      style={{ resize: 'vertical' }}
                    />
                  </label>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button
                      className="primary-button"
                      type="button"
                      onClick={() => void handleUpdateStatus()}
                      disabled={isLoading}
                    >
                      {isLoading ? 'Menyimpan...' : 'Simpan Perubahan'}
                    </button>
                    <button className="secondary-button" type="button" onClick={handleCloseDetail} disabled={isLoading}>
                      Batal
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
