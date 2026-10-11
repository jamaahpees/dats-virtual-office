import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { createAuthSession } from './auth';
import { AdminUserManagementPanel } from './adminUserManagement';
import type { RuntimeConfig } from './config/runtimeConfig';

const runtimeConfig: RuntimeConfig = {
  n8n: {
    attendanceWebhookUrl: 'https://example.local/webhook/preskalv-attendance',
    attendanceBasicAuthUsername: 'basic-user',
    attendanceBasicAuthPassword: 'basic-pass',
    loginWebhookUrl: 'https://example.local/webhook/auth-login',
    loginBasicAuthUsername: 'basic-user',
    loginBasicAuthPassword: 'basic-pass',
  },
  supabase: {
    url: 'https://example.supabase.co',
    publishableKey: 'sb-publishable-key',
  },
};

const adminSession = createAuthSession(
  {
    id: 'admin-1',
    username: 'admin001',
    full_name: 'Dewi Admin',
    role: 'admin',
    nik_nip: 'admin001',
    is_active: true,
    work_lat: null,
    work_lng: null,
    work_radius_meters: 500,
    work_location: 'Kantor Utama',
    jabatan: 'Admin',
    status_pegawai: 'ASN',
  },
  'super-secret',
  { adminSessionToken: 'admin-session-token' },
);

describe('admin user management panel', () => {
  it('renders the admin management module for admin sessions', () => {
    const markup = renderToStaticMarkup(
      createElement(AdminUserManagementPanel, {
        session: adminSession,
        runtimeConfig,
      }),
    );

    expect(markup).toContain('Modul admin aktif');
    expect(markup).toContain('Pengaturan validasi selfie');
    expect(markup).toContain('Tambah user baru');
    expect(markup).toContain('Daftar dan aksi user');
    expect(markup).toContain('Belum ada user yang bisa dipilih dari hasil list admin.');
  });

  it('blocks non-admin sessions in the UI layer', () => {
    const userSession = createAuthSession(
      {
        id: 'user-1',
        username: 'user001',
        full_name: 'Rina User',
        role: 'user',
        nik_nip: 'user001',
        is_active: true,
        work_lat: null,
        work_lng: null,
        work_radius_meters: 250,
        work_location: 'Embung A',
        jabatan: 'Operator',
        status_pegawai: 'ASN',
      },
      'secret',
    );

    const markup = renderToStaticMarkup(
      createElement(AdminUserManagementPanel, {
        session: userSession,
        runtimeConfig,
      }),
    );

    expect(markup).toContain('Manajemen user hanya untuk admin');
    expect(markup).toContain('Role non-admin akan tetap diarahkan ke dashboard pegawai oleh guard yang sudah ada.');
  });
});
