import {
  buildSpecialAttendanceCreateRpcParams,
  buildSpecialAttendanceReviewRpcParams,
  parseSpecialAttendanceRequestRecord,
  specialAttendanceContract,
  type SpecialAttendanceCreateRpcParams,
  type SpecialAttendanceLegacyWebhookMultipartFields,
  type SpecialAttendanceReviewStatus,
  type SpecialAttendanceReviewRpcParams,
  type SpecialAttendanceRequestRecord,
  type SpecialAttendanceType,
} from './contracts';
import { isRecord, type UnknownRecord } from './contracts/common';
import { buildAdminSessionRpcParams, type AuthSessionSnapshot } from './auth';
import type { RuntimeConfig } from './config/runtimeConfig';
import {
  SpecialAttendanceSubmitError,
  type SpecialAttendanceUploadPayload,
  type SpecialAttendanceUploadResult,
} from './specialAttendanceRequestFlow';

export interface SpecialAttendanceServiceDependencies {
  config: RuntimeConfig;
  fetchImpl?: typeof fetch;
}

export interface SpecialAttendanceAdminServiceDependencies {
  config: RuntimeConfig;
  session: AuthSessionSnapshot;
  fetchImpl?: typeof fetch;
}

export type SpecialAttendanceMoveWebhookAction = 'approve' | 'reject';

interface SpecialAttendanceMoveWebhookPayload {
  action: SpecialAttendanceMoveWebhookAction;
  attachment_url: string;
  requester_identity: string;
  requester_name: string;
  type: SpecialAttendanceType;
  selected_date: string;
  end_date: string | null;
  review_status: SpecialAttendanceReviewStatus;
  reject_reason: string | null;
}

function getFetchImpl(fetchImpl?: typeof fetch) {
  return fetchImpl ?? globalThis.fetch.bind(globalThis);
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

async function readUnknownBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return null;
  }

  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

async function parseRpcResponse(response: Response): Promise<unknown> {
  return readUnknownBody(response);
}

function extractMessage(body: unknown) {
  if (typeof body === 'string') {
    return body;
  }

  if (!isRecord(body)) {
    return null;
  }

  const messageFields = [body.message, body.error, body.details, body.hint];
  for (const field of messageFields) {
    if (typeof field === 'string' && field.trim().length > 0) {
      return field.trim();
    }
  }

  return null;
}

function extractAttachmentUrl(body: unknown): string | null {
  const candidates: unknown[] = [];

  if (Array.isArray(body)) {
    candidates.push(...body);
  } else {
    candidates.push(body);
  }

  for (const candidate of candidates) {
    if (!isRecord(candidate)) {
      continue;
    }

    const nested = candidate as UnknownRecord;
    const values = [
      nested.attachment_url,
      nested.attachmentUrl,
      nested.webViewLink,
      nested.web_view_link,
      nested.url,
      nested.fileUrl,
    ];

    for (const value of values) {
      if (typeof value === 'string' && value.trim().length > 0) {
        return value.trim();
      }
    }
  }

  return null;
}

function isDuplicateMessage(message: string | null) {
  if (!message) {
    return false;
  }

  const normalized = message.toLowerCase();
  return (
    normalized.includes('duplicate-request') ||
    normalized.includes('sudah ada') ||
    normalized.includes(specialAttendanceContract.uniqueConstraintName.toLowerCase())
  );
}

function shouldRetryWithoutAttachmentUrl(message: string | null) {
  if (!message) {
    return false;
  }

  const normalized = message.toLowerCase();
  return normalized.includes('p_attachment_url') && normalized.includes('does not exist');
}

function deriveSpecialAttendanceMoveWebhookUrl(attendanceWebhookUrl: string) {
  const url = new URL(attendanceWebhookUrl);
  const segments = url.pathname.split('/').filter(Boolean);

  if (segments.length === 0) {
    throw new Error('Attendance webhook URL must include a webhook path.');
  }

  segments[segments.length - 1] = 'preskalv-move-approved';
  url.pathname = `/${segments.join('/')}`;

  return url.toString();
}

