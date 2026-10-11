import { describe, expect, it } from 'vitest';
import {
  buildLoginWebhookRequest,
  parseLoginWebhookResponse,
  parseRecoveryCodeIssueResponse,
  parseRecoveryCodeVerifyResponse,
} from './auth';
import {
  parseSpecialAttendanceRequestRecord,
  buildSpecialAttendanceReviewRpcParams,
  formatRequesterName,
} from './specialAttendance';
import type { SpecialAttendanceReviewStatus } from './specialAttendance';

describe('web contracts', () => {
  it('normalizes the login response role contract', () => {
    const response = parseLoginWebhookResponse({
      success: true,
      user: {
        id: '1',
        username: '123',
        full_name: 'Admin User',
        role: 'pegawai',
        nik_nip: '123',
        is_active: true,
        work_lat: null,
        work_lng: null,
        work_radius_meters: 250,
        work_location: 'Embung A',
        jabatan: 'Operator',
        status_pegawai: 'ASN',
      },
    });

    expect(response.user.role).toBe('user');
  });

  it('accepts the legacy login webhook payload used by the Android app', () => {
    const response = parseLoginWebhookResponse({
      success: true,
      user: {
        username: '123',
        full_name: 'Pegawai Contoh',
        role: 'pegawai',
        nik_nip: '123',
        work_lat: null,
        work_lng: null,
        work_radius_meters: 250,
      },
    });

    expect(response.user).toMatchObject({
      id: '123',
      username: '123',
      role: 'user',
      is_active: false,
      work_location: '',
      jabatan: '',
      status_pegawai: '',
    });
  });

  it('uses Android-compatible defaults for missing geofence fields and legacy workLocation casing', () => {
    const response = parseLoginWebhookResponse({
      success: true,
      user: {
        username: 'pegawai-01',
        full_name: 'Pegawai Satu',
        role: 'pegawai',
        nik_nip: 'pegawai-01',
        work_lat: null,
        work_lng: null,
        workLocation: 'Embung B',
      },
    });

    expect(response.user).toMatchObject({
      id: 'pegawai-01',
      username: 'pegawai-01',
      nik_nip: 'pegawai-01',
      is_active: false,
      work_radius_meters: 100,
      work_location: 'Embung B',
      jabatan: '',
      status_pegawai: '',
    });
  });

  it('falls back to username when legacy login payload sends a non-scalar user id', () => {
    const response = parseLoginWebhookResponse({
      success: true,
      user: {
        id: { legacy: 'admin' },
        username: 'admin',
        full_name: 'Administrator',
        role: 'admin',
        nik_nip: 'admin',
        work_lat: null,
        work_lng: null,
        work_radius_meters: 250,
      },
    });

    expect(response.user.id).toBe('admin');
  });

  it('still rejects unexpected login payload omissions for identity fields', () => {
    expect(() =>
      parseLoginWebhookResponse({
        success: true,
        user: {
          username: '123',
          role: 'pegawai',
          nik_nip: '123',
          work_lat: null,
          work_lng: null,
          work_radius_meters: 250,
        },
      }),
    ).toThrow('full_name must be a string at user.full_name');

    expect(() =>
      parseLoginWebhookResponse({
        success: true,
        user: {
          username: '123',
          full_name: 'Pegawai Contoh',
          role: 'pegawai',
          work_lat: null,
          work_lng: null,
          work_radius_meters: 250,
        },
      }),
    ).toThrow('nik_nip must be a string at user.nik_nip');
  });

  it('rejects login responses that do not set success to true', () => {
    expect(() =>
      parseLoginWebhookResponse({
        success: false,
        user: {
          id: '1',
          username: '123',
          full_name: 'Admin User',
          role: 'admin',
          nik_nip: '123',
          is_active: true,
          work_lat: null,
          work_lng: null,
          work_radius_meters: 250,
          work_location: 'Embung A',
          jabatan: 'Operator',
          status_pegawai: 'ASN',
        },
      }),
    ).toThrow('Login webhook response must set success to true');
  });

  it('keeps turnstile login fields optional and typed', () => {
    expect(buildLoginWebhookRequest('admin001', 'secret')).toEqual({
      username: 'admin001',
      password: 'secret',
      challenge_provider: undefined,
      turnstile_token: undefined,
    });

    expect(buildLoginWebhookRequest('admin001', 'secret', { turnstileToken: 'token-123' })).toEqual({
      username: 'admin001',
      password: 'secret',
      challenge_provider: 'turnstile',
      turnstile_token: 'token-123',
    });
  });

  it('parses server-issued recovery metadata and backend verification responses', () => {
    expect(
      parseRecoveryCodeIssueResponse({
        success: true,
        recovery_request_id: 'req-123',
        expires_in_seconds: 300,
        destination_hint: 'WhatsApp ***1234',
      }),
    ).toEqual({
      success: true,
      recovery_request_id: 'req-123',
      expires_in_seconds: 300,
      destination_hint: 'WhatsApp ***1234',
      message: undefined,
    });

    expect(
      parseRecoveryCodeVerifyResponse({
        success: true,
        recovery_request_id: 'req-123',
        verified: true,
      }),
    ).toEqual({
      success: true,
      recovery_request_id: 'req-123',
      verified: true,
      message: undefined,
    });
  });

  it('rejects invalid special attendance review payloads', () => {
    expect(() =>
      buildSpecialAttendanceReviewRpcParams({
        p_admin_session_token: 'admin-session-token',
        p_requester_identity: '123',
        p_type: 'izin',
        p_selected_date: '2026-05-06',
        p_review_status: 'rejected',
        p_reject_reason: '   ',
      }),
    ).toThrow('Reject reason is required when review status is rejected.');
  });

  it('rejects invalid special attendance types at parse time', () => {
    expect(() =>
      parseSpecialAttendanceRequestRecord({
        requester_identity: '123',
        requester_name: 'User',
        type: 'surat',
        selected_date: '2026-05-06',
        attendance_time: '08:00:00',
        attachment_image_path: '/tmp/file.jpg',
        review_status: 'pending',
        created_at: '2026-05-06T00:00:00.000Z',
        updated_at: '2026-05-06T00:00:00.000Z',
      }),
    ).toThrow('special attendance type must be izin, sakit, or cuti');
  });

  it('parses legacy special attendance records through alternate field names', () => {
    const record = parseSpecialAttendanceRequestRecord({
      requester_identity: '1234567890',
      requester_full_name: 'Rina User',
      type: 'Cuti',
      attendance_date: '2026-05-06',
      attendance_time: '08:00:00',
      attachment_image_path: 'cuti.jpg',
      webViewLink: 'https://files.local/cuti.jpg',
      created_at: '2026-05-06T00:00:00.000Z',
      updated_at: '2026-05-06T00:00:00.000Z',
    });

    expect(record).toMatchObject({
      requester_name: 'Rina User',
      type: 'cuti',
      selected_date: '2026-05-06',
      attachment_url: 'https://files.local/cuti.jpg',
      review_status: 'pending',
      reject_reason: null,
    });
  });

  it('keeps the review status union closed', () => {
    const impossibleStatus = 'draft';
    // @ts-expect-error - review status must remain a closed union.
    const typedStatus: SpecialAttendanceReviewStatus = impossibleStatus;
    expect(typedStatus).toBe(impossibleStatus);
  });
});

describe('formatRequesterName', () => {
  it('renders "Nama (NIK)" for a non-empty name', () => {
    expect(formatRequesterName('Rina User', 'user001')).toBe('Rina User (user001)');
  });

  it('falls back to identity for an empty name', () => {
    expect(formatRequesterName('', 'user001')).toBe('user001');
  });

  it('falls back to identity for a null name', () => {
    expect(formatRequesterName(null, 'user001')).toBe('user001');
  });

  it('trims whitespace-only names before falling back to identity', () => {
    expect(formatRequesterName('   ', 'user001')).toBe('user001');
  });
});
