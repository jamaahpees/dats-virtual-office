import { useEffect, useMemo, useState } from 'react';
import type { AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AdminEmployeeAttendanceStatusRecord } from './contracts';
import { listAdminAttendanceRecordsByDateRange, setAdminAttendanceDetail, applyAdminBatchSa } from './adminUserClient';

export interface AdminPerbaikanDetailScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onBack: () => void;
}

function formatDateIndonesia(s: string): string {
  const d = new Date(`${s}T00:00:00`);
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' });
}

function buildDayHeaders(start: string, end: string): string[] {
  const s = new Date(`${start}T00:00:00`);
  const e = new Date(`${end}T00:00:00`);
  if (Number.isNaN(s.getTime()) || Number.isNaN(e.getTime()) || s > e) return [];
  const out: string[] = [];
  const cur = new Date(s);
  while (cur <= e) {
    const y = cur.getFullYear();
    const m = String(cur.getMonth() + 1).padStart(2, '0');
    const d = String(cur.getDate()).padStart(2, '0');
    out.push(`${y}-${m}-${d}`);
    cur.setDate(cur.getDate() + 1);
  }
  return out;
}

interface EmployeeRow {
  nik: string;
  nama: string;
  records: Map<string, AdminEmployeeAttendanceStatusRecord>;
}

function aggregateRecords(recs: AdminEmployeeAttendanceStatusRecord[]): Map<string, EmployeeRow> {
  const map = new Map<string, EmployeeRow>();
  for (const r of recs) {
    let row = map.get(r.nik);
    if (!row) {
      row = { nik: r.nik, nama: r.nama || r.nik, records: new Map() };
      map.set(r.nik, row);
    }
    if (r.tanggal_data) row.records.set(r.tanggal_data, r);
  }
  return map;
}

