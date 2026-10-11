import type { AppRoute, AuthSessionSnapshot } from './auth';
import type { AdminSecuritySummary } from './auth';
import { loadAttendanceHistory, type AttendanceHistoryEntry } from './attendanceHistory';
import { useState } from 'react';

// ─── Profile Screen ───────────────────────────────────────────────────────────

export function ProfileScreen(props: {
  session: AuthSessionSnapshot;
  onBack: () => void;
}) {
  const p = props.session.profile;
  const s = props.session.session;

  return (
    <div className="screen-container">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Profil Saya</h1>
      </header>

      <div className="screen-body">
        {/* Avatar card */}
        <div className="profile-avatar-card">
          <div className="profile-avatar-circle" aria-hidden="true">
            {(p.fullName || s.username).charAt(0).toUpperCase()}
          </div>
          <div className="profile-avatar-info">
            <p className="profile-name">{p.fullName || s.username}</p>
            <p className="profile-role-badge">{s.role === 'admin' ? 'Admin' : 'Pegawai'}</p>
          </div>
        </div>

        {/* Detail list */}
        <div className="profile-detail-card">
          <ProfileDetailRow label="Username" value={s.username} />
          <ProfileDetailRow label="NIK/NIP" value={p.nikNip || '—'} />
          <ProfileDetailRow label="Jabatan" value={p.jabatan || '—'} />
          <ProfileDetailRow label="Status Pegawai" value={p.statusPegawai || '—'} />
          <ProfileDetailRow label="Lokasi Kerja" value={p.workLocation || '—'} />
          <ProfileDetailRow
            label="Koordinat Kerja"
            value={p.workLat && p.workLng ? `${p.workLat}, ${p.workLng}` : '—'}
          />
          <ProfileDetailRow
            label="Radius Absen"
            value={p.workRadiusMeters ? `${p.workRadiusMeters} meter` : '—'}
          />
        </div>

        <p className="screen-footer-note">
          Untuk mengubah data profil, hubungi admin sistem.
        </p>
      </div>
    </div>
  );
}

function ProfileDetailRow(props: { label: string; value: string }) {
  return (
    <div className="profile-detail-row">
      <span className="profile-detail-label">{props.label}</span>
      <span className="profile-detail-value">{props.value}</span>
    </div>
  );
}

// ─── Monitoring History Screen ────────────────────────────────────────────────

export function MonitoringHistoryScreen(props: {
  onBack: () => void;
}) {
  const [history] = useState<AttendanceHistoryEntry[]>(() => {
    if (typeof window === 'undefined') return [];
    return loadAttendanceHistory(window.localStorage);
  });

  const recent = [...history].reverse().slice(0, 50);

  const typeLabel: Record<string, string> = {
    masuk: 'Absen Masuk',
    pulang: 'Absen Pulang',
    monitoring: 'Monitoring',
  };

  return (
    <div className="screen-container">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Riwayat Monitoring</h1>
      </header>

      <div className="screen-body">
        {recent.length === 0 ? (
          <div className="screen-empty-state">
            <p>Belum ada riwayat presensi di perangkat ini.</p>
            <p className="screen-empty-note">Data tersimpan secara lokal di browser Anda.</p>
          </div>
        ) : (
          <div className="history-list">
            {recent.map((entry) => (
              <div key={entry.id} className="history-item-card">
                <div className="history-item-header">
                  <span className="history-type-badge">
                    {typeLabel[entry.attendanceType] ?? entry.attendanceType}
                  </span>
                  <span className="history-time">
                    {new Date(entry.capturedAt).toLocaleString('id-ID', {
                      day: '2-digit',
                      month: 'short',
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                </div>
                <p className="history-address">{entry.address || `${entry.latitude}, ${entry.longitude}`}</p>
                <p className="history-name">{entry.profileName}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Notifications Screen ─────────────────────────────────────────────────────

export function NotificationsScreen(props: {
  session: AuthSessionSnapshot;
  adminSecuritySummary?: AdminSecuritySummary | null;
  onBack: () => void;
}) {
  const p = props.session.profile;
  const summary = props.adminSecuritySummary;
  const isAdmin = props.session.session.role === 'admin';

  const notices: { icon: string; title: string; body: string; tone: 'info' | 'warn' | 'error' }[] = [];

  // Profile incomplete
  if (!p.fullName || !p.nikNip || !p.workLocation) {
    notices.push({
      icon: '⚠️',
      title: 'Profil Belum Lengkap',
      body: 'Lengkapi data profil sebelum melakukan absensi. Hubungi admin untuk update data.',
      tone: 'warn',
    });
  }

  // Admin security
  if (isAdmin && summary && summary.blockedAttemptCount > 0) {
    notices.push({
      icon: '🔒',
      title: `${summary.blockedAttemptCount} Akses Admin Diblokir`,
      body: summary.lastBlockedAttemptAt
        ? `Terakhir: ${new Date(summary.lastBlockedAttemptAt).toLocaleString('id-ID')}`
        : 'Ada percobaan akses tidak sah.',
      tone: 'error',
    });
  }

  if (notices.length === 0) {
    notices.push({
      icon: '✅',
      title: 'Semua Baik',
      body: 'Tidak ada notifikasi penting saat ini.',
      tone: 'info',
    });
  }

  return (
    <div className="screen-container">
      <header className="screen-appbar">
        <button className="screen-back-button" aria-label="Kembali" onClick={props.onBack} type="button">
          <span aria-hidden="true">←</span>
        </button>
        <h1 className="screen-title">Notifikasi</h1>
      </header>

      <div className="screen-body">
        <div className="notification-list">
          {notices.map((n, i) => (
            <div key={i} className={`notification-item tone-${n.tone}`}>
              <span className="notification-icon" aria-hidden="true">{n.icon}</span>
              <div>
                <p className="notification-title">{n.title}</p>
                <p className="notification-body">{n.body}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ─── Admin Employees Screen ────────────────────────────────────────────────────

export { AdminEmployeeMonitoringPanel as AdminEmployeesScreen } from './dashboardSupportPanels';