function buildSpecialAttendanceMoveWebhookPayload(
  request: SpecialAttendanceRequestRecord,
  action: SpecialAttendanceMoveWebhookAction,
): SpecialAttendanceMoveWebhookPayload {
  return {
    action,
    attachment_url: request.attachment_url ?? '',
    requester_identity: request.requester_identity,
    requester_name: request.requester_name ?? request.requester_identity,
    type: request.type,
    selected_date: request.selected_date,
    end_date: request.end_date,
    review_status: request.review_status,
    reject_reason: request.reject_reason,
  };
}

export async function triggerSpecialAttendanceMoveWebhook(
  dependencies: SpecialAttendanceAdminServiceDependencies,
  request: SpecialAttendanceRequestRecord,
  action: SpecialAttendanceMoveWebhookAction,
): Promise<void> {
  try {
    const fetchImpl = getFetchImpl(dependencies.fetchImpl);
    const response = await fetchImpl(
      deriveSpecialAttendanceMoveWebhookUrl(dependencies.config.n8n.attendanceWebhookUrl),
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Basic ${encodeBasicAuth(
            dependencies.config.n8n.attendanceBasicAuthUsername,
            dependencies.config.n8n.attendanceBasicAuthPassword,
          )}`,
        },
        body: JSON.stringify(buildSpecialAttendanceMoveWebhookPayload(request, action)),
      },
    );

    if (!response.ok) {
      return;
    }
  } catch {
    return;
  }
}

function buildLegacyWebhookFields(
  payload: SpecialAttendanceUploadPayload,
): SpecialAttendanceLegacyWebhookMultipartFields {
  const attendanceDatetime = `${payload.selectedDate} ${payload.attendanceTime}`;
  return {
    type: payload.type,
    attendance_date: payload.selectedDate,
    attendance_time: payload.attendanceTime,
    attendance_datetime: attendanceDatetime,
    requester_identity: payload.requesterIdentity,
    attachment_image_path: payload.fileName,
    keterangan: payload.keterangan ?? undefined,
    username: payload.username,
    requester_name: payload.requesterName,
    profile_name: payload.requesterName,
    nama: payload.requesterName,
    identity_type: payload.identityType,
    identity_number: payload.identityNumber,
    nik_nip: payload.nikNip,
    nip_nik: payload.nikNip,
  };
}

export async function uploadSpecialAttendanceAttachment(
  dependencies: SpecialAttendanceServiceDependencies,
  payload: SpecialAttendanceUploadPayload,
): Promise<SpecialAttendanceUploadResult> {
  const fetchImpl = getFetchImpl(dependencies.fetchImpl);
  const formData = new FormData();
  const fields = buildLegacyWebhookFields(payload);

  for (const [key, value] of Object.entries(fields)) {
    if (value !== undefined && value !== null) {
      formData.append(key, value);
    }
  }

  formData.append('file', payload.file, payload.fileName);

  let response: Response;
  try {
    response = await fetchImpl(dependencies.config.n8n.attendanceWebhookUrl, {
      method: 'POST',
      headers: {
        Authorization: `Basic ${encodeBasicAuth(
          dependencies.config.n8n.attendanceBasicAuthUsername,
          dependencies.config.n8n.attendanceBasicAuthPassword,
        )}`,
      },
      body: formData,
    });
  } catch {
    throw new SpecialAttendanceSubmitError(
      'network-error',
      'Lampiran gagal diunggah karena koneksi sedang bermasalah.',
    );
  }

  const body = await readUnknownBody(response);
  if (!response.ok) {
    throw new SpecialAttendanceSubmitError(
      response.status >= 500 ? 'network-error' : 'service-error',
      extractMessage(body) ?? 'Webhook lampiran pengajuan khusus mengembalikan error.',
    );
  }

  return {
    attachmentImagePath: payload.fileName,
    attachmentUrl: extractAttachmentUrl(body),
  };
}

async function postCreateRequest(
  dependencies: SpecialAttendanceServiceDependencies,
  payload: SpecialAttendanceCreateRpcParams,
): Promise<SpecialAttendanceRequestRecord> {
  const fetchImpl = getFetchImpl(dependencies.fetchImpl);

  let response: Response;
  try {
    response = await fetchImpl(
      `${dependencies.config.supabase.url}/rest/v1/rpc/${specialAttendanceContract.createRpc}`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Profile': 'preskal_new',
          apikey: dependencies.config.supabase.publishableKey,
          Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
        },
        body: JSON.stringify(payload),
      },
    );
  } catch {
    throw new SpecialAttendanceSubmitError(
      'network-error',
      'Layanan pengajuan khusus tidak dapat dijangkau.',
    );
  }

  const body = await readUnknownBody(response);
  if (!response.ok) {
    const message = extractMessage(body);
    if (isDuplicateMessage(message)) {
      throw new SpecialAttendanceSubmitError(
        'duplicate-request',
        'Pengajuan untuk tipe dan tanggal tersebut sudah ada.',
      );
    }

    throw new SpecialAttendanceSubmitError(
      response.status >= 500 ? 'network-error' : 'service-error',
      message ?? 'Penyimpanan pengajuan khusus gagal diproses.',
    );
  }

  const recordSource = Array.isArray(body) ? body[0] : body;
  if (recordSource !== null && recordSource !== undefined) {
    try {
      return parseSpecialAttendanceRequestRecord(recordSource);
    } catch {
      // Fall through to synthesized record below.
    }
  }

  const now = new Date().toISOString();
  return {
    requester_identity: payload.p_requester_identity,
    requester_name: null,
    type: payload.p_type,
    selected_date: payload.p_selected_date,
    end_date: null,
    attendance_time: payload.p_attendance_time,
    keterangan: payload.p_keterangan,
    attachment_image_path: payload.p_attachment_image_path,
    attachment_url: payload.p_attachment_url ?? null,
    review_status: 'pending',
    reject_reason: null,
    created_at: now,
    updated_at: now,
  };
}

export async function createSpecialAttendanceRequest(
  dependencies: SpecialAttendanceServiceDependencies,
  payload: SpecialAttendanceCreateRpcParams,
): Promise<SpecialAttendanceRequestRecord> {
  const validatedPayload = buildSpecialAttendanceCreateRpcParams(payload);

  try {
    return await postCreateRequest(dependencies, validatedPayload);
  } catch (error) {
    if (
      error instanceof SpecialAttendanceSubmitError &&
      validatedPayload.p_attachment_url &&
      shouldRetryWithoutAttachmentUrl(error.message)
    ) {
      const retryPayload = { ...validatedPayload };
      delete retryPayload.p_attachment_url;
      return postCreateRequest(dependencies, retryPayload);
    }

    throw error;
  }
}

async function callAdminRpc<T>(
  dependencies: SpecialAttendanceAdminServiceDependencies,
  rpcName: string,
  params: object,
): Promise<T> {
  const fetchImpl = getFetchImpl(dependencies.fetchImpl);
  
  let response: Response;
  try {
    response = await fetchImpl(`${dependencies.config.supabase.url}/rest/v1/rpc/${rpcName}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Profile': 'preskal_new',
        apikey: dependencies.config.supabase.publishableKey,
        Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
      },
      body: JSON.stringify(params),
    });
  } catch (error) {
    throw new Error(`RPC ${rpcName} gagal: koneksi bermasalah (${error instanceof Error ? error.message : 'Network error'})`);
  }

  if (!response.ok) {
    const body = await parseRpcResponse(response);
    const message = extractMessage(body);
    throw new Error(message || `RPC ${rpcName} gagal dijalankan.`);
  }

  return (await parseRpcResponse(response)) as T;
}

