import {
  contractError,
  readBoolean,
  readNumber,
  readOptionalNumber,
  readOptionalString,
  readRecord,
  readString,
  type UnknownRecord,
} from './common';

export const userRoleValues = ['admin', 'user'] as const;
export type UserRole = (typeof userRoleValues)[number];

export const loginWebhookPaths = {
  username: 'username',
  password: 'password',
  challenge_provider: 'challenge_provider',
  turnstile_token: 'turnstile_token',
} as const;

export type LoginChallengeProvider = 'turnstile';

export interface LoginWebhookRequest {
  username: string;
  password: string;
  challenge_provider?: LoginChallengeProvider;
  turnstile_token?: string;
}

export interface RecoveryCodeIssueRequest {
  username: string;
}

export interface RecoveryCodeIssueResponse {
  success: true;
  recovery_request_id: string;
  expires_in_seconds: number;
  destination_hint?: string;
  message?: string;
}

export interface RecoveryCodeVerifyRequest {
  username: string;
  recovery_request_id: string;
  recovery_code: string;
}

export interface RecoveryCodeVerifyResponse {
  success: true;
  recovery_request_id: string;
  verified: true;
  message?: string;
}

export interface LoginWebhookUser {
  id: string;
  username: string;
  full_name: string;
  role: UserRole;
  nik_nip: string;
  is_active: boolean;
  work_lat: number | null;
  work_lng: number | null;
  work_radius_meters: number;
  work_location: string;
  jabatan: string;
  status_pegawai: string;
}

export interface AppUserRecord {
  id: string;
  username: string;
  full_name: string;
  role: UserRole;
  nik_nip: string;
  is_active: boolean;
  work_lat: number | null;
  work_lng: number | null;
  work_radius_meters: number;
  work_location: string;
  jabatan: string;
  status_pegawai: string;
  employee_type: string;
  identity_type: string;
  snvt: string;
}

export interface LoginWebhookResponse {
  success: true;
  user: LoginWebhookUser;
  message?: string;
}

export interface AdminSessionCreateRpcRequest {
  p_username: string;
  p_password: string;
}

export interface AdminSessionCreateRpcResponse {
  username: string;
  admin_session_token: string;
  expires_at: string;
}

export interface AppUserSessionSnapshot {
  username: string;
  role: UserRole;
  password: string;
  full_name: string;
  nik_nip: string;
  work_lat: number | null;
  work_lng: number | null;
  work_radius_meters: number;
  work_location: string;
  jabatan: string;
  status_pegawai: string;
}

export function normalizeUserRole(value: unknown): UserRole {
  if (typeof value !== 'string') {
    contractError('role must be a string');
  }

  const normalized = value.trim().toLowerCase();
  switch (normalized) {
    case 'admin':
      return 'admin';
    case 'user':
    case 'pegawai':
      return 'user';
    default:
      contractError('role must be admin, user, or pegawai');
  }
}

export function parseLoginWebhookRequest(
  value: unknown,
): LoginWebhookRequest {
  const record = readRecord(value, 'Login webhook request');
  const challengeProvider = readOptionalString(
    record.challenge_provider,
    'challenge_provider',
    ['challenge_provider'],
  )?.trim();
  const turnstileToken = readOptionalString(
    record.turnstile_token,
    'turnstile_token',
    ['turnstile_token'],
  )?.trim();

  if (challengeProvider && challengeProvider !== 'turnstile') {
    contractError('challenge_provider must be turnstile when provided', ['challenge_provider']);
  }

  const normalizedChallengeProvider: LoginChallengeProvider | undefined = challengeProvider
    ? 'turnstile'
    : undefined;

  return {
    username: readString(record.username, 'username', ['username']).trim(),
    password: readString(record.password, 'password', ['password']).trim(),
    challenge_provider: normalizedChallengeProvider,
    turnstile_token: turnstileToken && turnstileToken.length > 0 ? turnstileToken : undefined,
  };
}

