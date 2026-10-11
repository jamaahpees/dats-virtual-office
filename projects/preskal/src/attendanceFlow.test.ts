import { afterEach, describe, expect, it, vi } from 'vitest';
import { createAuthSession } from './auth';
import {
  buildAttendanceUploadRequest,
  resolveDashboardAttendanceType,
  submitAttendanceUpload,
} from './attendanceFlow';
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

const session = createAuthSession(
  {
    id: 'user-1',
    username: 'EMP-12345',
    full_name: 'Rina Pegawai',
    role: 'user',
    nik_nip: '1234567890',
    is_active: true,
    work_lat: -3.3186,
    work_lng: 114.5944,
    work_radius_meters: 250,
    work_location: 'Embung A',
    jabatan: 'Operator Pintu Air',
    status_pegawai: 'ASN',
  },
  'secret',
);

afterEach(() => {
  vi.useRealTimers();
});

describe('attendanceFlow', () => {
  it('maps dashboard target keys to the closed attendance type union', () => {
    expect(resolveDashboardAttendanceType('attendance:check-in')).toBe('masuk');
    expect(resolveDashboardAttendanceType('attendance:check-out')).toBe('pulang');
    expect(resolveDashboardAttendanceType('attendance:monitoring')).toBe('monitoring');
    expect(resolveDashboardAttendanceType('special-attendance:user-request')).toBeNull();
  });

  it('builds a legacy-compatible attendance upload request from browser inputs', () => {
    const request = buildAttendanceUploadRequest(session, {
      attendanceType: 'monitoring',
      capturedAt: new Date(2026, 4, 6, 7, 8, 9, 45),
      file: new Blob(['image-bytes'], { type: 'image/jpeg' }),
      fileName: 'capture.jpg',
      latitude: -3.318611,
      longitude: 114.594455,
      address: 'Embung A, Kalimantan Selatan',
      faceDetected: true,
      isMocked: false,
      ntpVerified: false,
      identityType: 'nip',
      snvt: 'OPSDA Kalimantan V',
    });

    expect(request.fileName).toBe('capture.jpg');
    expect(request.fields).toMatchObject({
      username: 'EMP-12345',
      attendance_type: 'monitoring',
      type: 'monitoring',
      attendance_datetime: '2026-05-06T07:08:09.045',
      attendance_date: '2026-05-06',
      attendance_time: '07:08:09',
      latitude: -3.318611,
      longitude: 114.594455,
      lat: '-3.318611',
      lng: '114.594455',
      google_maps_url: 'https://maps.google.com/?q=-3.318611,114.594455',
      address: 'Embung A, Kalimantan Selatan',
      lokasi: 'Embung A, Kalimantan Selatan',
      profile_name: 'Rina Pegawai',
      nama: 'Rina Pegawai',
      identity_type: 'NIP/NIK',
      identity_number: '1234567890',
      nik_nip: '1234567890',
      nip_nik: '1234567890',
      work_location: 'Embung A',
      snvt: 'OPSDA Kalimantan V',
      nama_nik: '1234567890',
      ntp_verified: false,
      face_detected: true,
      is_mocked: false,
    });
  });

  it('submits multipart form data and returns success for accepted responses', async () => {
    const request = buildAttendanceUploadRequest(session, {
      attendanceType: 'masuk',
      capturedAt: new Date(2026, 4, 6, 8, 0, 0, 0),
      file: new Blob(['image-bytes'], { type: 'image/jpeg' }),
      fileName: 'check-in.jpg',
      latitude: -3.3,
      longitude: 114.5,
      address: 'Embung A',
      snvt: 'OPSDA Kalimantan V',
    });

    const fetchImpl = vi.fn(async (_input, init) => {
      expect(init?.method).toBe('POST');
      expect(init?.headers).toMatchObject({
        Authorization: expect.stringMatching(/^Basic /),
      });

      const formData = init?.body as FormData;
      expect(formData.get('attendance_type')).toBe('masuk');
      expect(formData.get('type')).toBe('masuk');
      expect(formData.get('address')).toBe('Embung A');
      expect(formData.get('work_location')).toBe('Embung A');
      expect(formData.get('snvt')).toBe('OPSDA Kalimantan V');
      expect(formData.get('file')).toBeInstanceOf(File);

      return new Response('created', {
        status: 201,
      });
    });

    await expect(
      submitAttendanceUpload(
        {
          config: runtimeConfig,
          fetchImpl,
          timeoutMs: 2000,
        },
        request,
      ),
    ).resolves.toMatchObject({
      kind: 'success',
      statusCode: 201,
      body: 'created',
    });
  });

  it('returns a timeout outcome when the upload exceeds the configured limit', async () => {
    vi.useFakeTimers();

    const request = buildAttendanceUploadRequest(session, {
      attendanceType: 'pulang',
      capturedAt: new Date(2026, 4, 6, 17, 0, 0, 0),
      file: new Blob(['image-bytes'], { type: 'image/jpeg' }),
      latitude: -3.3,
      longitude: 114.5,
      address: 'Embung A',
    });

    const fetchImpl = vi.fn((_input, init) => {
      const signal = init?.signal;
      return new Promise<Response>((_resolve, reject) => {
        signal?.addEventListener('abort', () => reject(new Error('aborted')));
      });
    });

    const pendingOutcome = submitAttendanceUpload(
      {
        config: runtimeConfig,
        fetchImpl,
        timeoutMs: 50,
      },
      request,
    );

    await vi.advanceTimersByTimeAsync(51);

    await expect(pendingOutcome).resolves.toMatchObject({
      kind: 'timeout',
    });
  });

  it('parses n8n v2 success message from JSON body when accepted', async () => {
    const request = buildAttendanceUploadRequest(session, {
      attendanceType: 'masuk',
      capturedAt: new Date(2026, 4, 6, 8, 0, 0, 0),
      file: new Blob(['image-bytes'], { type: 'image/jpeg' }),
      fileName: 'check-in.jpg',
      latitude: -3.3,
      longitude: 114.5,
      address: 'Embung A',
      snvt: 'OPSDA Kalimantan V',
    });

    const n8nBody =
      '{"success v2":true,"message v2":"Absensi berhasil dicatat.","attachment_url v2":"https://drive.google.com/file/d/abc/view?usp=drive_link"}';
    const fetchImpl = vi.fn(
      async () => new Response(n8nBody, { status: 200 }),
    );

    await expect(
      submitAttendanceUpload(
        { config: runtimeConfig, fetchImpl, timeoutMs: 2000 },
        request,
      ),
    ).resolves.toMatchObject({
      kind: 'success',
      statusCode: 200,
      message: 'Absensi berhasil dicatat.',
      body: n8nBody,
    });
  });

  it('falls back to generic success message when accepted body is not JSON', async () => {
    const request = buildAttendanceUploadRequest(session, {
      attendanceType: 'masuk',
      capturedAt: new Date(2026, 4, 6, 8, 0, 0, 0),
      file: new Blob(['image-bytes'], { type: 'image/jpeg' }),
      fileName: 'check-in.jpg',
      latitude: -3.3,
      longitude: 114.5,
      address: 'Embung A',
      snvt: 'OPSDA Kalimantan V',
    });

    const fetchImpl = vi.fn(
      async () => new Response('not-json', { status: 200 }),
    );

    await expect(
      submitAttendanceUpload(
        { config: runtimeConfig, fetchImpl, timeoutMs: 2000 },
        request,
      ),
    ).resolves.toMatchObject({
      kind: 'success',
      statusCode: 200,
      message: 'Absensi web berhasil dikirim ke layanan attendance.',
      body: 'not-json',
    });
  });

  it('returns service errors for non-accepted backend statuses', async () => {
    const request = buildAttendanceUploadRequest(session, {
      attendanceType: 'masuk',
      capturedAt: new Date(2026, 4, 6, 8, 0, 0, 0),
      file: new Blob(['image-bytes'], { type: 'image/jpeg' }),
      latitude: -3.3,
      longitude: 114.5,
      address: 'Embung A',
    });

    const fetchImpl = vi.fn(async () =>
      new Response('backend down', {
        status: 503,
      }),
    );

    await expect(
      submitAttendanceUpload(
        {
          config: runtimeConfig,
          fetchImpl,
        },
        request,
      ),
    ).resolves.toMatchObject({
      kind: 'service-error',
      statusCode: 503,
      body: 'backend down',
    });
  });

  it('returns network errors when fetch rejects before a response exists', async () => {
    const request = buildAttendanceUploadRequest(session, {
      attendanceType: 'monitoring',
      capturedAt: new Date(2026, 4, 6, 11, 0, 0, 0),
      file: new Blob(['image-bytes'], { type: 'image/jpeg' }),
      latitude: -3.3,
      longitude: 114.5,
      address: 'Embung A',
    });

    const fetchImpl = vi.fn(async () => {
      throw new TypeError('network unavailable');
    });

    await expect(
      submitAttendanceUpload(
        {
          config: runtimeConfig,
          fetchImpl,
        },
        request,
      ),
    ).resolves.toMatchObject({
      kind: 'network-error',
    });
  });
});
