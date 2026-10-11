import { useMemo } from 'react';
import type { AdminSecuritySummary, AppRoute, AuthSessionSnapshot } from './auth';
import { appRoutes } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import type { UserRole } from './contracts/auth';
import { specialAttendanceContract } from './contracts/specialAttendance';

export type DashboardConnectionState = 'online' | 'offline' | 'degraded';
export type DashboardMenuTone =
  | 'emerald'
  | 'orange'
  | 'teal'
  | 'sky'
  | 'cyan'
  | 'slate'
  | 'blue'
  | 'rose'
  | 'violet'
  | 'amber';

export interface DashboardMenuItem {
  id: string;
  title: string;
  subtitle: string;
  description: string;
  targetKey: string;
  routeHint?: string;
  badgeText?: string;
  tone: DashboardMenuTone;
}

export interface DashboardMenuGroup {
  id: string;
  title: string;
  items: DashboardMenuItem[];
}

export interface DashboardShellViewProps {
  session: AuthSessionSnapshot;
  activeRoute: AppRoute;
  onNavigate: (route: AppRoute) => void;
  onLogout: () => void;
  runtimeConfig: RuntimeConfig;
  connectionState: DashboardConnectionState;
  adminSecuritySummary?: AdminSecuritySummary | null;
  pendingSyncCount?: number;
  syncLabel?: string;
  now?: Date;
}

export const webWorkdayEndHour = 16;

const userMenuGroups: DashboardMenuGroup[] = [
  {
    id: 'informasi',
    title: 'Informasi',
    items: [
      {
        id: 'announcements',
        title: 'Informasi & Pengumuman',
        subtitle: 'Baca pengumuman dan informasi terbaru',
        description:
          'Lihat pengumuman dan informasi terkini dari admin. Berisi pengumuman penting, perubahan kebijakan, dan info terbaru.',
        targetKey: 'announcements:list',
        tone: 'violet',
      },
    ],
  },
  {
    id: 'attendance',
    title: 'Menu Presensi',
    items: [
      {
        id: 'attendance-check-in',
        title: 'Absen Masuk',
        subtitle: 'Rekam kehadiran awal kerja',
        description:
          'Lakukan pengambilan foto selfie untuk mencatat waktu mulai kerja Anda hari ini.',
        targetKey: 'attendance:check-in',
        tone: 'emerald',
      },
      {
        id: 'attendance-check-out',
        title: 'Absen Pulang',
        subtitle: 'Rekam kehadiran akhir kerja',
        description:
          'Lakukan pengambilan foto selfie untuk mencatat waktu selesai kerja Anda.',
        targetKey: 'attendance:check-out',
        tone: 'orange',
      },
      {
        id: 'attendance-monitoring',
        title: 'Absen Monitoring',
        subtitle: 'Monitoring lokasi berkala',
        description:
          'Rekam lokasi dan kehadiran berkala sesuai jadwal monitoring yang ditentukan.',
        targetKey: 'attendance:monitoring',
        badgeText: '2 JAM',
        tone: 'teal',
      },
    ],
  },
  {
    id: 'special-attendance',
    title: 'Pengajuan Khusus',
    items: [
      {
        id: 'special-attendance-request',
        title: 'Ajukan Izin / Sakit / Cuti',
        subtitle: 'Kirim pengajuan ketidakhadiran',
        description:
          'Isi formulir pengajuan izin, sakit, atau cuti lengkap dengan lampiran dokumen pendukung.',
        targetKey: 'special-attendance:user-request',
        routeHint: specialAttendanceContract.userSubmissionRoute,
        tone: 'sky',
      },
      {
        id: 'special-attendance-status',
        title: 'Status Pengajuan Saya',
        subtitle: 'Pantau status persetujuan',
        description:
          'Lihat daftar pengajuan yang telah Anda kirimkan dan pantau status persetujuannya.',
        targetKey: 'special-attendance:user-status',
        routeHint: specialAttendanceContract.userStatusRoute,
        tone: 'cyan',
      },
    ],
  },
  {
    id: 'misc',
    title: 'Lainnya',
    items: [
      {
        id: 'monitoring-history',
        title: 'Riwayat Monitoring',
        subtitle: 'Lihat rekap monitoring',
        description:
          'Lihat riwayat lengkap catatan monitoring lokasi Anda selama periode kerja.',
        targetKey: 'monitoring:history',
        tone: 'blue',
      },
      {
        id: 'discipline-guide',
        title: 'Aturan Disiplin Pegawai',
        subtitle: 'Aturan dan petunjuk penggunaan',
        description:
          'Baca panduan penggunaan aplikasi dan aturan disiplin pegawai yang berlaku.',
        targetKey: 'help:discipline-guide',
        tone: 'rose',
      },
      {
        id: 'report-issue',
        title: 'Lapor Aplikasi',
        subtitle: 'Laporkan kendala aplikasi',
        description:
          'Hubungi tim teknis jika Anda menemukan kendala dalam menggunakan aplikasi ini.',
        targetKey: 'help:report-application',
        tone: 'violet',
      },
    ],
  },
];

