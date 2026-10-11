import { normalizeUserRole, type LoginWebhookUser, type UserRole } from '../contracts/auth';
import {
  contractError,
  isRecord,
  readNumber,
  readOptionalNumber,
  readRecord,
  readString,
  type UnknownRecord,
} from '../contracts/common';

export const authSessionStorageKey = 'preskal-web-auth-session';
export const authSessionStorageVersion = 2 as const;

export type StoredAuthSessionState =
  | {
      username: string;
      role: 'admin';
      adminSessionToken: string;
    }
  | {
      username: string;
      role: 'user';
      password: string;
    };

export interface AuthSessionSnapshot {
  version: typeof authSessionStorageVersion;
  session: StoredAuthSessionState;
  profile: {
    fullName: string;
    nikNip: string;
    workLat: number | null;
    workLng: number | null;
    workRadiusMeters: number;
    workLocation: string;
    jabatan: string;
    statusPegawai: string;
  };
}

export type StorageLike = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

export const testerBypassAdminSessionToken = 'tester-bypass-admin-session-token';

export function createAuthSession(
  user: LoginWebhookUser,
  password: string,
  options: {
    adminSessionToken?: string | null;
  } = {},
): AuthSessionSnapshot {
  const role = normalizeUserRole(user.role);
  const trimmedAdminSessionToken = options.adminSessionToken?.trim();

  return {
    version: authSessionStorageVersion,
    session:
      role === 'admin'
        ? {
            username: user.username.trim(),
            role,
            adminSessionToken: (() => {
              if (!trimmedAdminSessionToken) {
                throw new Error('Admin session token is required for admin sessions.');
              }

              return trimmedAdminSessionToken;
            })(),
          }
        : {
            username: user.username.trim(),
            role,
            password: password.trim(),
          },
    profile: {
      fullName: user.full_name.trim(),
      nikNip: user.nik_nip.trim(),
      workLat: user.work_lat,
      workLng: user.work_lng,
      workRadiusMeters: user.work_radius_meters,
      workLocation: user.work_location.trim(),
      jabatan: user.jabatan.trim(),
      statusPegawai: user.status_pegawai.trim(),
    },
  };
}

export function buildAdminSessionRpcParams(session: AuthSessionSnapshot): {
  p_admin_session_token: string;
} {
  const username = session.session.username.trim();
  const adminSessionToken =
    session.session.role === 'admin' ? session.session.adminSessionToken.trim() : '';

  if (session.session.role !== 'admin' || !username || !adminSessionToken) {
    throw new Error('Sesi admin tidak valid. Silakan login ulang sebagai admin.');
  }

  if (adminSessionToken === testerBypassAdminSessionToken) {
    throw new Error(
      'Mode tester bypass tidak menyediakan sesi admin server. Gunakan login admin biasa untuk RPC admin.',
    );
  }

  return {
    p_admin_session_token: adminSessionToken,
  };
}

function parseStoredAuthSession(value: unknown): AuthSessionSnapshot {
  const record = readRecord(value, 'Stored auth session');

  if (!isRecord(record.session)) {
    contractError('Stored auth session session must be an object', ['session']);
  }

  if (!isRecord(record.profile)) {
    contractError('Stored auth session profile must be an object', ['profile']);
  }

  const version = readNumber(record.version, 'version', ['version']);
  if (version !== authSessionStorageVersion) {
    contractError('Stored auth session version must be 2', ['version']);
  }

  const sessionRecord = record.session as UnknownRecord;
  const profileRecord = record.profile as UnknownRecord;
  const role = normalizeUserRole(sessionRecord.role);

  return {
    version: authSessionStorageVersion,
    session:
      role === 'admin'
        ? {
            username: readString(sessionRecord.username, 'username', ['session', 'username']).trim(),
            role,
            adminSessionToken: readString(
              sessionRecord.adminSessionToken,
              'adminSessionToken',
              ['session', 'adminSessionToken'],
            ).trim(),
          }
        : {
            username: readString(sessionRecord.username, 'username', ['session', 'username']).trim(),
            role,
            password: readString(sessionRecord.password, 'password', ['session', 'password']).trim(),
          },
    profile: {
      fullName: readString(profileRecord.fullName, 'fullName', ['profile', 'fullName']).trim(),
      nikNip: readString(profileRecord.nikNip, 'nikNip', ['profile', 'nikNip']).trim(),
      workLat: readOptionalNumber(profileRecord.workLat, 'workLat', ['profile', 'workLat']),
      workLng: readOptionalNumber(profileRecord.workLng, 'workLng', ['profile', 'workLng']),
      workRadiusMeters: readNumber(
        profileRecord.workRadiusMeters,
        'workRadiusMeters',
        ['profile', 'workRadiusMeters'],
      ),
      workLocation: readString(
        profileRecord.workLocation,
        'workLocation',
        ['profile', 'workLocation'],
      ).trim(),
      jabatan: readString(profileRecord.jabatan, 'jabatan', ['profile', 'jabatan']).trim(),
      statusPegawai: readString(
        profileRecord.statusPegawai,
        'statusPegawai',
        ['profile', 'statusPegawai'],
      ).trim(),
    },
  };
}

export function loadAuthSession(storage: StorageLike): AuthSessionSnapshot | null {
  const rawSession = storage.getItem(authSessionStorageKey);
  if (!rawSession) {
    return null;
  }

  try {
    return parseStoredAuthSession(JSON.parse(rawSession));
  } catch {
    return null;
  }
}

export function saveAuthSession(storage: StorageLike, session: AuthSessionSnapshot): void {
  storage.setItem(authSessionStorageKey, JSON.stringify(session));
  // juga set key untuk admin-tools.html compatibility
  try {
    if (session.session.role === 'admin') {
      storage.setItem('psk_tok', session.session.adminSessionToken);
      storage.setItem('psk_user', session.session.username);
    }
  } catch { /* noop */ }
}

export function clearAuthSession(storage: StorageLike): void {
  storage.removeItem(authSessionStorageKey);
  try {
    storage.removeItem('psk_tok');
    storage.removeItem('psk_user');
  } catch { /* noop */ }
}

export function getRoleHomeRoute(role: UserRole): '/admin' | '/user' {
  return role === 'admin' ? '/admin' : '/user';
}
