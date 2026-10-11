import { useEffect, useState } from 'react';
import type { AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AdminEmployeeAttendanceStatusRecord, AppUserRecord } from './contracts';
import { listAdminUsers, listAdminEmployeeAttendanceStatus } from './adminUserClient';

export interface AdminUserDetailScreenProps {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  username: string;
  onBack: () => void;
}

function formatDate(dateString: string | null): string {
  if (!dateString) return '-';
  try {
    const date = new Date(`${dateString}T00:00:00`);
    return date.toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' });
  } catch {
    return dateString;
  }
}

function formatTime(timeString: string | null): string {
  if (!timeString || !timeString.trim()) return '--:--';
  return timeString.slice(0, 5);
}

export function AdminUserDetailScreen(props: AdminUserDetailScreenProps) {
  const [user, setUser] = useState<AppUserRecord | null>(null);
  const [attendanceRecords, setAttendanceRecords] = useState<AdminEmployeeAttendanceStatusRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const clientDeps = { config: props.runtimeConfig, session: props.session };

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      setIsLoading(true);
      setErrorMessage(null);

      try {
        const [users, allAttendance] = await Promise.all([
          listAdminUsers(clientDeps),
          listAdminEmployeeAttendanceStatus(clientDeps),
        ]);

        if (cancelled) return;

        const foundUser = users.find((u) => u.username === props.username || u.nik_nip === props.username);
        if (!foundUser) {
          setErrorMessage('User tidak ditemukan.');
          setIsLoading(false);
          return;
        }

        setUser(foundUser);

        // Filter attendance by NIK/username
        const userRecords = allAttendance.filter(
          (record) => record.nik === foundUser.nik_nip || record.nik === foundUser.username
        );
        setAttendanceRecords(userRecords);
      } catch (error) {
        if (!cancelled) {
          setErrorMessage(error instanceof Error ? error.message : 'Gagal memuat data user.');
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [props.username, props.runtimeConfig, props.session]);

  if (isLoading) {
    return (
      <div className="screen-container">
        <header className="screen-appbar">
          <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
            <span aria-hidden="true">←</span>
          </button>
          <h1 className="screen-title">Detail Pegawai</h1>
        </header>
        <div className="screen-body">
          <div className="card">
            <p style={{ textAlign: 'center', color: '#64748b' }}>Memuat data...</p>
          </div>
        </div>
      </div>
    );
  }

  if (errorMessage || !user) {
    return (
      <div className="screen-container">
        <header className="screen-appbar">
          <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
            <span aria-hidden="true">←</span>
          </button>
          <h1 className="screen-title">Detail Pegawai</h1>
        </header>
        <div className="screen-body">
          <div className="status-banner error" role="alert">
            {errorMessage || 'User tidak ditemukan'}
          </div>
        </div>
      </div>
    );
  }

  const stats = {
    total: attendanceRecords.length,
    hadir: attendanceRecords.filter((r) => r.status_kehadiran !== 'belum_absen').length,
    belumHadir: attendanceRecords.filter((r) => r.status_kehadiran === 'belum_absen').length,
  };

  return (
    <div className="screen-container">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Detail Pegawai</h1>
      </header>

      <div className="screen-body">
        {/* User Info Card */}
        <div className="card stack">
          <div>
            <p className="eyebrow">Informasi Pegawai</p>
            <h2>{user.full_name}</h2>
          </div>

          <dl className="summary-grid">
            <div>
              <dt>Username</dt>
              <dd>{user.username}</dd>
            </div>
            <div>
              <dt>NIK/NIP</dt>
              <dd>{user.nik_nip}</dd>
            </div>
            <div>
              <dt>Role</dt>
              <dd>
                <span className={`badge ${user.role === 'admin' ? 'badge-violet' : 'badge-slate'}`}>
                  {user.role}
                </span>
              </dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <span className={`badge ${user.is_active ? 'badge-emerald' : 'badge-rose'}`}>
                  {user.is_active ? 'Aktif' : 'Nonaktif'}
                </span>
              </dd>
            </div>
            <div>
              <dt>Jabatan</dt>
              <dd>{user.jabatan || '-'}</dd>
            </div>
            <div>
              <dt>Status Pegawai</dt>
              <dd>{user.status_pegawai || '-'}</dd>
            </div>
            <div>
              <dt>Lokasi Kerja</dt>
              <dd>{user.work_location || '-'}</dd>
            </div>
            <div>
              <dt>Radius Kerja</dt>
              <dd>{user.work_radius_meters} m</dd>
            </div>
          </dl>
        </div>

        {/* Attendance Stats */}
        <div className="card stack">
          <div>
            <h3 style={{ margin: 0 }}>Ringkasan Kehadiran</h3>
            <p className="subtitle">Total rekaman absensi pegawai ini</p>
          </div>

          <div className="dashboard-status-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))' }}>
            <div className="dashboard-status-card dashboard-status-indigo">
              <div className="dashboard-status-value">{stats.total}</div>
              <div className="dashboard-status-label">Total Rekaman</div>
            </div>
            <div className="dashboard-status-card dashboard-status-emerald">
              <div className="dashboard-status-value">{stats.hadir}</div>
              <div className="dashboard-status-label">Sudah Absen</div>
            </div>
            <div className="dashboard-status-card dashboard-status-rose">
              <div className="dashboard-status-value">{stats.belumHadir}</div>
              <div className="dashboard-status-label">Belum Absen</div>
            </div>
          </div>
        </div>

        {/* Attendance History Table */}
        <div className="card stack">
          <div>
            <h3 style={{ margin: 0 }}>Riwayat Kehadiran Lengkap</h3>
            <p className="subtitle">Daftar semua rekaman absensi pegawai ini</p>
          </div>

          {attendanceRecords.length === 0 ? (
            <div className="status-banner neutral" role="status">
              Belum ada rekaman absensi untuk pegawai ini.
            </div>
          ) : (
            <div className="admin-user-detail-table-wrapper">
              <table className="admin-user-detail-table">
                <thead>
                  <tr>
                    <th>Tanggal</th>
                    <th>Jam Masuk</th>
                    <th>Jam Pulang</th>
                    <th>Lokasi</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {attendanceRecords.map((record, index) => (
                    <tr key={`${record.nik}-${record.tanggal_data || ''}-${index}`}>
                      <td>{formatDate(record.tanggal_data)}</td>
                      <td className="admin-user-detail-table-center">{formatTime(record.jam_masuk)}</td>
                      <td className="admin-user-detail-table-center">{formatTime(record.jam_pulang)}</td>
                      <td>{record.work_location || '-'}</td>
                      <td className="admin-user-detail-table-center">
                        <span className={`badge ${
                          record.status_kehadiran === 'belum_absen' ? 'badge-slate' : 'badge-emerald'
                        }`}>
                          {record.status_kehadiran === 'belum_absen' ? 'Belum Absen' : 'Hadir'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