const adminMenuGroups: DashboardMenuGroup[] = [
  {
    id: 'admin-panel',
    title: 'Panel Admin',
    items: [
      {
        id: 'admin-dashboard',
        title: 'Dashboard HRD',
        subtitle: 'KPI & visualisasi data absensi',
        description:
          'Lihat ringkasan kehadiran pegawai: total pegawai, rekaman absen, dan distribusi per lokasi kerja dalam bentuk visual.',
        targetKey: 'admin:dashboard',
        tone: 'emerald',
      },
      {
        id: 'admin-user-management',
        title: 'Manajemen User',
        subtitle: 'Kelola data pegawai',
        description:
          'Kelola data profil, jabatan, lokasi kerja, dan reset password untuk seluruh pegawai.',
        targetKey: 'admin:user-management',
        tone: 'slate',
      },
      {
        id: 'admin-employee-monitoring',
        title: 'Lihat Semua Pegawai',
        subtitle: 'Pantau kehadiran seluruh tim',
        description:
          'Lihat status kehadiran dan lokasi kerja seluruh pegawai secara real-time.',
        targetKey: 'admin:employee-monitoring',
        tone: 'blue',
      },
      {
        id: 'admin-special-review',
        title: 'Review Pengajuan Khusus',
        subtitle: 'Setujui atau tolak izin/cuti',
        description:
          'Lakukan peninjauan dan berikan keputusan atas pengajuan izin, sakit, atau cuti pegawai.',
        targetKey: 'special-attendance:admin-review',
        routeHint: specialAttendanceContract.adminReviewRoute,
        tone: 'sky',
      },
      {
        id: 'admin-attendance-report',
        title: 'Cetak Laporan Absensi',
        subtitle: 'Generate rekap kehadiran profesional',
        description:
          'Buat laporan rekapitulasi kehadiran pegawai dalam format HRD profesional, dapat dicetak atau diekspor.',
        targetKey: 'admin:attendance-report',
        tone: 'emerald',
      },
      {
        id: 'admin-institution-settings',
        title: 'Pengaturan Laporan',
        subtitle: 'Logo, nama, dan tandatangan',
        description:
          'Kelola logo instansi, nama penandatangan, dan upload tandatangan untuk digunakan di cetak laporan absensi.',
        targetKey: 'admin:institution-settings',
        tone: 'slate',
      },
      {
        id: 'admin-announcements',
        title: 'Kelola Pengumuman',
        subtitle: 'Buat dan kelola pengumuman',
        description:
          'Kelola daftar pengumuman yang akan ditampilkan kepada seluruh pegawai. Buat, edit, aktifkan/nonaktifkan, dan hapus pengumuman.',
        targetKey: 'admin:announcements',
        tone: 'violet',
      },
      {
        id: 'admin-dispensasi-fix',
        title: 'Dispensasi & Fix Data',
        subtitle: 'Buat data absen default & perbaiki data',
        description: 'Buat data absensi default untuk hari server down (dispensasi batch/spesifik) atau perbaiki jam masuk/pulang dari monitoring.',
        targetKey: 'admin:dispensasi-fix',
        tone: 'amber',
      },
      {
        id: 'admin-perbaikan-detail',
        title: 'Perbaikan Detail',
        subtitle: 'Edit jam masuk/pulang & status izin per hari',
        description: 'Lihat tabel detail absensi per periode, edit manual jam masuk/pulang, atau tandai izin/cuti/sakit.',
        targetKey: 'admin:perbaikan-detail',
        tone: 'amber',
      },
      {
        id: 'admin-pengajuan-khusus',
        title: 'Pengajuan Khusus',
        subtitle: 'Input izin/cuti/sakit batch untuk pegawai',
        description: 'Input izin/cuti/sakit untuk spesifik tanggal/rentang, per pegawai atau batch semua pegawai. Auto-approved oleh admin.',
        targetKey: 'admin:pengajuan-khusus',
        tone: 'violet',
      },
      {
        id: 'admin-laporan-review',
        title: 'Review Laporan Kendala',
        subtitle: 'Review dan tindak lanjut laporan masalah',
        description: 'Lihat daftar laporan kendala dari pegawai, review detail masalah, dan berikan tindak lanjut atau solusi.',
        targetKey: 'admin:laporan-review',
        routeHint: appRoutes.adminLaporanReview,
        tone: 'rose',
      },
    ],
  },
];

