import { useEffect, useMemo, useState } from 'react';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AuthSessionSnapshot, AppRoute } from './auth';
import { listAdminEmployeeAttendanceStatus, listAdminUsers } from './adminUserClient';
import type {
  AdminEmployeeAttendanceStatusRecord,
  AppUserRecord,
} from './contracts';
import { DonutChart, type DonutChartSegment } from './DonutChart';

export interface AdminDashboardScreenProps {
  runtimeConfig: RuntimeConfig;
  session: AuthSessionSnapshot;
  onNavigate: (route: AppRoute) => void;
}

const LOCATION_COLORS: string[] = [
  '#6366F1', // indigo
  '#10B981', // emerald
  '#F59E0B', // amber
  '#EF4444', // red
  '#8B5CF6', // violet
  '#0EA5E9', // sky
  '#EC4899', // pink
  '#14B8A6', // teal
  '#F97316', // orange
  '#84CC16', // lime
];

function formatDateTime(value: string | null): string {
  if (!value) return '-';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString('id-ID', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function formatAttendanceDate(value: string | null): string {
  if (!value) return '-';
  const parsed = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

function getAttendanceStatusBadge(value: string): { label: string; tone: string } {
  switch (value) {
    case 'sudah_masuk':
      return { label: 'Masuk', tone: 'success' };
    case 'sudah_pulang':
      return { label: 'Pulang', tone: 'blue' };
    default:
      return { label: 'Belum Absen', tone: 'warning' };
  }
}

function pickColor(index: number): string {
  return LOCATION_COLORS[index % LOCATION_COLORS.length];
}

export function AdminDashboardScreen(props: AdminDashboardScreenProps) {
  const [users, setUsers] = useState<AppUserRecord[]>([]);
  const [attendance, setAttendance] = useState<AdminEmployeeAttendanceStatusRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    void loadData();
  }, []);

  async function loadData() {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const [usersData, attendanceData] = await Promise.all([
        listAdminUsers({ config: props.runtimeConfig, session: props.session }),
        listAdminEmployeeAttendanceStatus({ config: props.runtimeConfig, session: props.session }),
      ]);
      setUsers(usersData);
      setAttendance(attendanceData);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Terjadi kesalahan');
    } finally {
      setIsLoading(false);
    }
  }

  const locationDistribution: DonutChartSegment[] = useMemo(() => {
    const map = new Map<string, number>();
    attendance.forEach((record) => {
      const loc = record.work_location?.trim() || 'Tidak Diketahui';
      map.set(loc, (map.get(loc) ?? 0) + 1);
    });
    const entries = Array.from(map.entries()).sort((a, b) => b[1] - a[1]);
    return entries.map(([label, value], idx) => ({
      label,
      value,
      color: pickColor(idx),
    }));
  }, [attendance]);

  const recentAttendance = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const source = [...attendance]
      .filter((r) => r.tanggal_data)
      .sort((a, b) => (b.tanggal_data ?? '').localeCompare(a.tanggal_data ?? ''));
    if (!query) return source.slice(0, 10);
    return source.filter((r) =>
      (r.nama?.toLowerCase().includes(query)) ||
      (r.nik?.toLowerCase().includes(query)) ||
      (r.jabatan?.toLowerCase().includes(query)) ||
      (r.work_location?.toLowerCase().includes(query))
    ).slice(0, 50);
  }, [attendance, searchQuery]);

  const filteredAttendanceCount = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return attendance.length;
    return attendance.filter((r) =>
      (r.nama?.toLowerCase().includes(query)) ||
      (r.nik?.toLowerCase().includes(query)) ||
      (r.jabatan?.toLowerCase().includes(query)) ||
      (r.work_location?.toLowerCase().includes(query))
    ).length;
  }, [attendance, searchQuery]);

  const totalPegawai = users.length;
  const totalRecords = attendance.length;
  const uniqueLocations = locationDistribution.length;
  const sudahAbsenCount = attendance.filter((r) => r.status_kehadiran !== 'belum_absen').length;

  function handleBack() {
    props.onNavigate('/dashboard' as AppRoute);
  }

  function handleRefresh() {
    void loadData();
  }

  if (isLoading) {
    return (
      <div className="screen-container">
        <div className="screen-header">
          <button className="secondary-button" type="button" onClick={handleBack} aria-label="Kembali">
            ← Kembali
          </button>
          <h1>Dashboard HRD</h1>
        </div>
        <div className="loading-state">
          <div className="spinner" />
          <p>Memuat data dashboard...</p>
        </div>
      </div>
    );
  }

  if (errorMessage) {
    return (
      <div className="screen-container">
        <div className="screen-header">
          <button className="secondary-button" type="button" onClick={handleBack} aria-label="Kembali">
            ← Kembali
          </button>
          <h1>Dashboard HRD</h1>
        </div>
        <div className="error-state">
          <div className="error-icon">⚠️</div>
          <h2>Gagal Memuat</h2>
          <p>{errorMessage}</p>
          <button className="primary-button" type="button" onClick={handleRefresh}>
            Coba Lagi
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="screen-container admin-dashboard-screen">
      <div className="screen-header">
        <button className="secondary-button" type="button" onClick={handleBack} aria-label="Kembali">
          ← Kembali
        </button>
        <h1>Dashboard HRD</h1>
        <button
          className="secondary-button"
          type="button"
          onClick={handleRefresh}
          aria-label="Refresh"
        >
          🔄 Refresh
        </button>
      </div>

      <section className="dashboard-kpi-grid" aria-label="Indikator Utama">
        <article className="dashboard-kpi-card tone-indigo">
          <p className="dashboard-kpi-label">Total Pegawai</p>
          <p className="dashboard-kpi-value">{totalPegawai}</p>
          <p className="dashboard-kpi-hint">Master Pegawai Aktif</p>
        </article>

        <article className="dashboard-kpi-card tone-emerald">
          <p className="dashboard-kpi-label">Total Rekaman Absen</p>
          <p className="dashboard-kpi-value">{totalRecords}</p>
          <p className="dashboard-kpi-hint">Periode Aktif</p>
        </article>

        <article className="dashboard-kpi-card tone-amber">
          <p className="dashboard-kpi-label">Sudah Absen</p>
          <p className="dashboard-kpi-value">{sudahAbsenCount}</p>
          <p className="dashboard-kpi-hint">
            {totalRecords > 0 ? `${Math.round((sudahAbsenCount / totalRecords) * 100)}% dari total` : 'Belum ada data'}
          </p>
        </article>

        <article className="dashboard-kpi-card tone-violet">
          <p className="dashboard-kpi-label">Jumlah Lokasi</p>
          <p className="dashboard-kpi-value">{uniqueLocations}</p>
          <p className="dashboard-kpi-hint">Lokasi kerja aktif</p>
        </article>
      </section>

      <section className="dashboard-section" aria-label="Distribusi per Lokasi">
        <h2 className="dashboard-section-title">Distribusi Absen per Lokasi</h2>
        <div className="dashboard-section-body">
          <DonutChart
            segments={locationDistribution}
            size={240}
            innerRadius={0.55}
            title={undefined}
          />
        </div>
      </section>

      <section className="dashboard-section" aria-label="10 Riwayat Absensi Terakhir">
        <h2 className="dashboard-section-title">Semua Pegawai</h2>
        <div className="dashboard-search-bar">
          <span className="dashboard-search-icon">🔍</span>
          <input
            className="dashboard-search-input"
            type="text"
            placeholder="Cari Nama / NIK / Jabatan / Lokasi..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            aria-label="Pencarian pegawai"
          />
          {searchQuery ? (
            <button className="dashboard-search-clear" type="button" onClick={() => setSearchQuery('')} aria-label="Hapus pencarian">
              ✕
            </button>
          ) : null}
        </div>
        {searchQuery ? (
          <p className="dashboard-search-count">
            Menampilkan {filteredAttendanceCount} dari {attendance.length} pegawai
          </p>
        ) : null}
        <div className="dashboard-table-wrapper">
          {recentAttendance.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">📋</div>
              <h2>Belum Ada Data</h2>
              <p>Belum ada catatan absensi yang tercatat</p>
            </div>
          ) : (
            <table className="dashboard-table">
              <thead>
                <tr>
                  <th>Tanggal</th>
                  <th>Jam Masuk</th>
                  <th>Nama</th>
                  <th>NIK/NIP</th>
                  <th>Lokasi</th>
                  <th>Jam Pulang</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {recentAttendance.map((record, idx) => {
                  const badge = getAttendanceStatusBadge(record.status_kehadiran);
                  return (
                    <tr key={`${record.nik}-${record.tanggal_data}-${idx}`}>
                      <td>{formatAttendanceDate(record.tanggal_data)}</td>
                      <td>{record.jam_masuk ? record.jam_masuk.slice(0, 5) : '--:--'}</td>
                      <td>{record.nama || '-'}</td>
                      <td>{record.nik || '-'}</td>
                      <td>{record.work_location || '-'}</td>
                      <td>{record.jam_pulang ? record.jam_pulang.slice(0, 5) : '--:--'}</td>
                      <td>
                        <span className={`dashboard-state-badge ${badge.tone}`}>{badge.label}</span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>

      <p className="dashboard-source-of-truth">📊 Source of Truth: Supabase DB</p>
    </div>
  );
}