export function buildLoginWebhookRequest(
  username: string,
  password: string,
  options: {
    turnstileToken?: string | null;
  } = {},
): LoginWebhookRequest {
  const trimmedTurnstileToken = options.turnstileToken?.trim();

  return parseLoginWebhookRequest({
    username,
    password,
    challenge_provider: trimmedTurnstileToken ? 'turnstile' : undefined,
    turnstile_token: trimmedTurnstileToken,
  });
}

export function parseRecoveryCodeIssueRequest(value: unknown): RecoveryCodeIssueRequest {
  const record = readRecord(value, 'Recovery code issue request');

  return {
    username: readString(record.username, 'username', ['username']).trim(),
  };
}

export function buildRecoveryCodeIssueRequest(username: string): RecoveryCodeIssueRequest {
  return parseRecoveryCodeIssueRequest({ username });
}

export function parseRecoveryCodeIssueResponse(value: unknown): RecoveryCodeIssueResponse {
  const record = readRecord(value, 'Recovery code issue response');
  if (record.success !== true) {
    contractError('Recovery code issue response must set success to true');
  }

  const expiresInSeconds = readNumber(
    record.expires_in_seconds,
    'expires_in_seconds',
    ['expires_in_seconds'],
  );

  if (!Number.isFinite(expiresInSeconds) || expiresInSeconds <= 0) {
    contractError('expires_in_seconds must be a positive number', ['expires_in_seconds']);
  }

  const destinationHint = readOptionalString(
    record.destination_hint,
    'destination_hint',
    ['destination_hint'],
  )?.trim();

  return {
    success: true,
    recovery_request_id: readString(
      record.recovery_request_id,
      'recovery_request_id',
      ['recovery_request_id'],
    ).trim(),
    expires_in_seconds: expiresInSeconds,
    destination_hint: destinationHint && destinationHint.length > 0 ? destinationHint : undefined,
    message: readOptionalString(record.message, 'message', ['message'])?.trim() || undefined,
  };
}

export function parseRecoveryCodeVerifyRequest(value: unknown): RecoveryCodeVerifyRequest {
  const record = readRecord(value, 'Recovery code verify request');

  return {
    username: readString(record.username, 'username', ['username']).trim(),
    recovery_request_id: readString(
      record.recovery_request_id,
      'recovery_request_id',
      ['recovery_request_id'],
    ).trim(),
    recovery_code: readString(record.recovery_code, 'recovery_code', ['recovery_code']).trim(),
  };
}

export function buildRecoveryCodeVerifyRequest(
  username: string,
  recoveryRequestId: string,
  recoveryCode: string,
): RecoveryCodeVerifyRequest {
  return parseRecoveryCodeVerifyRequest({
    username,
    recovery_request_id: recoveryRequestId,
    recovery_code: recoveryCode,
  });
}

export function parseRecoveryCodeVerifyResponse(value: unknown): RecoveryCodeVerifyResponse {
  const record = readRecord(value, 'Recovery code verify response');
  if (record.success !== true) {
    contractError('Recovery code verify response must set success to true');
  }

  if (record.verified !== true) {
    contractError('Recovery code verify response must set verified to true', ['verified']);
  }

  return {
    success: true,
    recovery_request_id: readString(
      record.recovery_request_id,
      'recovery_request_id',
      ['recovery_request_id'],
    ).trim(),
    verified: true,
    message: readOptionalString(record.message, 'message', ['message'])?.trim() || undefined,
  };
}

function readLegacyLoginUserId(value: unknown, username: string): string {
  if (value === undefined || value === null || value === '') {
    return username;
  }

  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return readString(value, 'id', ['user', 'id']).trim();
  }

  return username;
}

