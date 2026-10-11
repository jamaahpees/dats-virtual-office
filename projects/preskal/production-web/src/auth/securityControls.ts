import type { StorageLike } from './session';

export const loginSecurityStorageKey = 'preskal-web-login-security';
export const loginSecurityStorageVersion = 1 as const;
export const loginChallengeThreshold = 3 as const;
export const loginMaxFailedAttempts = 5 as const;
export const loginLockoutWindowMs = 10 * 60 * 1000;

export const adminSecurityStorageKey = 'preskal-web-admin-security';
export const adminSecurityStorageVersion = 1 as const;

interface LoginSecurityEntry {
  failedAttempts: number;
  lastFailedAt: number | null;
  lockoutUntil: number | null;
}

interface LoginSecurityState {
  version: typeof loginSecurityStorageVersion;
  entries: Record<string, LoginSecurityEntry>;
}

interface AdminSecurityState {
  version: typeof adminSecurityStorageVersion;
  blockedAttemptCount: number;
  lastBlockedAttemptAt: number | null;
  lastAdminAccessAt: number | null;
}

export interface LoginLockoutState {
  isLocked: boolean;
  failedAttempts: number;
  remainingAttemptsUntilLockout: number;
  isChallengeRequired: boolean;
  challengeMessage: string | null;
  remainingMs: number;
  remainingLabel: string | null;
  message: string | null;
}

export interface AdminSecuritySummary {
  blockedAttemptCount: number;
  lastBlockedAttemptAt: number | null;
  lastAdminAccessAt: number | null;
}

function normalizeUsername(value: string): string {
  return value.trim().toLowerCase();
}

function createLoginSecurityEntry(): LoginSecurityEntry {
  return {
    failedAttempts: 0,
    lastFailedAt: null,
    lockoutUntil: null,
  };
}

function createLoginSecurityState(): LoginSecurityState {
  return {
    version: loginSecurityStorageVersion,
    entries: {},
  };
}

function createAdminSecurityState(): AdminSecurityState {
  return {
    version: adminSecurityStorageVersion,
    blockedAttemptCount: 0,
    lastBlockedAttemptAt: null,
    lastAdminAccessAt: null,
  };
}

function writeLoginSecurityState(storage: StorageLike, state: LoginSecurityState): void {
  storage.setItem(loginSecurityStorageKey, JSON.stringify(state));
}

function readLoginSecurityState(storage: StorageLike): LoginSecurityState {
  const raw = storage.getItem(loginSecurityStorageKey);
  if (!raw) {
    return createLoginSecurityState();
  }

  try {
    const parsed = JSON.parse(raw) as Partial<LoginSecurityState>;
    if (parsed.version !== loginSecurityStorageVersion || typeof parsed.entries !== 'object' || !parsed.entries) {
      return createLoginSecurityState();
    }

    const entries = Object.fromEntries(
      Object.entries(parsed.entries).map(([username, entry]) => {
        const safeEntry = entry as Partial<LoginSecurityEntry> | null;
        return [
          username,
          {
            failedAttempts:
              typeof safeEntry?.failedAttempts === 'number' && Number.isFinite(safeEntry.failedAttempts)
                ? Math.max(0, safeEntry.failedAttempts)
                : 0,
            lastFailedAt:
              typeof safeEntry?.lastFailedAt === 'number' && Number.isFinite(safeEntry.lastFailedAt)
                ? safeEntry.lastFailedAt
                : null,
            lockoutUntil:
              typeof safeEntry?.lockoutUntil === 'number' && Number.isFinite(safeEntry.lockoutUntil)
                ? safeEntry.lockoutUntil
                : null,
          } satisfies LoginSecurityEntry,
        ];
      }),
    );

    return {
      version: loginSecurityStorageVersion,
      entries,
    };
  } catch {
    return createLoginSecurityState();
  }
}

function writeAdminSecurityState(storage: StorageLike, state: AdminSecurityState): void {
  storage.setItem(adminSecurityStorageKey, JSON.stringify(state));
}

function readAdminSecurityState(storage: StorageLike): AdminSecurityState {
  const raw = storage.getItem(adminSecurityStorageKey);
  if (!raw) {
    return createAdminSecurityState();
  }

  try {
    const parsed = JSON.parse(raw) as Partial<AdminSecurityState>;
    if (parsed.version !== adminSecurityStorageVersion) {
      return createAdminSecurityState();
    }

    return {
      version: adminSecurityStorageVersion,
      blockedAttemptCount:
        typeof parsed.blockedAttemptCount === 'number' && Number.isFinite(parsed.blockedAttemptCount)
          ? Math.max(0, parsed.blockedAttemptCount)
          : 0,
      lastBlockedAttemptAt:
        typeof parsed.lastBlockedAttemptAt === 'number' && Number.isFinite(parsed.lastBlockedAttemptAt)
          ? parsed.lastBlockedAttemptAt
          : null,
      lastAdminAccessAt:
        typeof parsed.lastAdminAccessAt === 'number' && Number.isFinite(parsed.lastAdminAccessAt)
          ? parsed.lastAdminAccessAt
          : null,
    };
  } catch {
    return createAdminSecurityState();
  }
}

function formatRemainingLabel(remainingMs: number): string {
  const totalSeconds = Math.max(1, Math.ceil(remainingMs / 1000));
  if (totalSeconds >= 60) {
    const minutes = Math.ceil(totalSeconds / 60);
    return `${minutes} menit`;
  }

  return `${totalSeconds} detik`;
}