export async function fetchUserSpecialAttendanceRequests(
  dependencies: SpecialAttendanceServiceDependencies,
  requesterIdentity: string,
): Promise<SpecialAttendanceRequestRecord[]> {
  const fetchImpl = getFetchImpl(dependencies.fetchImpl);

  let response: Response;
  try {
    response = await fetchImpl(
      `${dependencies.config.supabase.url}/rest/v1/rpc/${specialAttendanceContract.userListRpc}`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Profile': 'preskal_new',
          apikey: dependencies.config.supabase.publishableKey,
          Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
        },
        body: JSON.stringify({
          p_requester_identity: requesterIdentity,
        }),
      },
    );
  } catch {
    throw new SpecialAttendanceSubmitError(
      'network-error',
      'Riwayat pengajuan khusus belum dapat dimuat.',
    );
  }

  const body = await readUnknownBody(response);
  if (!response.ok) {
    throw new SpecialAttendanceSubmitError(
      response.status >= 500 ? 'network-error' : 'service-error',
      extractMessage(body) ?? 'Riwayat pengajuan khusus gagal dimuat.',
    );
  }

  if (!Array.isArray(body)) {
    return [];
  }

  return body.map((item) => parseSpecialAttendanceRequestRecord(item));
}

export async function fetchAdminSpecialAttendanceRequests(
  dependencies: SpecialAttendanceAdminServiceDependencies,
): Promise<SpecialAttendanceRequestRecord[]> {
  const response = await callAdminRpc<unknown>(
    dependencies,
    specialAttendanceContract.adminListBySessionRpc,
    buildAdminSessionRpcParams(dependencies.session),
  );

  if (!Array.isArray(response)) {
    return [];
  }

  return response.map((item) => parseSpecialAttendanceRequestRecord(item));
}

