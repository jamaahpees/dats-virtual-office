import { describe, expect, it } from 'vitest';
import {
  clearLoginLockoutState,
  getLoginLockoutState,
  loginChallengeThreshold,
  loadAdminSecuritySummary,
  loginLockoutWindowMs,
  loginMaxFailedAttempts,
  recordAdminAccess,
  recordBlockedAdminAttempt,
  registerFailedLoginAttempt,
} from './securityControls';

function createMemoryStorage() {
  const values = new Map<string, string>();

  return {
    getItem(key: string) {
      return values.get(key) ?? null;
    },
    setItem(key: string, value: string) {
      values.set(key, value);
    },
    removeItem(key: string) {
      values.delete(key);
    },
  };
}

describe('security controls', () => {
  it('locks login after repeated failures and clears automatically after cooldown', () => {
    const storage = createMemoryStorage();
    const now = new Date('2026-05-08T08:00:00.000Z').getTime();

    for (let attempt = 1; attempt < loginMaxFailedAttempts; attempt += 1) {
      const state = registerFailedLoginAttempt(storage, 'admin001', now + attempt * 1000);
      expect(state.isLocked).toBe(false);
      expect(state.failedAttempts).toBe(attempt);
      expect(state.isChallengeRequired).toBe(attempt >= loginChallengeThreshold);
    }

    const lockedState = registerFailedLoginAttempt(
      storage,
      'admin001',
      now + loginMaxFailedAttempts * 1000,
    );
    expect(lockedState.isLocked).toBe(true);
    expect(lockedState.message).toContain('Terlalu banyak percobaan login gagal');

    const cooldownState = getLoginLockoutState(
      storage,
      'admin001',
      now + loginLockoutWindowMs + loginMaxFailedAttempts * 1000 + 2000,
    );
    expect(cooldownState.isLocked).toBe(false);
    expect(cooldownState.failedAttempts).toBe(0);
    expect(cooldownState.isChallengeRequired).toBe(false);
  });

  it('requires a progressive challenge after the configured threshold before lockout', () => {
    const storage = createMemoryStorage();
    const now = new Date('2026-05-08T08:10:00.000Z').getTime();

    for (let attempt = 1; attempt <= loginChallengeThreshold; attempt += 1) {
      registerFailedLoginAttempt(storage, 'user001', now + attempt * 1000);
    }

    const state = getLoginLockoutState(storage, 'user001', now + (loginChallengeThreshold + 1) * 1000);

    expect(state.isLocked).toBe(false);
    expect(state.isChallengeRequired).toBe(true);
    expect(state.challengeMessage).toContain('verifikasi keamanan wajib diselesaikan');
    expect(state.remainingAttemptsUntilLockout).toBe(loginMaxFailedAttempts - loginChallengeThreshold);
  });

  it('clears the stored login lockout entry explicitly', () => {
    const storage = createMemoryStorage();
    registerFailedLoginAttempt(storage, 'admin001', Date.now());

    clearLoginLockoutState(storage, 'admin001');

    expect(getLoginLockoutState(storage, 'admin001')).toMatchObject({
      isLocked: false,
      failedAttempts: 0,
    });
  });

  it('records blocked admin attempts and last admin access as local audit markers', () => {
    const storage = createMemoryStorage();
    const blockedAt = new Date('2026-05-08T09:00:00.000Z').getTime();
    const accessedAt = new Date('2026-05-08T09:05:00.000Z').getTime();

    recordBlockedAdminAttempt(storage, blockedAt);
    recordBlockedAdminAttempt(storage, blockedAt + 1000);
    recordAdminAccess(storage, accessedAt);

    expect(loadAdminSecuritySummary(storage)).toEqual({
      blockedAttemptCount: 2,
      lastBlockedAttemptAt: blockedAt + 1000,
      lastAdminAccessAt: accessedAt,
    });
  });
});
