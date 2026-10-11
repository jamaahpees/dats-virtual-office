import {
  buildRecoveryCodeIssueRequest,
  buildRecoveryCodeVerifyRequest,
  parseRecoveryCodeIssueResponse,
  parseRecoveryCodeVerifyResponse,
} from '../contracts/auth';
import { isRecord } from '../contracts/common';
import type { RuntimeConfig } from '../config/runtimeConfig';

export interface RecoveryClientDependencies {
  config: RuntimeConfig;
  fetchImpl?: typeof fetch;
}

export interface RecoveryCodeIssueInput {
  username: string;
}

export interface RecoveryCodeVerifyInput {
  username: string;
  recoveryRequestId: string;
  recoveryCode: string;
}

export type RecoveryCodeIssueOutcome =
  | {
      kind: 'issued';
      requestId: string;
      expiresInSeconds: number;
      destinationHint: string | null;
      message: string;
    }
  | { kind: 'unavailable'; message: string }
  | { kind: 'invalid'; message: string }
  | { kind: 'error'; message: string };

export type RecoveryCodeVerifyOutcome =
  | { kind: 'verified'; requestId: string; message: string }
  | { kind: 'unavailable'; message: string }
  | { kind: 'invalid'; message: string }
  | { kind: 'error'; message: string };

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

function readErrorMessage(body: unknown): string | null {
  if (!isRecord(body) || typeof body.message !== 'string') {
    return null;
  }

  const message = body.message.trim();
  return message.length > 0 ? message : null;
}

async function readJsonResponse(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function buildRequestHeaders(config: RuntimeConfig): Record<string, string> {
  return {
    'Content-Type': 'application/json',
    Authorization: `Basic ${encodeBasicAuth(
      config.n8n.loginBasicAuthUsername,
      config.n8n.loginBasicAuthPassword,
    )}`,
  };
}

export async function requestRecoveryCode(
  dependencies: RecoveryClientDependencies,
  input: RecoveryCodeIssueInput,
): Promise<RecoveryCodeIssueOutcome> {
  const username = input.username.trim();
  if (!username) {
    return {
      kind: 'invalid',
      message: 'Username wajib diisi sebelum meminta kode pemulihan.',
    };
  }

  const webhookUrl = dependencies.config.recoveryCodeRequestWebhookUrl?.trim();
  if (!webhookUrl) {
    return {
      kind: 'unavailable',
      message: 'Fitur kode pemulihan belum diaktifkan operator pada environment web ini.',
    };
  }

  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);

  let response: Response;
  try {
    response = await fetcher(webhookUrl, {
      method: 'POST',
      headers: buildRequestHeaders(dependencies.config),
      body: JSON.stringify(buildRecoveryCodeIssueRequest(username)),
    });
  } catch {
    return {
      kind: 'error',
      message: 'Layanan kode pemulihan sedang bermasalah. Periksa koneksi lalu coba lagi.',
    };
  }

  if (response.status === 400 || response.status === 401) {
    const errorBody = await readJsonResponse(response);
    return {
      kind: 'invalid',
      message: readErrorMessage(errorBody) ?? 'Permintaan kode pemulihan ditolak oleh server.',
    };
  }

  if (!response.ok) {
    const errorBody = await readJsonResponse(response);
    return {
      kind: 'error',
      message: readErrorMessage(errorBody) ?? 'Layanan kode pemulihan sedang bermasalah.',
    };
  }

  try {
    const parsedResponse = parseRecoveryCodeIssueResponse(await response.json());
    return {
      kind: 'issued',
      requestId: parsedResponse.recovery_request_id,
      expiresInSeconds: parsedResponse.expires_in_seconds,
      destinationHint: parsedResponse.destination_hint ?? null,
      message:
        parsedResponse.message ??
        'Kode pemulihan sekali pakai sudah diminta. Cek kanal verifikasi yang didaftarkan operator.',
    };
  } catch (error) {
    return {
      kind: 'error',
      message:
        error instanceof Error ? error.message : 'Respons kode pemulihan tidak valid dari server.',
    };
  }
}

export async function verifyRecoveryCode(
  dependencies: RecoveryClientDependencies,
  input: RecoveryCodeVerifyInput,
): Promise<RecoveryCodeVerifyOutcome> {
  const username = input.username.trim();
  const recoveryRequestId = input.recoveryRequestId.trim();
  const recoveryCode = input.recoveryCode.trim();

  if (!username) {
    return {
      kind: 'invalid',
      message: 'Username wajib diisi sebelum verifikasi kode pemulihan.',
    };
  }

  if (!recoveryRequestId) {
    return {
      kind: 'invalid',
      message: 'Minta kode pemulihan baru sebelum melakukan verifikasi.',
    };
  }

  if (!recoveryCode) {
    return {
      kind: 'invalid',
      message: 'Kode pemulihan wajib diisi.',
    };
  }

  const webhookUrl = dependencies.config.recoveryCodeVerifyWebhookUrl?.trim();
  if (!webhookUrl) {
    return {
      kind: 'unavailable',
      message: 'Verifikasi kode pemulihan belum diaktifkan operator pada environment web ini.',
    };
  }

  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);

  let response: Response;
  try {
    response = await fetcher(webhookUrl, {
      method: 'POST',
      headers: buildRequestHeaders(dependencies.config),
      body: JSON.stringify(buildRecoveryCodeVerifyRequest(username, recoveryRequestId, recoveryCode)),
    });
  } catch {
    return {
      kind: 'error',
      message: 'Verifikasi kode pemulihan sedang bermasalah. Periksa koneksi lalu coba lagi.',
    };
  }

  if (response.status === 400 || response.status === 401) {
    const errorBody = await readJsonResponse(response);
    return {
      kind: 'invalid',
      message: readErrorMessage(errorBody) ?? 'Kode pemulihan tidak valid atau sudah kedaluwarsa.',
    };
  }

  if (!response.ok) {
    const errorBody = await readJsonResponse(response);
    return {
      kind: 'error',
      message: readErrorMessage(errorBody) ?? 'Verifikasi kode pemulihan sedang bermasalah.',
    };
  }

  try {
    const parsedResponse = parseRecoveryCodeVerifyResponse(await response.json());
    return {
      kind: 'verified',
      requestId: parsedResponse.recovery_request_id,
      message:
        parsedResponse.message ??
        'Kode pemulihan sudah diverifikasi server. Lanjutkan instruksi operator untuk pemulihan akses akun.',
    };
  } catch (error) {
    return {
      kind: 'error',
      message:
        error instanceof Error ? error.message : 'Respons verifikasi kode pemulihan tidak valid dari server.',
    };
  }
}