export async function reviewSpecialAttendanceRequest(
  dependencies: SpecialAttendanceAdminServiceDependencies,
  payload: Omit<SpecialAttendanceReviewRpcParams, 'p_admin_session_token'>,
): Promise<SpecialAttendanceRequestRecord> {
  const validatedPayload = buildSpecialAttendanceReviewRpcParams({
    ...buildAdminSessionRpcParams(dependencies.session),
    ...payload,
  });

  const response = await callAdminRpc<unknown>(
    dependencies,
    specialAttendanceContract.adminReviewBySessionRpc,
    validatedPayload,
  );

  const recordSource = Array.isArray(response) ? response[0] : response;
  if (recordSource !== null && recordSource !== undefined) {
    try {
      return parseSpecialAttendanceRequestRecord(recordSource);
    } catch {
      // Fall through to synthesized record below.
    }
  }

  const now = new Date().toISOString();
  return {
    requester_identity: validatedPayload.p_requester_identity,
    requester_name: null,
    type: validatedPayload.p_type,
    selected_date: validatedPayload.p_selected_date,
    end_date: null,
    attendance_time: '',
    keterangan: null,
    attachment_image_path: '',
    attachment_url: null,
    review_status: validatedPayload.p_review_status,
    reject_reason: validatedPayload.p_reject_reason,
    created_at: now,
    updated_at: now,
  };
}

export async function reviewSpecialAttendanceRequestWithMoveWebhook(
  dependencies: SpecialAttendanceAdminServiceDependencies,
  payload: Omit<SpecialAttendanceReviewRpcParams, 'p_admin_session_token'>,
): Promise<SpecialAttendanceRequestRecord> {
  const updatedRequest = await reviewSpecialAttendanceRequest(dependencies, payload);

  void triggerSpecialAttendanceMoveWebhook(
    dependencies,
    updatedRequest,
    payload.p_review_status === 'approved' ? 'approve' : 'reject',
  );

  return updatedRequest;
}
