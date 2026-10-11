import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { createAuthSession } from './auth';
import { AdminSpecialAttendanceReviewScreen } from './adminSpecialAttendanceReviewScreen';
import {
  canReviewSpecialAttendanceRequest,
  getSpecialAttendanceReviewBlockedMessage,
  SpecialAttendanceReviewQueue,
  validateSpecialAttendanceRejectReason,
} from './adminSpecialAttendanceReviewScreen';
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

describe('admin special attendance review screen', () => {
  const pendingRequest = {
    requester_identity: '1234567890',
    requester_name: 'Rina User',
    type: 'izin' as const,
    selected_date: '2026-05-06',
    end_date: null,
    attendance_time: '08:00:00',
    keterangan: 'Pribadi',
    attachment_image_path: 'izin.jpg',
    attachment_url: null,
    review_status: 'pending' as const,
    reject_reason: null,
    created_at: '2026-05-06T00:00:00.000Z',
    updated_at: '2026-05-06T00:00:00.000Z',
  };

  const approvedRequest = {
    ...pendingRequest,
    review_status: 'approved' as const,
  };

  const nullNameRequest = {
    ...pendingRequest,
    requester_name: null,
  };

  it('blocks non-pending requests from review actions', () => {
    expect(canReviewSpecialAttendanceRequest(pendingRequest)).toBe(true);
    expect(canReviewSpecialAttendanceRequest(approvedRequest)).toBe(false);
    expect(getSpecialAttendanceReviewBlockedMessage(approvedRequest)).toContain('Approved');
  });

  it('rejects empty reject reasons deterministically', () => {
    expect(() => validateSpecialAttendanceRejectReason('   ')).toThrow(
      'Alasan penolakan wajib diisi sebelum menolak pengajuan.',
    );
  });

  it('renders pending-only controls and disables final statuses', () => {
    const session = createAuthSession(
      {
        id: 'admin-1',
        username: 'admin001',
        full_name: 'Admin User',
        role: 'admin',
        nik_nip: 'admin001',
        is_active: true,
        work_lat: null,
        work_lng: null,
        work_radius_meters: 250,
        work_location: 'Kantor Pusat',
        jabatan: 'Admin',
        status_pegawai: 'ASN',
      },
      'secret',
      { adminSessionToken: 'admin-session-token' },
    );

    const markup = renderToStaticMarkup(
      createElement(SpecialAttendanceReviewQueue, {
        requests: [pendingRequest, approvedRequest],
        isBusy: false,
        reasonDrafts: {},
        onReasonDraftChange: () => {},
        onApprove: () => {},
        onReject: () => {},
      }),
    );

    expect(markup).toContain('Pending');
    expect(markup).toContain('Setujui');
    expect(markup).toContain('Tolak');
    expect(markup).toContain('Status ini sudah final dan tidak bisa diubah.');
    expect(markup).toContain('disabled');
    expect(session.session.role).toBe('admin');
  });

  it('renders "Nama (NIK)" for named requests and bare identity for null names', () => {
    const namedMarkup = renderToStaticMarkup(
      createElement(SpecialAttendanceReviewQueue, {
        requests: [pendingRequest],
        isBusy: false,
        reasonDrafts: {},
        onReasonDraftChange: () => {},
        onApprove: () => {},
        onReject: () => {},
      }),
    );

    expect(namedMarkup).toContain('Rina User (1234567890)');

    const nullNameMarkup = renderToStaticMarkup(
      createElement(SpecialAttendanceReviewQueue, {
        requests: [nullNameRequest],
        isBusy: false,
        reasonDrafts: {},
        onReasonDraftChange: () => {},
        onApprove: () => {},
        onReject: () => {},
      }),
    );

    expect(nullNameMarkup).toContain('1234567890');
    expect(nullNameMarkup).not.toContain(' (1234567890)');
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
      createElement(AdminSpecialAttendanceReviewScreen, {
        session: userSession,
        runtimeConfig,
        onNavigate: () => undefined,
      }),
    );

    expect(markup).toContain('Review pengajuan khusus hanya untuk admin');
    expect(markup).toContain('Role non-admin akan tetap diarahkan ke dashboard pegawai');
    expect(markup).not.toContain('Pending Request');
  });
});