function getConnectionMeta(connectionState: DashboardConnectionState) {
  switch (connectionState) {
    case 'online':
      return { label: 'Online', description: 'Koneksi ke sistem aktif.', tone: 'success' } as const;
    case 'degraded':
      return { label: 'Terbatas', description: 'Koneksi kurang stabil.', tone: 'warning' } as const;
    case 'offline':
      return { label: 'Offline', description: 'Anda sedang tidak terhubung ke internet.', tone: 'error' } as const;
  }
}

function getRoleLabel(role: UserRole) {
  return role === 'admin' ? 'Admin' : 'Pegawai';
}

function getFirstName(fullName: string) {
  const normalized = fullName.trim();
  if (!normalized) {
    return 'Pegawai';
  }

  return normalized.split(/\s+/)[0] ?? normalized;
}

export function getDashboardGreeting(now: Date = new Date()) {
  const hour = now.getHours();
  if (hour < 11) {
    return 'Selamat Pagi';
  }
  if (hour < 15) {
    return 'Selamat Siang';
  }
  if (hour < 18) {
    return 'Selamat Sore';
  }
  return 'Selamat Malam';
}

export function shouldWarnEarlyPulangSelection(targetKey: string, now: Date = new Date()) {
  return targetKey === 'attendance:check-out' && now.getHours() < webWorkdayEndHour;
}

export function getEarlyPulangConfirmationMessage() {
  const cutoffLabel = `${webWorkdayEndHour.toString().padStart(2, '0')}:00`;
  return `Anda memilih Absen Pulang sebelum jam kerja berakhir pada pukul ${cutoffLabel}. Mohon pastikan pilihan ini sudah benar. Jika yang Anda maksud adalah Absen Monitoring, silakan pilih Batal dan periksa kembali jenis absensi yang dipilih. Jika Anda melanjutkan Absen Pulang saat ini, jam kerja Anda dapat berkurang dan berpengaruh pada pemotongan gaji. Apakah Anda yakin ingin melanjutkan?`;
}

export function isProfileComplete(session: AuthSessionSnapshot) {
  const requiredFields = [
    session.profile.fullName,
    session.profile.nikNip,
    session.profile.workLocation,
    session.profile.jabatan,
    session.profile.statusPegawai,
  ];

  return requiredFields.every((field) => field.trim().length > 0) && session.profile.workRadiusMeters > 0;
}

