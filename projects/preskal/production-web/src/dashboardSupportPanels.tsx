import { useEffect, useMemo, useState } from 'react';
import { listAdminEmployeeAttendanceStatus, listAdminUsers } from './adminUserClient';
import type { AdminSecuritySummary, AuthSessionSnapshot } from './auth';
import { appRoutes } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { AdminEmployeeAttendanceStatusRecord, AppUserRecord } from './contracts';
import type { DashboardConnectionState } from './dashboardShell';
import type { AttendanceHistoryEntry } from './attendanceHistory';

function formatDateTime(value: string) {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return parsed.toLocaleString('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function formatAttendanceDate(value: string | null) {
  if (!value) {
    return 'Belum ada tanggal absensi';
  }

  const parsed = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return parsed.toLocaleDateString('id-ID', {
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  });
}

function formatAttendanceClock(value: string | null) {
  return value && value.trim() ? value.slice(0, 5) : '--:--';
}

function getAttendanceStatusLabel(value: string) {
  switch (value) {
    case 'sudah_masuk':
      return 'Sudah absen masuk';
    case 'sudah_pulang':
      return 'Sudah absen pulang';
    default:
      return 'Belum ada absensi';
  }
}

function getAttendanceTypeLabel(value: AttendanceHistoryEntry['attendanceType']) {
  switch (value) {
    case 'masuk':
      return 'Absen Masuk';
    case 'pulang':
      return 'Absen Pulang';
    case 'monitoring':
      return 'Absen Monitoring';
  }
}

function openExternalUrl(url: string) {
  if (typeof window === 'undefined') {
    return false;
  }

  const opened = window.open(url, '_blank', 'noopener,noreferrer');
  return opened !== null;
}

export function DashboardNotificationCenterPanel(props: {
  session: AuthSessionSnapshot;
  connectionState: DashboardConnectionState;
  pendingSyncCount: number;
  profileComplete: boolean;
  adminSecuritySummary?: AdminSecuritySummary | null;
}) {
  const notices = useMemo(() => {
    const nextNotices: Array<{ title: string; body: string; tone: 'neutral' | 'warning' | 'error' | 'success' }> = [
      {
        title: 'Sesi aktif',
        body: `Anda masuk sebagai ${props.session.profile.fullName} (${props.session.session.role}).`,
        tone: 'success',
      },
    ];

    if (props.connectionState !== 'online') {
      nextNotices.push({
        title: 'Koneksi perangkat',
        body:
          props.connectionState === 'offline'
            ? 'Browser sedang offline. Sinkronisasi dan upload absensi bisa tertunda.'
            : 'Koneksi browser sedang tidak stabil. Periksa jaringan sebelum mengirim absensi.',
        tone: 'warning',
      });
    }

    if (!props.profileComplete) {
      nextNotices.push({
        title: 'Profil belum lengkap',
        body: 'Lengkapi data profil utama seperti jabatan, lokasi kerja, dan status pegawai agar alur absensi setara Android.',
        tone: 'warning',
      });
    }

    if (props.pendingSyncCount > 0) {
      nextNotices.push({
        title: 'Sinkronisasi tertunda',
        body: `${props.pendingSyncCount} data masih menunggu sinkronisasi dengan layanan pusat.`,
        tone: 'warning',
      });
    }

    if ((props.adminSecuritySummary?.blockedAttemptCount ?? 0) > 0) {
      nextNotices.push({
        title: 'Keamanan admin',
        body: `${props.adminSecuritySummary?.blockedAttemptCount ?? 0} percobaan akses admin tanpa hak sudah dicatat.`,
        tone: 'error',
      });
    }

    return nextNotices;
  }, [props.adminSecuritySummary?.blockedAttemptCount, props.connectionState, props.pendingSyncCount, props.profileComplete, props.session.profile.fullName, props.session.session.role]);

  return (
    <section className="dashboard-support-panel stack" data-testid="dashboard-notification-panel">
      <div className="dashboard-placeholder-header">
        <div>
          <p className="eyebrow">Pusat notifikasi</p>
          <h2>Notifikasi & status perangkat</h2>
          <p className="subtitle">Ringkasan status yang paling relevan untuk pemakaian mobile browser hari ini.</p>
        </div>
        <span className="dashboard-state-badge neutral">{notices.length} info</span>
      </div>

      <div className="dashboard-support-list">
        {notices.map((notice) => (
          <article className="dashboard-support-item" key={notice.title}>
            <span className={`dashboard-state-badge ${notice.tone}`}>{notice.title}</span>
            <p>{notice.body}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

export function DashboardProfilePanel(props: { session: AuthSessionSnapshot }) {
  return (
    <section className="dashboard-support-panel stack" data-testid="dashboard-profile-panel">
      <div className="dashboard-placeholder-header">
        <div>
          <p className="eyebrow">Profil pegawai</p>
          <h2>Profil & pengaturan dasar</h2>
          <p className="subtitle">Ringkasan data kerja yang dipakai ulang oleh alur absensi web agar tetap konsisten dengan Android.</p>
        </div>
        <span className="dashboard-state-badge neutral">{props.session.session.role}</span>
      </div>

      <dl className="summary-grid" aria-label="Ringkasan profil pegawai">
        <div>
          <dt>Nama lengkap</dt>
          <dd>{props.session.profile.fullName}</dd>
        </div>
        <div>
          <dt>Username</dt>
          <dd>{props.session.session.username}</dd>
        </div>
        <div>
          <dt>NIK/NIP</dt>
          <dd>{props.session.profile.nikNip}</dd>
        </div>
        <div>
          <dt>Jabatan</dt>
          <dd>{props.session.profile.jabatan || 'Belum diatur'}</dd>
        </div>
        <div>
          <dt>Status pegawai</dt>
          <dd>{props.session.profile.statusPegawai || 'Belum diatur'}</dd>
        </div>
        <div>
          <dt>Lokasi kerja</dt>
          <dd>{props.session.profile.workLocation || 'Belum diatur'}</dd>
        </div>
        <div>
          <dt>Koordinat kerja</dt>
          <dd>
            {props.session.profile.workLat === null || props.session.profile.workLng === null
              ? 'Belum diatur'
              : `${props.session.profile.workLat.toFixed(6)}, ${props.session.profile.workLng.toFixed(6)}`}
          </dd>
        </div>
        <div>
          <dt>Radius kerja</dt>
          <dd>{props.session.profile.workRadiusMeters} m</dd>
        </div>
      </dl>
    </section>
  );
}

export function MonitoringHistoryPanel(props: { entries: AttendanceHistoryEntry[] }) {
  return (
    <section className="dashboard-support-panel stack" data-testid="dashboard-monitoring-history-panel">
      <div className="dashboard-placeholder-header">
        <div>
          <p className="eyebrow">Riwayat monitoring</p>
          <h2>Riwayat Monitoring</h2>
          <p className="subtitle">Riwayat lokal ini menampilkan hasil presensi web terbaru yang berhasil dikirim dari browser aktif.</p>
        </div>
        <span className="dashboard-state-badge neutral">{props.entries.length} riwayat</span>
      </div>

      {props.entries.length === 0 ? (
        <div className="status-banner neutral" role="status">
          Belum ada riwayat presensi web yang tersimpan. Lakukan absensi sukses terlebih dahulu agar riwayat monitoring muncul di sini.
        </div>
      ) : (
        <div className="dashboard-support-list">
          {props.entries.map((entry) => (
            <article className="dashboard-support-item" key={entry.id}>
              <div className="dashboard-menu-title-row">
                <strong>{getAttendanceTypeLabel(entry.attendanceType)}</strong>
                <span className="dashboard-menu-pill">{entry.snvt || 'SNVT belum diisi'}</span>
              </div>
              <p>{formatDateTime(entry.capturedAt)}</p>
              <p>{entry.address || entry.workLocation}</p>
              <small>
                {entry.profileName} • {entry.identityNumber} • {entry.latitude.toFixed(6)}, {entry.longitude.toFixed(6)}
              </small>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

export function DisciplineGuidePanel() {
  return (
    <section className="dashboard-support-panel stack" data-testid="dashboard-discipline-guide-panel">
      <div className="dashboard-placeholder-header">
        <div>
          <p className="eyebrow">Panduan resmi</p>
          <h2>Aturan Disiplin Pegawai</h2>
          <p className="subtitle">Web mengikuti Android: tombol ini membuka dokumen panduan disiplin resmi di tab baru.</p>
        </div>
      </div>
      <div className="status-banner neutral" role="status">
        Dokumen panduan dibuka melalui tautan eksternal resmi agar isi dan formatnya tetap sama dengan yang digunakan di aplikasi Android.
      </div>
      <div className="button-row">
        <button
          className="primary-button"
          type="button"
          onClick={() => openExternalUrl('https://drive.google.com/file/d/1qDdY2-0F5qqI0B5zlggypYz9_y31TKIJ/view?usp=sharing')}
        >
          Buka Panduan Disiplin
        </button>
      </div>
    </section>
  );
}

export function ReportApplicationPanel() {
  return (
    <section className="dashboard-support-panel stack" data-testid="dashboard-report-application-panel">
      <div className="dashboard-placeholder-header">
        <div>
          <p className="eyebrow">Dukungan aplikasi</p>
          <h2>Lapor Aplikasi</h2>
          <p className="subtitle">Web mengikuti Android: laporan gangguan diarahkan ke WhatsApp dengan template pesan yang sudah siap.</p>
        </div>
      </div>
      <div className="status-banner neutral" role="status">
        Siapkan kategori kendala, ringkasan masalah, dan screenshot sebelum mengirim laporan agar tim teknis lebih cepat menindaklanjuti.
      </div>
      <div className="button-row">
        <button
          className="primary-button"
          type="button"
          onClick={() =>
            openExternalUrl(
              `https://wa.me/6289613256502?text=${encodeURIComponent(`*LAPORAN KENDALA APLIKASI*\n---------------------------------------\n*Kategori:* Error / Permasalahan\n*Uraian Kendala:* Izin menyampaikan, ada kendala pada ................................\n\n_(Mohon tambahkan lampiran foto/screenshot jika perlu)_`)}`,
            )
          }
        >
          Buka WhatsApp Laporan
        </button>
      </div>
    </section>
  );
}

export function AdminEmployeeMonitoringPanel(props: {
  session: AuthSessionSnapshot;
  runtimeConfig: RuntimeConfig;
  onNavigate?: (route: string) => void;
}) {
  const [users, setUsers] = useState<AdminEmployeeAttendanceStatusRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (props.session.session.role !== 'admin') {
      return;
    }

    let cancelled = false;
    void (async () => {
      setIsLoading(true);
      try {
        const nextUsers = await listAdminEmployeeAttendanceStatus({
          config: props.runtimeConfig,
          session: props.session,
        });
        if (!cancelled) {
          setUsers(nextUsers);
          setErrorMessage(null);
        }
      } catch (error) {
        if (!cancelled) {
          setUsers([]);
          setErrorMessage(error instanceof Error ? error.message : 'Daftar pegawai belum dapat dimuat.');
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
  }, [props.runtimeConfig, props.session]);

  const summary = useMemo(
    () => ({
      total: users.length,
      admin: 0,
      pegawai: users.length,
      aktif: users.filter((user) => user.status_kehadiran !== 'belum_absen').length,
    }),
    [users],
  );

  return (
    <section className="dashboard-support-panel stack" data-testid="dashboard-admin-monitoring-panel">
      <div className="dashboard-placeholder-header">
        <div>
          <p className="eyebrow">Panel admin aktif</p>
          <h2>Lihat Semua Pegawai</h2>
          <p className="subtitle">Tampilan mobile-browser ini menampilkan status dan waktu absensi terakhir pegawai dari RPC attendance admin.</p>
        </div>
        <span className={`dashboard-state-badge ${isLoading ? 'warning' : 'neutral'}`}>
          {isLoading ? 'Memuat…' : `${summary.total} pegawai`}
        </span>
      </div>

      <dl className="summary-grid" aria-label="Ringkasan monitoring pegawai">
        <div>
          <dt>Total</dt>
          <dd>{summary.total}</dd>
        </div>
        <div>
          <dt>Aktif</dt>
          <dd>{summary.aktif}</dd>
        </div>
        <div>
          <dt>Admin</dt>
          <dd>{summary.admin}</dd>
        </div>
        <div>
          <dt>Pegawai</dt>
          <dd>{summary.pegawai}</dd>
        </div>
      </dl>

      {errorMessage ? (
        <div className="status-banner warning" role="status">
          {errorMessage}
        </div>
      ) : null}

      <div className="dashboard-support-list">
        {users.map((user) => (
          <article
            className="dashboard-support-item dashboard-support-item-clickable"
            key={`${user.nik}-${user.tanggal_data ?? 'no-date'}`}
            onClick={() => {
              if (props.onNavigate) {
                props.onNavigate(
                  `${appRoutes.adminUserDetail}?username=${encodeURIComponent(user.nik)}&from=/admin-employees`,
                );
              }
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                if (props.onNavigate) {
                  props.onNavigate(
                    `${appRoutes.adminUserDetail}?username=${encodeURIComponent(user.nik)}&from=/admin-employees`,
                  );
                }
              }
            }}
            role="button"
            tabIndex={0}
            aria-label={`Lihat detail kehadiran ${user.nama}`}
          >
            <div className="dashboard-menu-title-row">
              <strong>{user.nama}</strong>
              <span
                className={`dashboard-menu-pill ${user.status_kehadiran === 'belum_absen' ? 'dashboard-menu-pill-muted' : ''}`}
              >
                {getAttendanceStatusLabel(user.status_kehadiran)}
              </span>
            </div>
            <p>{user.jabatan || 'Jabatan belum diatur'}</p>
            <small>
              {user.work_location || 'Lokasi kerja belum diatur'} • {user.nik}
            </small>
            <div
              style={{
                marginTop: 10,
                padding: '12px 14px',
                borderRadius: 12,
                background: '#f8fafc',
                border: '1px solid #dbeafe',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  gap: 12,
                  flexWrap: 'wrap',
                  marginBottom: 6,
                }}
              >
                <span style={{ fontWeight: 700, color: '#0f172a' }}>Tanggal absensi</span>
                <span style={{ fontWeight: 600, color: '#1e3a8a' }}>{formatAttendanceDate(user.tanggal_data)}</span>
              </div>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(2, minmax(120px, 1fr))',
                  gap: 8,
                }}
              >
                <div>
                  <div style={{ fontSize: '0.78rem', color: '#475569' }}>Jam masuk</div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 800, color: '#166534' }}>
                    {formatAttendanceClock(user.jam_masuk)}
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: '0.78rem', color: '#475569' }}>Jam pulang</div>
                  <div style={{ fontSize: '1.05rem', fontWeight: 800, color: '#9a3412' }}>
                    {formatAttendanceClock(user.jam_pulang)}
                  </div>
                </div>
              </div>
            </div>
            {props.onNavigate ? (
              <button
                className="secondary-button"
                type="button"
                style={{ marginTop: 12, width: '100%' }}
                onClick={(e) => {
                  e.stopPropagation();
                  props.onNavigate?.(
                    `${appRoutes.adminUserDetail}?username=${encodeURIComponent(user.nik)}&from=/admin-employees`,
                  );
                }}
              >
                📋 Lihat Detail Riwayat
              </button>
            ) : null}
          </article>
        ))}
        {!isLoading && users.length === 0 && !errorMessage ? (
          <div className="status-banner neutral" role="status">
            Belum ada data pegawai yang dapat ditampilkan dari RPC admin saat ini.
          </div>
        ) : null}
      </div>
    </section>
  );
}
