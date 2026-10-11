import type { AuthSessionSnapshot } from './auth';
import {
  isAttendanceUploadAccepted,
  parseAttendanceUploadRequest,
  parseAttendanceUploadResponse,
  type AttendanceType,
  type AttendanceUploadRequest,
} from './contracts/attendance';
import { identityTypeValue, normalizeIdentityType } from './contracts/profile';
import type { RuntimeConfig } from './config/runtimeConfig';

const defaultSubmitTimeoutMs = 60000;

export interface AttendanceCaptureDraft {
  attendanceType: AttendanceType;
  capturedAt: Date;
  file: Blob;
  fileName?: string;
  latitude: number;
  longitude: number;
  address: string;
  faceDetected?: boolean;
  isMocked?: boolean;
  ntpVerified?: boolean;
  profileName?: string;
  identityType?: string;
  identityNumber?: string;
  workLocation?: string;
  snvt?: string;
}

export interface PreparedAttendanceUploadRequest extends AttendanceUploadRequest {
  fileName: string;
}

export type AttendanceSubmitOutcome =
  | { kind: 'success'; message: string; statusCode: 200 | 201; body?: string }
  | { kind: 'timeout'; message: string }
  | { kind: 'network-error'; message: string }
  | { kind: 'service-error'; message: string; statusCode?: number; body?: string };

export interface AttendanceSubmitDependencies {
  config: RuntimeConfig;
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
}

function extractN8nSuccessMessage(body: string | undefined): string | null {
  if (!body) return null;
  try {
    const parsed = JSON.parse(body) as unknown;
    if (typeof parsed !== 'object' || parsed === null) return null;
    const record = parsed as Record<string, unknown>;
    const dataRecord =
      typeof record.data === 'object' && record.data !== null
        ? (record.data as Record<string, unknown>)
        : undefined;
    const candidates: Array<[string, unknown]> = [
      ['message v2', record['message v2']],
      ['message', record.message],
      ['data.message', dataRecord?.message],
      ['msg', record.msg],
    ];
    for (const [, value] of candidates) {
      if (typeof value === 'string' && value.trim().length > 0) {
        return value.trim();
      }
    }
    return null;
  } catch {
    return null;
  }
}

function twoDigits(value: number) {
  return value.toString().padStart(2, '0');
}

function threeDigits(value: number) {
  return value.toString().padStart(3, '0');
}

function formatLocalIsoTimestamp(date: Date) {
  return `${date.getFullYear()}-${twoDigits(date.getMonth() + 1)}-${twoDigits(date.getDate())}T${twoDigits(date.getHours())}:${twoDigits(date.getMinutes())}:${twoDigits(date.getSeconds())}.${threeDigits(date.getMilliseconds())}`;
}

function formatLocalDate(date: Date) {
  return `${date.getFullYear()}-${twoDigits(date.getMonth() + 1)}-${twoDigits(date.getDate())}`;
}

function formatLocalTime(date: Date) {
  return `${twoDigits(date.getHours())}:${twoDigits(date.getMinutes())}:${twoDigits(date.getSeconds())}`;
}

function encodeBasicAuth(username: string, password: string): string {
  const payload = `${username}:${password}`;
  if (typeof globalThis.btoa === 'function') {
    return globalThis.btoa(payload);
  }

  const bufferLike = globalThis as typeof globalThis & {
    Buffer?: {
      from(value: string, encoding: string): { toString(encoding: string): string };
    };
  };

  if (bufferLike.Buffer) {
    return bufferLike.Buffer.from(payload, 'utf8').toString('base64');
  }

  throw new Error('Base64 encoder is unavailable in this runtime.');
}

function buildNamaNik(identityNumber: string, username: string) {
  const normalizedIdentityNumber = identityNumber.trim();
  if (/^\d+$/.test(normalizedIdentityNumber)) {
    return normalizedIdentityNumber;
  }

  const fallbackDigits = username.replace(/\D/g, '');
  return fallbackDigits.length > 0 ? fallbackDigits : '0';
}

function buildFileName(attendanceType: AttendanceType, capturedAt: Date, sourceFileName?: string) {
  const sanitizedSource = (sourceFileName ?? '').trim();
  if (sanitizedSource.length > 0) {
    return sanitizedSource;
  }

  return `${attendanceType}-${formatLocalDate(capturedAt)}-${twoDigits(capturedAt.getHours())}${twoDigits(capturedAt.getMinutes())}${twoDigits(capturedAt.getSeconds())}.jpg`;
}

export function resolveDashboardAttendanceType(targetKey: string): AttendanceType | null {
  switch (targetKey) {
    case 'attendance:check-in':
      return 'masuk';
    case 'attendance:check-out':
      return 'pulang';
    case 'attendance:monitoring':
      return 'monitoring';
    default:
      return null;
  }
}