function parseLoginWebhookUser(value: UnknownRecord): LoginWebhookUser {
  const username = readString(value.username, 'username', ['user', 'username']).trim();
  const fallbackWorkLocation = readOptionalString(
    value.workLocation,
    'workLocation',
    ['user', 'workLocation'],
  )?.trim();

  return {
    id: readLegacyLoginUserId(value.id, username),
    username,
    full_name: readString(value.full_name, 'full_name', ['user', 'full_name']).trim(),
    role: normalizeUserRole(value.role),
    nik_nip: readString(value.nik_nip, 'nik_nip', ['user', 'nik_nip']).trim(),
    is_active:
      value.is_active === undefined || value.is_active === null
        ? false
        : readBoolean(value.is_active, 'is_active', ['user', 'is_active']),
    work_lat: readOptionalNumber(value.work_lat, 'work_lat', ['user', 'work_lat']),
    work_lng: readOptionalNumber(value.work_lng, 'work_lng', ['user', 'work_lng']),
    work_radius_meters:
      readOptionalNumber(value.work_radius_meters, 'work_radius_meters', ['user', 'work_radius_meters']) ??
      100,
    work_location:
      readOptionalString(value.work_location, 'work_location', ['user', 'work_location'])?.trim() ??
      fallbackWorkLocation ??
      '',
    jabatan: readOptionalString(value.jabatan, 'jabatan', ['user', 'jabatan'])?.trim() ?? '',
    status_pegawai:
      readOptionalString(value.status_pegawai, 'status_pegawai', ['user', 'status_pegawai'])?.trim() ?? '',
  };
}

export function parseLoginWebhookResponse(
  value: unknown,
): LoginWebhookResponse {
  const record = readRecord(value, 'Login webhook response');
  const success = record.success;
  if (success !== true) {
    contractError('Login webhook response must set success to true');
  }

  return {
    success: true,
    user: parseLoginWebhookUser(
      readRecord(record.user, 'user', ['user']),
    ),
    message:
      readOptionalString(record.message, 'message', ['message']) ?? undefined,
  };
}

export function buildAdminSessionCreateRpcRequest(
  username: string,
  password: string,
): AdminSessionCreateRpcRequest {
  return {
    p_username: username.trim(),
    p_password: password.trim(),
  };
}

export function parseAdminSessionCreateRpcResponse(
  value: unknown,
): AdminSessionCreateRpcResponse {
  const record = readRecord(value, 'Admin session create response');

  return {
    username: readString(record.username, 'username', ['username']).trim(),
    admin_session_token: readString(
      record.admin_session_token,
      'admin_session_token',
      ['admin_session_token'],
    ).trim(),
    expires_at: readString(record.expires_at, 'expires_at', ['expires_at']).trim(),
  };
}

export function parseAppUserRecord(value: unknown): AppUserRecord {
  const record = readRecord(value, 'App user record');
  const username = readString(record.username, 'username', ['username']).trim();
  const employeeType = readOptionalString(record.employee_type, 'employee_type', ['employee_type'])?.trim() ?? '';
  const jabatan = readOptionalString(record.jabatan, 'jabatan', ['jabatan'])?.trim() ?? employeeType;

  return {
    id: readOptionalString(record.id, 'id', ['id'])?.trim() ?? username,
    username,
    full_name: readString(record.full_name, 'full_name', ['full_name']).trim(),
    role: normalizeUserRole(record.role),
    nik_nip: readString(record.nik_nip, 'nik_nip', ['nik_nip']).trim(),
    is_active: readBoolean(record.is_active, 'is_active', ['is_active']),
    work_lat: readOptionalNumber(record.work_lat, 'work_lat', ['work_lat']),
    work_lng: readOptionalNumber(record.work_lng, 'work_lng', ['work_lng']),
    work_radius_meters: readNumber(record.work_radius_meters, 'work_radius_meters', ['work_radius_meters']),
    work_location: readString(record.work_location, 'work_location', ['work_location']).trim(),
    jabatan,
    status_pegawai: readOptionalString(record.status_pegawai, 'status_pegawai', ['status_pegawai'])?.trim() ?? '',
    employee_type: employeeType || jabatan,
    identity_type: readOptionalString(record.identity_type, 'identity_type', ['identity_type'])?.trim() ?? '',
    snvt: readOptionalString(record.snvt, 'snvt', ['snvt'])?.trim() ?? '',
  };
}