function todayStr(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function AdminPerbaikanDetailScreen(props: AdminPerbaikanDetailScreenProps) {
  const [startDate, setStartDate] = useState(todayStr());
  const [endDate, setEndDate] = useState(todayStr());
  const [searchQuery, setSearchQuery] = useState('');
  const [records, setRecords] = useState<AdminEmployeeAttendanceStatusRecord[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ tone: 'success' | 'warning' | 'error'; text: string } | null>(null);
  const [editingCell, setEditingCell] = useState<{ nik: string; tanggal: string } | null>(null);

  const clientDeps = { config: props.runtimeConfig, session: props.session };

  useEffect(() => {
    if (!startDate || !endDate || endDate < startDate) return;
    void loadData();
  }, [startDate, endDate]);

  async function loadData() {
    setIsLoading(true);
    setStatusMessage(null);
    try {
      const data = await listAdminAttendanceRecordsByDateRange(clientDeps, startDate, endDate);
      setRecords(data);
    } catch (e) {
      setStatusMessage({ tone: 'error', text: e instanceof Error ? e.message : 'Gagal memuat data.' });
    } finally {
      setIsLoading(false);
    }
  }

  const days = useMemo(() => buildDayHeaders(startDate, endDate), [startDate, endDate]);
  const aggregated = useMemo(() => aggregateRecords(records), [records]);
  const employees = useMemo(() => {
    const list = Array.from(aggregated.values());
    const q = searchQuery.trim().toLowerCase();
    if (!q) return list;
    return list.filter((e) => e.nama.toLowerCase().includes(q) || e.nik.toLowerCase().includes(q));
  }, [aggregated, searchQuery]);

  function closeEditor() {
    setEditingCell(null);
  }

  async function handleSaveJamMasuk(nik: string, tanggal: string, jamMasuk: string, jamPulang: string) {
    console.log('[DEBUG] handleSaveJamMasuk called:', { nik, tanggal, jamMasuk, jamPulang });
    try {
      const params = {
        p_nik: nik,
        p_tanggal: tanggal,
        p_jam_masuk: jamMasuk ? `${jamMasuk}:00` : null,
        p_jam_pulang: jamPulang ? `${jamPulang}:00` : null,
      };
      console.log('[DEBUG] Calling setAdminAttendanceDetail with:', params);
      const result = await setAdminAttendanceDetail(clientDeps, params);
      console.log('[DEBUG] setAdminAttendanceDetail result:', result);
      setStatusMessage({ tone: 'success', text: 'Jam masuk/pulang berhasil disimpan.' });
      closeEditor();
      await loadData();
    } catch (e) {
      console.error('[ERROR] handleSaveJamMasuk failed:', e);
      const errorMsg = e instanceof Error ? e.message : 'Gagal menyimpan.';
      console.error('[ERROR] Error message:', errorMsg);
      setStatusMessage({ tone: 'error', text: errorMsg });
    }
  }

  async function handleSetSa(nik: string, tanggal: string, saType: 'izin' | 'sakit' | 'cuti' | null) {
    console.log('[DEBUG] handleSetSa called:', { nik, tanggal, saType });
    try {
      if (saType) {
        const result = await applyAdminBatchSa(clientDeps, { p_start_date: tanggal, p_end_date: tanggal, p_sa_type: saType, p_target_nik: nik });
        console.log('[DEBUG] applyAdminBatchSa result:', result);
      }
      setStatusMessage({
        tone: 'success',
        text: saType ? `${saType.toUpperCase()} diterapkan untuk tanggal ${tanggal}.` : 'Izin/cuti/sakit dihapus.',
      });
      closeEditor();
      await loadData();
    } catch (e) {
      console.error('[ERROR] handleSetSa failed:', e);
      const errorMsg = e instanceof Error ? e.message : 'Gagal menyimpan.';
      console.error('[ERROR] Error message:', errorMsg);
      setStatusMessage({ tone: 'error', text: errorMsg });
    }
  }

  function renderCell(row: EmployeeRow, day: string) {
    const rec = row.records.get(day);
    const editing = editingCell?.nik === row.nik && editingCell?.tanggal === day;

    if (editing) {
      return (
        <CellEditor
          key={day}
          nama={row.nama}
          tanggal={day}
          initialMasuk={rec?.jam_masuk?.slice(0, 5) || ''}
          initialPulang={rec?.jam_pulang?.slice(0, 5) || ''}
          initialSaType={rec?.sa_type || null}
          onSave={(m, p) => handleSaveJamMasuk(row.nik, day, m, p)}
          onSetSa={(t) => handleSetSa(row.nik, day, t)}
          onClose={closeEditor}
        />
      );
    }

    return (
      <td
        key={day}
        className="perbaikan-cell"
        onClick={() => setEditingCell({ nik: row.nik, tanggal: day })}
        style={{ cursor: 'pointer', fontSize: 11, padding: 4, textAlign: 'center', minWidth: 60 }}
        title="Klik untuk edit"
      >
        {rec?.sa_type ? (
          <span style={{ fontWeight: 700, color: rec.sa_type === 'izin' ? '#b45309' : rec.sa_type === 'sakit' ? '#b91c1c' : '#1e40af' }}>
            {rec.sa_type === 'izin' ? 'I' : rec.sa_type === 'sakit' ? 'S' : 'C'}
          </span>
        ) : rec?.jam_masuk || rec?.jam_pulang ? (
          <span>
            {rec.jam_masuk ? rec.jam_masuk.slice(0, 5) : '—'}
            <br />
            {rec.jam_pulang ? rec.jam_pulang.slice(0, 5) : '—'}
          </span>
        ) : (
          <span style={{ color: '#cbd5e1' }}>—</span>
        )}
      </td>
    );
  }

  return (
    <div className="screen-container wide">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Perbaikan Detail</h1>
      </header>

      <div className="screen-body">
        {statusMessage ? (
          <div className={`status-banner ${statusMessage.tone}`} role="status">
            {statusMessage.text}
          </div>
        ) : null}

        <div className="card stack">
          <div>
            <h2>Periode & Pencarian</h2>
            <p className="subtitle">Pilih rentang tanggal dan pegawai. Klik cell tabel untuk edit jam masuk/pulang atau tandai izin/cuti/sakit.</p>
          </div>
          <div className="admin-user-form-grid">
            <label className="field">
              <span>Tanggal Awal</span>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </label>
            <label className="field">
              <span>Tanggal Akhir</span>
              <input type="date" value={endDate} min={startDate || undefined} onChange={(e) => setEndDate(e.target.value)} />
            </label>
            <label className="field field-span-full">
              <span>Cari Pegawai (Nama / NIK)</span>
              <input type="text" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} placeholder="Ketik untuk memfilter..." />
            </label>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
            <p style={{ fontSize: 12, color: '#64748b', margin: 0 }}>
              {employees.length} pegawai • {days.length} hari ({isLoading ? 'memuat...' : `${records.length} record`})
            </p>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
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
                title="Refresh data dari server"
              >
                {isLoading ? '⟳ Memuat...' : '🔄 Refresh Data'}
              </button>
              <span
                style={{ fontSize: 10, color: '#94a3b8', fontFamily: 'monospace', cursor: 'help' }}
                title="Bundle version - verify you're on latest"
              >
                v.D5sWQHwM
              </span>
            </div>
          </div>
        </div>

        {isLoading ? (
          <div className="card"><p>Memuat data...</p></div>
        ) : days.length === 0 ? (
          <div className="card"><p>Pilih tanggal awal &amp; akhir yang valid.</p></div>
        ) : employees.length === 0 ? (
          <div className="card"><p>Tidak ada pegawai ditemukan untuk filter ini.</p></div>
        ) : (
          <div className="card" style={{ overflowX: 'auto' }}>
            <table className="perbaikan-table" style={{ borderCollapse: 'collapse', fontSize: 12 }}>
              <thead>
                <tr style={{ background: '#f1f5f9' }}>
                  <th style={{ position: 'sticky', left: 0, background: '#f1f5f9', minWidth: 160, padding: 6, textAlign: 'left' }}>Nama</th>
                  <th style={{ position: 'sticky', left: 160, background: '#f1f5f9', minWidth: 120, padding: 6, textAlign: 'left' }}>NIK</th>
                  {days.map((d) => (
                    <th key={d} style={{ minWidth: 60, padding: 4, textAlign: 'center', fontSize: 10 }}>
                      {d.slice(8, 10)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {employees.map((row) => (
                  <tr key={row.nik} style={{ borderTop: '1px solid #e2e8f0' }}>
                    <td style={{ position: 'sticky', left: 0, background: 'white', padding: 6, fontSize: 12 }}>{row.nama}</td>
                    <td style={{ position: 'sticky', left: 160, background: 'white', padding: 6, fontSize: 12 }}>{row.nik}</td>
                    {days.map((d) => renderCell(row, d))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

interface CellEditorProps {
  nama: string;
  tanggal: string;
  initialMasuk: string;
  initialPulang: string;
  initialSaType: string | null;
  onSave: (masuk: string, pulang: string) => void;
  onSetSa: (saType: 'izin' | 'sakit' | 'cuti' | null) => void;
  onClose: () => void;
}

function CellEditor(props: CellEditorProps) {
  const [masuk, setMasuk] = useState(props.initialMasuk);
  const [pulang, setPulang] = useState(props.initialPulang);
  const [saType, setSaType] = useState<'izin' | 'sakit' | 'cuti' | null>(props.initialSaType as any);

  return (
    <td
      key={props.tanggal}
      style={{ background: '#fef3c7', padding: 4, fontSize: 10, minWidth: 220 }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <input type="time" value={masuk} onChange={(e) => setMasuk(e.target.value)} style={{ fontSize: 10, padding: 2 }} />
        <input type="time" value={pulang} onChange={(e) => setPulang(e.target.value)} style={{ fontSize: 10, padding: 2 }} />
        <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
          {(['izin', 'sakit', 'cuti'] as const).map((t) => (
            <label key={t} style={{ fontSize: 9, display: 'flex', alignItems: 'center', gap: 2 }}>
              <input type="radio" name="saType" checked={saType === t} onChange={() => setSaType(t)} />
              {t}
            </label>
          ))}
          {saType ? (
            <button type="button" onClick={() => setSaType(null)} style={{ fontSize: 8, padding: '1px 4px' }}>✕</button>
          ) : null}
        </div>
        <div style={{ display: 'flex', gap: 4 }}>
          <button
            type="button"
            onClick={() => {
              if (saType) {
                props.onSetSa(saType);
              } else {
                props.onSave(masuk, pulang);
              }
            }}
            style={{ fontSize: 10, padding: '2px 8px', background: '#1e40af', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer' }}
          >
            Simpan
          </button>
          {saType ? (
            <button
              type="button"
              onClick={() => props.onSetSa(null)}
              style={{ fontSize: 9, padding: '2px 6px', background: '#dc2626', color: 'white', border: 'none', borderRadius: 4, cursor: 'pointer' }}
            >
              Hapus SA
            </button>
          ) : null}
          <button
            type="button"
            onClick={props.onClose}
            style={{ fontSize: 10, padding: '2px 8px', background: '#e2e8f0', border: 'none', borderRadius: 4, cursor: 'pointer' }}
          >
            Batal
          </button>
        </div>
      </div>
    </td>
  );
}