export function buildAttendanceUploadRequest(
  session: AuthSessionSnapshot,
  draft: AttendanceCaptureDraft,
): PreparedAttendanceUploadRequest {
  const capturedAt = draft.capturedAt;
  const profileName = draft.profileName?.trim() || session.profile.fullName.trim();
  const identityNumber = draft.identityNumber?.trim() || session.profile.nikNip.trim();
  const identityType = draft.identityType?.trim()
    ? normalizeIdentityType(draft.identityType)
    : identityTypeValue;
  const workLocation = draft.workLocation?.trim() || session.profile.workLocation.trim();
  const address = draft.address.trim();
  const timestamp = formatLocalIsoTimestamp(capturedAt);
  const attendanceDate = formatLocalDate(capturedAt);
  const attendanceTime = formatLocalTime(capturedAt);
  const lat = draft.latitude.toFixed(6);
  const lng = draft.longitude.toFixed(6);
  const fileName = buildFileName(draft.attendanceType, capturedAt, draft.fileName);

  const request = parseAttendanceUploadRequest({
    fields: {
      username: session.session.username.trim(),
      attendance_type: draft.attendanceType,
      type: draft.attendanceType,
      timestamp,
      attendance_datetime: timestamp,
      attendance_date: attendanceDate,
      attendance_time: attendanceTime,
      latitude: draft.latitude,
      longitude: draft.longitude,
      lat,
      lng,
      google_maps_url: `https://maps.google.com/?q=${lat},${lng}`,
      address,
      lokasi: address,
      is_mocked: draft.isMocked ?? false,
      face_detected: draft.faceDetected ?? true,
      ntp_verified: draft.ntpVerified ?? false,
      profile_name: profileName,
      nama: profileName,
      identity_type: identityType,
      identity_number: identityNumber,
      nik_nip: identityNumber,
      nip_nik: identityNumber,
      work_location: workLocation,
      snvt: draft.snvt?.trim() ?? '',
      nama_nik: buildNamaNik(identityNumber, session.session.username),
    },
    file: draft.file,
    fileFieldName: 'file',
  });

  return {
    ...request,
    fileName,
  };
}

function buildMultipartBody(request: PreparedAttendanceUploadRequest) {
  const formData = new FormData();
  for (const [key, value] of Object.entries(request.fields)) {
    formData.append(key, String(value));
  }

  formData.append(request.fileFieldName ?? 'file', request.file, request.fileName);
  return formData;
}

export async function submitAttendanceUpload(
  dependencies: AttendanceSubmitDependencies,
  request: PreparedAttendanceUploadRequest,
): Promise<AttendanceSubmitOutcome> {
  const fetchImpl = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);
  const timeoutMs = dependencies.timeoutMs ?? defaultSubmitTimeoutMs;
  const controller = new AbortController();
  const timeoutId = globalThis.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetchImpl(dependencies.config.n8n.attendanceWebhookUrl, {
      method: 'POST',
      headers: {
        Authorization: `Basic ${encodeBasicAuth(
          dependencies.config.n8n.attendanceBasicAuthUsername,
          dependencies.config.n8n.attendanceBasicAuthPassword,
        )}`,
      },
      body: buildMultipartBody(request),
      signal: controller.signal,
    });

    const body = await response.text();
    const parsedResponse = parseAttendanceUploadResponse({
      statusCode: response.status,
      body,
    });

    if (isAttendanceUploadAccepted(parsedResponse)) {
      return {
        kind: 'success',
        message:
          extractN8nSuccessMessage(parsedResponse.body) ??
          'Absensi web berhasil dikirim ke layanan attendance.',
        statusCode: parsedResponse.statusCode,
        body: parsedResponse.body,
      };
    }

    return {
      kind: 'service-error',
      message: `Layanan attendance menolak upload dengan status ${parsedResponse.statusCode}.`,
      statusCode: parsedResponse.statusCode,
      body: parsedResponse.body,
    };
  } catch (error) {
    if (controller.signal.aborted) {
      return {
        kind: 'timeout',
        message: `Upload attendance web melebihi batas ${Math.round(timeoutMs / 1000)} detik.`,
      };
    }

    return {
      kind: 'network-error',
      message:
        error instanceof Error && error.message.trim().length > 0
          ? `Upload attendance gagal menjangkau layanan: ${error.message}`
          : 'Upload attendance gagal menjangkau layanan. Periksa koneksi lalu coba lagi.',
    };
  } finally {
    globalThis.clearTimeout(timeoutId);
  }
}
