import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { createAuthSession } from './auth';
import {
  DashboardShellView,
  getAdminSecurityMessage,
  getDashboardGreeting,
  getDashboardMenuGroups,
  getEarlyPulangConfirmationMessage,
  isProfileComplete,
  shouldWarnEarlyPulangSelection,
  webWorkdayEndHour,
} from './dashboardShell';
import type { RuntimeConfig } from './config/runtimeConfig';

const runtimeConfig: RuntimeConfig = {
  n8n: {
    attendanceWebhookUrl: 'https://example-n8n.local/webhook/preskalv-attendance',
    attendanceBasicAuthUsername: 'preskal_app',
    attendanceBasicAuthPassword: 'SecurePreskal2026',
    loginWebhookUrl: 'https://example-n8n.local/webhook/auth-login',
    loginBasicAuthUsername: 'preskal-web',
    loginBasicAuthPassword: 'super-secret-password',
  },
  supabase: {
    url: 'https://project-ref.supabase.co',
    publishableKey: 'sb_publishable_example',
  },
};

const userSession = createAuthSession(
  {
    id: 'user-1',
    username: '1234567890',
    full_name: 'Rina Pegawai',
    role: 'user',
    nik_nip: '1234567890',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 250,
    work_location: 'Embung A',
    jabatan: 'Operator Pintu Air',
    status_pegawai: 'ASN',
  },
  'secret',
);

const adminSession = createAuthSession(
  {
    id: 'admin-1',
    username: '99887766',
    full_name: 'Dewi Admin',
    role: 'admin',
    nik_nip: '99887766',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 500,
    work_location: 'Kantor Utama',
    jabatan: 'Admin Kepegawaian',
    status_pegawai: 'ASN',
  },
  'secret',
  { adminSessionToken: 'admin-session-token' },
);

describe('dashboard shell', () => {
  it('exposes user menu groups without admin-only entries', () => {
    const titles = getDashboardMenuGroups('user').flatMap((group) => group.items.map((item) => item.title));

    expect(titles).toContain('Absen Masuk');
    expect(titles).toContain('Ajukan Izin / Sakit / Cuti');
    expect(titles).toContain('Riwayat Monitoring');
    expect(titles).toContain('Aturan Disiplin Pegawai');
    expect(titles).toContain('Lapor Aplikasi');
    expect(titles).not.toContain('Manajemen User');
  });

  it('exposes admin menu groups without user attendance entries', () => {
    const titles = getDashboardMenuGroups('admin').flatMap((group) => group.items.map((item) => item.title));

    expect(titles).toContain('Manajemen User');
    expect(titles).toContain('Lihat Semua Pegawai');
    expect(titles).toContain('Review Pengajuan Khusus');
    expect(titles).not.toContain('Absen Masuk');
  });

  it('renders greeting and shell state indicators for an incomplete offline user session', () => {
    const incompleteUserSession = {
      ...userSession,
      profile: {
        ...userSession.profile,
        jabatan: '',
        workRadiusMeters: 0,
      },
    };

    expect(isProfileComplete(incompleteUserSession)).toBe(false);
    expect(getDashboardGreeting(new Date('2026-05-06T08:00:00'))).toBe('Selamat Pagi');

    const markup = renderToStaticMarkup(
      createElement(DashboardShellView, {
        session: incompleteUserSession,
        activeRoute: '/user',
        onLogout: () => undefined,
        onNavigate: () => undefined,
        runtimeConfig,
        connectionState: 'offline',
        pendingSyncCount: 3,
        now: new Date('2026-05-06T08:00:00'),
      }),
    );

    expect(markup).toContain('Selamat Pagi');
    expect(markup).toContain('Rina');
    expect(markup).toContain('Offline');
    expect(markup).toContain('Profil belum lengkap');
    expect(markup).toContain('🔔');
    expect(markup).toContain('aria-label="Buka profil pengguna"');
    expect(markup).toContain('Absen Masuk');
    expect(markup).toContain('MENU PRESENSI');
    expect(markup).not.toContain('Manajemen User');
  });

  it('renders admin shell with admin navigation parity', () => {
    const markup = renderToStaticMarkup(
      createElement(DashboardShellView, {
        session: adminSession,
        activeRoute: '/admin',
        onLogout: () => undefined,
        onNavigate: () => undefined,
        runtimeConfig,
        connectionState: 'online',
        adminSecuritySummary: {
          blockedAttemptCount: 2,
          lastBlockedAttemptAt: new Date('2026-05-06T12:00:00').getTime(),
          lastAdminAccessAt: new Date('2026-05-06T13:00:00').getTime(),
        },
        pendingSyncCount: 0,
        now: new Date('2026-05-06T13:00:00'),
      }),
    );

    expect(markup).toContain('Selamat Siang');
    expect(markup).toContain('Dewi');
    expect(markup).toContain('Manajemen User');
    expect(markup).toContain('Kelola data pegawai');
    expect(markup).toContain('Lihat Semua Pegawai');
    expect(markup).toContain('Review Pengajuan Khusus');
    expect(markup).not.toContain('Absen Masuk');
  });

  it('formats the admin security signal copy without leaking internal detail', () => {
    expect(getAdminSecurityMessage(null)).toContain('Log keamanan aktif');
    expect(
      getAdminSecurityMessage({
        blockedAttemptCount: 3,
        lastBlockedAttemptAt: Date.now(),
        lastAdminAccessAt: Date.now(),
      }),
    ).toContain('3 percobaan akses admin tanpa hak');
  });

  it('warns early pulang selections before 16:00 only for checkout', () => {
    expect(shouldWarnEarlyPulangSelection('attendance:check-out', new Date('2026-05-06T15:00:00'))).toBe(true);
    expect(shouldWarnEarlyPulangSelection('attendance:monitoring', new Date('2026-05-06T15:00:00'))).toBe(false);
    expect(shouldWarnEarlyPulangSelection('attendance:check-out', new Date('2026-05-06T16:00:00'))).toBe(false);
  });

  it('builds a formal early pulang confirmation message', () => {
    expect(getEarlyPulangConfirmationMessage()).toContain(`${webWorkdayEndHour.toString().padStart(2, '0')}:00`);
    expect(getEarlyPulangConfirmationMessage()).toContain('Absen Monitoring');
    expect(getEarlyPulangConfirmationMessage()).toContain('pemotongan gaji');
  });
});
