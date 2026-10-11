import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { createAuthSession } from './auth';
import {
  AttendanceCapturePanel,
  buildAttendanceSubmitStatus,
  computeCappedCanvasSize,
  isHeicFile,
  validateAttendanceCaptureInput,
} from './attendanceCapture';
import type { FaceValidationResult } from './faceValidation';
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
    username: '1234567890',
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

function createFaceValidationResult(overrides: Partial<FaceValidationResult> = {}): FaceValidationResult {
  return {
    faceDetected: true,
    faceCount: 1,
    confidencePercent: 93,
    boundingBox: { x: 300, y: 500, width: 420, height: 760 },
    widthRatio: 0.39,
    heightRatio: 0.4,
    centerOffsetXRatio: 0.02,
    centerOffsetYRatio: 0.03,
    isSingleFace: true,
    isConfidenceEnough: true,
    isLargeEnough: true,
    isCenteredEnough: true,
    passes: true,
    failureReason: null,
    ...overrides,
  };
}

function createValidationInputOverrides() {
  return {
    allowedWorkLocations: [],
    workLat: -3.3186,
    workLng: 114.5944,
    workRadiusMeters: 250,
    isAdmin: false,
    gpsAccuracyMeters: 0,
  };
}

describe('attendance capture panel', () => {
  it('renders camera-first controls and keeps a browser fallback only for unsupported cases', () => {
    const markup = renderToStaticMarkup(
      createElement(AttendanceCapturePanel, {
        attendanceType: 'monitoring',
        session,
        runtimeConfig,
        connectionState: 'online',
      }),
    );

    expect(markup).toContain('Catat Kehadiran');
    expect(markup).toContain('Mulai Absen');
    expect(markup).toContain('Memuat pengaturan validasi selfie dari server');
  });

  it('blocks submission until GPS live has been acquired for the current session', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: false,
        latitude: '-3.318611',
        longitude: '114.594455',
        ...createValidationInputOverrides(),
        address: 'Koordinat live -3.318611, 114.594455',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({
      ok: false,
      message: 'GPS live wajib aktif seperti Android. Ambil lokasi browser saat ini sebelum absensi dikirim.',
    });
  });

  it('allows submission with empty profile fields since profile is now optional', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.318611',
        longitude: '114.594455',
        ...createValidationInputOverrides(),
        address: 'Koordinat live -3.318611, 114.594455',
        profileName: '',
        identityNumber: '',
        workLocation: '',
        snvt: '',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({
      ok: true,
    });
  });

  it('allows submission when confidence passes even if face framing is not ideal', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.318611',
        longitude: '114.594455',
        ...createValidationInputOverrides(),
        address: 'Koordinat live -3.318611, 114.594455',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult({
          isCenteredEnough: false,
          isLargeEnough: false,
          passes: true,
          failureReason: null,
        }),
        faceAnalysisError: null,
      }),
    ).toEqual({
      ok: true,
    });
  });

  it('blocks submission while face settings are still loading', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.318611',
        longitude: '114.594455',
        ...createValidationInputOverrides(),
        address: 'Koordinat live -3.318611, 114.594455',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: true,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({
      ok: false,
      message: 'Pengaturan validasi selfie sedang dimuat. Tunggu sebentar lalu coba lagi.',
    });
  });

  it('blocks submission when the user is outside the configured work radius', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.310000',
        longitude: '114.610000',
        ...createValidationInputOverrides(),
        address: 'Koordinat live -3.310000, 114.610000',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({
      ok: false,
      message: 'Anda berada di luar radius lokasi kerja. Jarak saat ini 1978 meter, batas absensi 250 meter.',
    });
  });

  it('allows special users when one active work location matches the radius', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.318611',
        longitude: '114.594455',
        allowedWorkLocations: [
          {
            username: '1234567890',
            location_name: 'Lokasi Shift A',
            work_location: 'Embung A',
            work_lat: -3.3186,
            work_lng: 114.5944,
            work_radius_meters: 250,
            is_active: true,
            updated_at: '2026-05-12T10:00:00.000Z',
          },
        ],
        workLat: null,
        workLng: null,
        workRadiusMeters: 0,
        isAdmin: false,
        gpsAccuracyMeters: 0,
        address: 'Koordinat live -3.318611, 114.594455',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({ ok: true });
  });

  it('blocks special users when outside all active work locations', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.310000',
        longitude: '114.610000',
        allowedWorkLocations: [
          {
            username: '1234567890',
            location_name: 'Lokasi Shift A',
            work_location: 'Embung A',
            work_lat: -3.3186,
            work_lng: 114.5944,
            work_radius_meters: 250,
            is_active: true,
            updated_at: '2026-05-12T10:00:00.000Z',
          },
          {
            username: '1234567890',
            location_name: 'Lokasi Shift B',
            work_location: 'Embung B',
            work_lat: -3.3205,
            work_lng: 114.5901,
            work_radius_meters: 200,
            is_active: true,
            updated_at: '2026-05-12T10:05:00.000Z',
          },
        ],
        workLat: null,
        workLng: null,
        workRadiusMeters: 0,
        isAdmin: false,
        gpsAccuracyMeters: 0,
        address: 'Koordinat live -3.310000, 114.610000',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({
      ok: false,
      message: 'Di luar semua lokasi kerja yang diizinkan. Titik terdekat 1978.2 m.',
    });
  });

  it('skips the radius check for admin accounts like Android', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.310000',
        longitude: '114.610000',
        ...createValidationInputOverrides(),
        isAdmin: true,
        address: 'Koordinat live -3.310000, 114.610000',
        profileName: 'Admin Sistem',
        identityNumber: '1111',
        workLocation: 'Kantor',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({ ok: true });
  });

  it('allows a user slightly beyond the radius when GPS accuracy tolerance applies', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.318600',
        longitude: '114.597400',
        allowedWorkLocations: [
          {
            username: '1234567890',
            location_name: 'Lokasi Shift A',
            work_location: 'Embung A',
            work_lat: -3.3186,
            work_lng: 114.5944,
            work_radius_meters: 250,
            is_active: true,
            updated_at: '2026-05-12T10:00:00.000Z',
          },
        ],
        workLat: null,
        workLng: null,
        workRadiusMeters: 0,
        isAdmin: false,
        gpsAccuracyMeters: 100,
        address: 'Koordinat live -3.318600, 114.597400',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({ ok: true });
  });

  it('still blocks the same position when the browser reports no GPS accuracy', () => {
    expect(
      validateAttendanceCaptureInput({
        selectedFile: new File(['image-bytes'], 'capture.jpg', { type: 'image/jpeg' }),
        hasLiveLocation: true,
        latitude: '-3.318600',
        longitude: '114.597400',
        allowedWorkLocations: [
          {
            username: '1234567890',
            location_name: 'Lokasi Shift A',
            work_location: 'Embung A',
            work_lat: -3.3186,
            work_lng: 114.5944,
            work_radius_meters: 250,
            is_active: true,
            updated_at: '2026-05-12T10:00:00.000Z',
          },
        ],
        workLat: null,
        workLng: null,
        workRadiusMeters: 0,
        isAdmin: false,
        gpsAccuracyMeters: 0,
        address: 'Koordinat live -3.318600, 114.597400',
        profileName: 'Rina Pegawai',
        identityNumber: '1234567890',
        workLocation: 'Embung A',
        snvt: 'OPSDA Kalimantan V',
        isLoadingFaceSettings: false,
        minimumConfidencePercent: 60,
        isAnalyzingFace: false,
        faceValidation: createFaceValidationResult(),
        faceAnalysisError: null,
      }),
    ).toEqual({
      ok: false,
      message: 'Di luar semua lokasi kerja yang diizinkan. Titik terdekat 333.0 m.',
    });
  });

  it('keeps timeout and backend failures recoverable for retry', () => {
    expect(
      buildAttendanceSubmitStatus({
        kind: 'timeout',
        message: 'Upload attendance web melebihi batas 60 detik.',
      }).text,
    ).toContain('tersimpan');
    expect(
      buildAttendanceSubmitStatus({
        kind: 'timeout',
        message: 'Upload attendance web melebihi batas 60 detik.',
      }).text,
    ).toContain('Cek riwayat absensi');

    expect(
      buildAttendanceSubmitStatus({
        kind: 'service-error',
        message: 'Layanan attendance menolak upload dengan status 503.',
        statusCode: 503,
        body: 'backend down',
      }).text,
    ).toContain('Periksa metadata atau layanan backend');
  });

  it('caps selfie capture canvas to ~1280 px on the longest side', () => {
    expect(computeCappedCanvasSize(4032, 3024)).toEqual({ width: 1280, height: 960 });
    expect(computeCappedCanvasSize(1280, 960)).toEqual({ width: 1280, height: 960 });
    expect(computeCappedCanvasSize(640, 480)).toEqual({ width: 640, height: 480 });
    expect(computeCappedCanvasSize(0, 0)).toEqual({ width: 0, height: 0 });
  });

  it('detects heic and heif by mime or extension', () => {
    expect(isHeicFile(new File(['x'], 'photo.HEIC', { type: '' }))).toBe(true);
    expect(isHeicFile(new File(['x'], 'photo.heif', { type: '' }))).toBe(true);
    expect(isHeicFile(new File(['x'], 'photo.jpg', { type: 'image/heic' }))).toBe(true);
    expect(isHeicFile(new File(['x'], 'photo.jpg', { type: 'image/jpeg' }))).toBe(false);
  });
});