export function getDashboardMenuGroups(role: UserRole) {
  return role === 'admin' ? adminMenuGroups : userMenuGroups;
}

export function getAdminSecurityMessage(summary: AdminSecuritySummary | null | undefined) {
  const baseMessage = 'Log keamanan aktif. Setiap akses ke panel admin akan dicatat oleh sistem.';
  if (!summary || summary.blockedAttemptCount === 0) {
    return baseMessage;
  }

  return `${summary.blockedAttemptCount} percobaan akses admin tanpa hak. ${baseMessage}`;
}

export function DashboardShellView(props: DashboardShellViewProps) {
  const menuGroups = useMemo(() => getDashboardMenuGroups(props.session.session.role), [props.session.session.role]);
  const pendingSyncCount = props.pendingSyncCount ?? 0;
  const profileComplete = isProfileComplete(props.session);
  const notificationCount =
    (profileComplete ? 0 : 1) +
    (pendingSyncCount > 0 ? 1 : 0) +
    (props.connectionState === 'online' ? 0 : 1) +
    ((props.adminSecuritySummary?.blockedAttemptCount ?? 0) > 0 ? 1 : 0);

  const connectionMeta = getConnectionMeta(props.connectionState);
  const greeting = getDashboardGreeting(props.now);
  const adminSecurityMessage =
    props.session.session.role === 'admin' ? getAdminSecurityMessage(props.adminSecuritySummary) : null;

  // Route mapping: targetKey → appRoute
  function resolveTargetRoute(item: DashboardMenuItem): AppRoute | null {
    if (item.routeHint) return item.routeHint as AppRoute;
    const key = item.targetKey;
    if (key === 'attendance:check-in') return appRoutes.attendanceCheckIn;
    if (key === 'attendance:check-out') return appRoutes.attendanceCheckOut;
    if (key === 'attendance:monitoring') return appRoutes.attendanceMonitoring;
    if (key === 'monitoring:history') return appRoutes.monitoringHistory;
    if (key === 'announcements:list') return appRoutes.announcements;
    if (key === 'admin:dashboard') return appRoutes.adminDashboard;
    if (key === 'admin:user-management') return appRoutes.adminUsers;
    if (key === 'admin:employee-monitoring') return appRoutes.adminEmployees;
    if (key === 'admin:attendance-report') return appRoutes.adminAttendanceReport;
    if (key === 'admin:announcements') return appRoutes.adminAnnouncements;
    if (key === 'admin:institution-settings') return appRoutes.adminInstitutionSettings;
    if (key === 'admin:dispensasi-fix') return appRoutes.adminDispensasiFix;
    if (key === 'admin:perbaikan-detail') return appRoutes.adminPerbaikanDetail;
    if (key === 'admin:pengajuan-khusus') return appRoutes.adminDispensasiFix; // tab "📋 Pengajuan Khusus" di AdminDispensasiFixScreen
    return null;
  }

  function handleMenuItemTap(item: DashboardMenuItem) {
    // Early pulang warning
    if (shouldWarnEarlyPulangSelection(item.targetKey, props.now)) {
      const isConfirmed = typeof window === 'undefined'
        ? true
        : window.confirm(getEarlyPulangConfirmationMessage());
      if (!isConfirmed) return;
    }

    if (item.targetKey === 'help:discipline-guide') {
      window.open('https://drive.google.com/file/d/1qDdY2-0F5qqI0B5zlggypYz9_y31TKIJ/view?usp=sharing', '_blank');
      return;
    }
    if (item.targetKey === 'help:report-application') {
      const message = encodeURIComponent(
        '*LAPORAN KENDALA APLIKASI*\n---------------------------------------\n*Kategori:* Error / Permasalahan\n*Uraian Kendala:* Izin menyampaikan, ada kendala pada ................................\n\n_(Mohon tambahkan lampiran foto/screenshot jika perlu)_',
      );
      window.open(`https://wa.me/6289613256502?text=${message}`, '_blank');
      return;
    }

    // Navigate to full-screen route
    const route = resolveTargetRoute(item);
    if (route) {
      props.onNavigate(route);
    }
  }

  // Suppress unused variable warning - adminSecurityMessage used indirectly via hero
  void adminSecurityMessage;

  return (
    <div className="dashboard-shell" data-testid="dashboard-shell">
      {/* ── TOPBAR (AppBar) ── */}
      <section className="dashboard-topbar" aria-label="Dashboard header">
        <div className="dashboard-brand-block">
          <div className="dashboard-brand-mark" aria-hidden="true">PK</div>
          <div>
            <p className="eyebrow">Sistem Presensi Digital</p>
            <h2>PresKal</h2>
          </div>
        </div>

        <div className="dashboard-topbar-actions">
          <button
            className="secondary-button dashboard-topbar-chip"
            type="button"
            onClick={() => props.onNavigate(appRoutes.notifications)}
          >
            🔔
            {notificationCount > 0 ? <span className="dashboard-topbar-chip-badge">{notificationCount}</span> : null}
          </button>
          <button
            className="secondary-button dashboard-topbar-chip dashboard-topbar-profile-button"
            type="button"
            aria-label="Buka profil pengguna"
            title="Profil pengguna"
            onClick={() => props.onNavigate(appRoutes.profile)}
          >
            <span aria-hidden="true">👤</span>
          </button>
          <button className="danger-button" type="button" onClick={props.onLogout}>
            Logout
          </button>
        </div>
      </section>

      {/* ── HERO CARD ── */}
      <section className="dashboard-hero" aria-labelledby="dashboard-hero-title">
        <div>
          <p className="dashboard-hero-kicker">{greeting},</p>
          <h1 id="dashboard-hero-title">{getFirstName(props.session.profile.fullName)}</h1>
          <p className="dashboard-hero-copy">
            {getRoleLabel(props.session.session.role)} • {props.session.profile.workLocation || 'Lokasi belum diset'}
          </p>
        </div>

        <dl className="dashboard-hero-facts" aria-label="Info singkat">
          <div>
            <dt>Jabatan</dt>
            <dd>{props.session.profile.jabatan || '—'}</dd>
          </div>
          <div>
            <dt>Status</dt>
            <dd>
              <span className={`dashboard-state-badge ${connectionMeta.tone}`}>{connectionMeta.label}</span>
            </dd>
          </div>
        </dl>
      </section>

      {/* ── ALERTS ── */}
      {!profileComplete ? (
        <div className="status-banner error dashboard-alert" role="alert">
          ⚠️ Profil belum lengkap. Hubungi admin untuk update data.
        </div>
      ) : null}

      {/* ── MENU SECTIONS ── */}
      <div className="dashboard-main-grid">
        <section className="dashboard-menu-stack" aria-label="Menu utama">
          {menuGroups.map((group) => (
            <section className="dashboard-menu-group" key={group.id} aria-labelledby={`${group.id}-title`}>
              <p
                className="eyebrow"
                style={{ padding: '12px 16px 8px', margin: 0, fontSize: '0.7rem', letterSpacing: '1.2px' }}
                id={`${group.id}-title`}
              >
                {group.title.toUpperCase()}
              </p>
              <div className="dashboard-menu-list">
                {group.items.map((item) => (
                  <button
                    key={item.id}
                    className={`dashboard-menu-card tone-${item.tone}`}
                    type="button"
                    onClick={() => handleMenuItemTap(item)}
                  >
                    <div>
                      <div className="dashboard-menu-title-row">
                        <strong>{item.title}</strong>
                        {item.badgeText ? <span className="dashboard-menu-pill">{item.badgeText}</span> : null}
                      </div>
                      <span>{item.subtitle}</span>
                    </div>
                    <span className="dashboard-menu-arrow" aria-hidden="true">›</span>
                  </button>
                ))}
              </div>
            </section>
          ))}
        </section>
      </div>
    </div>
  );
}
