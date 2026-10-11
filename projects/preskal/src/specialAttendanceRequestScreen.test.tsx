import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { createAuthSession } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import { SpecialAttendanceRequestScreen } from './specialAttendanceRequestScreen';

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

describe('special attendance request screen', () => {
  it('renders explicit camera, gallery, and pdf attachment actions for mobile parity', () => {
    const session = createAuthSession(
      {
        id: 'user-1',
        username: '1234567890',
        full_name: 'Rina User',
        role: 'user',
        nik_nip: '1234567890',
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
      createElement(SpecialAttendanceRequestScreen, {
        session,
        runtimeConfig,
        onNavigate: vi.fn(),
        now: new Date('2026-05-10T08:00:00.000Z'),
      }),
    );

    expect(markup).toContain('Ajukan Izin / Sakit / Cuti');
    expect(markup).toContain('Pilih sumber lampiran');
    expect(markup).toContain('📷 Kamera');
    expect(markup).toContain('🖼️ Galeri');
    expect(markup).toContain('📄 PDF');
    expect(markup).toContain('web mobile kini mengikuti Android');
  });
});
