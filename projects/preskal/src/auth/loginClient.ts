import {
  buildAdminSessionCreateRpcRequest,
  buildLoginWebhookRequest,
  parseAdminSessionCreateRpcResponse,
  parseLoginWebhookResponse,
} from '../contracts/auth';
import { isRecord } from '../contracts/common';
import type { RuntimeConfig } from '../config/runtimeConfig';
import {
  clearAuthSession,
  createAuthSession,
  saveAuthSession,
  type AuthSessionSnapshot,
  type StorageLike,
} from './session';
import {
  clearLoginLockoutState,
  getLoginLockoutState,
  registerFailedLoginAttempt,
} from './securityControls';

export interface LoginCredentials {
  username: string;
  password: string;
  turnstileToken?: string | null;
}

export type LoginOutcome =
  | { kind: 'success'; session: AuthSessionSnapshot }
  | { kind: 'locked'; message: string; clearChallenge: boolean }
  | { kind: 'invalid'; message: string; clearChallenge: boolean }
  | { kind: 'error'; message: string; clearChallenge: boolean };

export interface LoginClientDependencies {
  config: RuntimeConfig;
  storage: StorageLike;
  fetchImpl?: typeof fetch;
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

function readErrorMessage(body: unknown): string | null {
  if (!isRecord(body)) {
    return null;
  }

  if (typeof body.message !== 'string') {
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

async function createAdminSessionToken(
  dependencies: LoginClientDependencies,
  username: string,
  password: string,
): Promise<string> {
  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);

  let response: Response;
  try {
    response = await fetcher(
      `${dependencies.config.supabase.url}/rest/v1/rpc/pn_admin_create_session`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Profile': 'preskal_new',
          apikey: dependencies.config.supabase.publishableKey,
          Authorization: `Bearer ${dependencies.config.supabase.publishableKey}`,
        },
        body: JSON.stringify(buildAdminSessionCreateRpcRequest(username, password)),
      },
    );
  } catch {
    throw new Error('Sesi admin tidak dapat dibuat. Periksa koneksi lalu coba lagi.');
  }

  const body = await readJsonResponse(response);
  if (!response.ok) {
    throw new Error(
      readErrorMessage(body) ?? 'Sesi admin tidak dapat dibuat. Silakan login ulang.',
    );
  }

  return parseAdminSessionCreateRpcResponse(body).admin_session_token;
}

export async function loginWithWebhook(
  dependencies: LoginClientDependencies,
  credentials: LoginCredentials,
): Promise<LoginOutcome> {
  const username = credentials.username.trim();
  const password = credentials.password.trim();
  const turnstileToken = credentials.turnstileToken?.trim();
  const isTurnstileConfigured = Boolean(dependencies.config.turnstileSiteKey?.trim());

  if (!username || !password) {
    return {
      kind: 'invalid',
      message: 'Username dan password wajib diisi.',
      clearChallenge: false,
    };
  }

  const lockoutState = getLoginLockoutState(dependencies.storage, username);
  if (lockoutState.isLocked) {
    return {
      kind: 'locked',
      message: lockoutState.message ?? 'Login dikunci sementara. Coba lagi beberapa saat lagi.',
      clearChallenge: false,
    };
  }

  if (lockoutState.isChallengeRequired && isTurnstileConfigured && !turnstileToken) {
    const nextLockoutState = registerFailedLoginAttempt(dependencies.storage, username);
    if (nextLockoutState.isLocked) {
      return {
        kind: 'locked',
        message: nextLockoutState.message ?? 'Login dikunci sementara. Coba lagi beberapa saat lagi.',
        clearChallenge: true,
      };
    }

    return {
      kind: 'invalid',
      message:
        nextLockoutState.challengeMessage ??
        'Verifikasi keamanan wajib diselesaikan sebelum mencoba login lagi.',
      clearChallenge: true,
    };
  }

  const request = buildLoginWebhookRequest(username, password, { turnstileToken });
  const fetcher = dependencies.fetchImpl ?? globalThis.fetch.bind(globalThis);

  let response: Response;
  try {
    response = await fetcher(dependencies.config.n8n.loginWebhookUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Basic ${encodeBasicAuth(
          dependencies.config.n8n.loginBasicAuthUsername,
          dependencies.config.n8n.loginBasicAuthPassword,
        )}`,
      },
      body: JSON.stringify(request),
    });
  } catch {
    return {
      kind: 'error',
      message: 'Layanan login sedang bermasalah. Periksa koneksi lalu coba lagi.',
      clearChallenge: false,
    };
  }

  if (response.status === 400 || response.status === 401) {
    const errorBody = await readJsonResponse(response);
    const nextLockoutState = registerFailedLoginAttempt(dependencies.storage, username);
    if (nextLockoutState.isLocked) {
      return {
        kind: 'locked',
        message: nextLockoutState.message ?? 'Login dikunci sementara. Coba lagi beberapa saat lagi.',
        clearChallenge: true,
      };
    }

    return {
      kind: 'invalid',
      message: readErrorMessage(errorBody) ?? 'Username/password tidak valid.',
      clearChallenge: true,
    };
  }

  if (!response.ok) {
    const errorBody = await readJsonResponse(response);
    return {
      kind: 'error',
      message: readErrorMessage(errorBody) ?? 'Layanan login sedang bermasalah.',
      clearChallenge: false,
    };
  }

  let parsedResponse: ReturnType<typeof parseLoginWebhookResponse>;
  try {
    parsedResponse = parseLoginWebhookResponse(await response.json());
  } catch (error) {
    return {
      kind: 'error',
      message:
        error instanceof Error ? error.message : 'Respons login tidak valid dari server.',
      clearChallenge: false,
    };
  }

  let adminSessionToken: string | undefined;
  if (parsedResponse.user.role === 'admin') {
    try {
      adminSessionToken = await createAdminSessionToken(dependencies, username, password);
    } catch (error) {
      return {
        kind: 'error',
        message: error instanceof Error ? error.message : 'Sesi admin tidak dapat dibuat.',
        clearChallenge: false,
      };
    }
  }

  const session = createAuthSession(parsedResponse.user, password, {
    adminSessionToken,
  });
  clearLoginLockoutState(dependencies.storage, username);
  saveAuthSession(dependencies.storage, session);

  return {
    kind: 'success',
    session,
  };
}

export function logoutStoredSession(storage: StorageLike): void {
  clearAuthSession(storage);
}