function buildLockoutState(entry: LoginSecurityEntry, now: number): LoginLockoutState {
  const remainingMs = entry.lockoutUntil ? Math.max(0, entry.lockoutUntil - now) : 0;
  if (remainingMs <= 0) {
    const isChallengeRequired =
      entry.failedAttempts >= loginChallengeThreshold && entry.failedAttempts < loginMaxFailedAttempts;

    return {
      isLocked: false,
      failedAttempts: entry.failedAttempts,
      remainingAttemptsUntilLockout: Math.max(0, loginMaxFailedAttempts - entry.failedAttempts),
      isChallengeRequired,
      challengeMessage: isChallengeRequired
        ? `Setelah ${loginChallengeThreshold} percobaan gagal, verifikasi keamanan wajib diselesaikan sebelum mencoba login lagi.`
        : null,
      remainingMs: 0,
      remainingLabel: null,
      message: null,
    };
  }

  const remainingLabel = formatRemainingLabel(remainingMs);
  return {
    isLocked: true,
    failedAttempts: entry.failedAttempts,
    remainingAttemptsUntilLockout: 0,
    isChallengeRequired: false,
    challengeMessage: null,
    remainingMs,
    remainingLabel,
    message: `Terlalu banyak percobaan login gagal di browser ini. Login dikunci sementara. Coba lagi dalam ${remainingLabel}.`,
  };
}

function normalizeLoginEntry(entry: LoginSecurityEntry, now: number): LoginSecurityEntry {
  if (entry.lockoutUntil && entry.lockoutUntil <= now) {
    return createLoginSecurityEntry();
  }

  if (entry.lastFailedAt && now - entry.lastFailedAt >= loginLockoutWindowMs) {
    return createLoginSecurityEntry();
  }

  return entry;
}

export function getLoginLockoutState(
  storage: StorageLike,
  username: string,
  now: number = Date.now(),
): LoginLockoutState {
  const normalizedUsername = normalizeUsername(username);
  if (!normalizedUsername) {
    return {
      isLocked: false,
      failedAttempts: 0,
      remainingAttemptsUntilLockout: loginMaxFailedAttempts,
      isChallengeRequired: false,
      challengeMessage: null,
      remainingMs: 0,
      remainingLabel: null,
      message: null,
    };
  }

  const state = readLoginSecurityState(storage);
  const storedEntry = state.entries[normalizedUsername];
  if (!storedEntry) {
    return {
      isLocked: false,
      failedAttempts: 0,
      remainingAttemptsUntilLockout: loginMaxFailedAttempts,
      isChallengeRequired: false,
      challengeMessage: null,
      remainingMs: 0,
      remainingLabel: null,
      message: null,
    };
  }

  const normalizedEntry = normalizeLoginEntry(storedEntry, now);
  if (
    normalizedEntry.failedAttempts !== storedEntry.failedAttempts ||
    normalizedEntry.lastFailedAt !== storedEntry.lastFailedAt ||
    normalizedEntry.lockoutUntil !== storedEntry.lockoutUntil
  ) {
    if (
      normalizedEntry.failedAttempts === 0 &&
      normalizedEntry.lastFailedAt === null &&
      normalizedEntry.lockoutUntil === null
    ) {
      delete state.entries[normalizedUsername];
    } else {
      state.entries[normalizedUsername] = normalizedEntry;
    }
    writeLoginSecurityState(storage, state);
  }

  return buildLockoutState(normalizedEntry, now);
}

export function registerFailedLoginAttempt(
  storage: StorageLike,
  username: string,
  now: number = Date.now(),
): LoginLockoutState {
  const normalizedUsername = normalizeUsername(username);
  if (!normalizedUsername) {
    return {
      isLocked: false,
      failedAttempts: 0,
      remainingAttemptsUntilLockout: loginMaxFailedAttempts,
      isChallengeRequired: false,
      challengeMessage: null,
      remainingMs: 0,
      remainingLabel: null,
      message: null,
    };
  }

  const state = readLoginSecurityState(storage);
  const currentEntry = normalizeLoginEntry(state.entries[normalizedUsername] ?? createLoginSecurityEntry(), now);
  const nextEntry: LoginSecurityEntry = {
    failedAttempts: currentEntry.failedAttempts + 1,
    lastFailedAt: now,
    lockoutUntil: currentEntry.lockoutUntil,
  };

  if (nextEntry.failedAttempts >= loginMaxFailedAttempts) {
    nextEntry.lockoutUntil = now + loginLockoutWindowMs;
  }

  state.entries[normalizedUsername] = nextEntry;
  writeLoginSecurityState(storage, state);

  return buildLockoutState(nextEntry, now);
}

export function clearLoginLockoutState(storage: StorageLike, username: string): void {
  const normalizedUsername = normalizeUsername(username);
  if (!normalizedUsername) {
    return;
  }

  const state = readLoginSecurityState(storage);
  delete state.entries[normalizedUsername];
  writeLoginSecurityState(storage, state);
}

export function loadAdminSecuritySummary(storage: StorageLike): AdminSecuritySummary {
  const state = readAdminSecurityState(storage);
  return {
    blockedAttemptCount: state.blockedAttemptCount,
    lastBlockedAttemptAt: state.lastBlockedAttemptAt,
    lastAdminAccessAt: state.lastAdminAccessAt,
  };
}

export function recordBlockedAdminAttempt(storage: StorageLike, now: number = Date.now()): AdminSecuritySummary {
  const state = readAdminSecurityState(storage);
  state.blockedAttemptCount += 1;
  state.lastBlockedAttemptAt = now;
  writeAdminSecurityState(storage, state);
  return loadAdminSecuritySummary(storage);
}

export function recordAdminAccess(storage: StorageLike, now: number = Date.now()): AdminSecuritySummary {
  const state = readAdminSecurityState(storage);
  state.lastAdminAccessAt = now;
  writeAdminSecurityState(storage, state);
  return loadAdminSecuritySummary(storage);
}
