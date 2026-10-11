import { describe, expect, it, vi } from 'vitest';
import { loginWithWebhook, logoutStoredSession } from './loginClient';
import { loginChallengeThreshold, loginLockoutWindowMs, loginMaxFailedAttempts } from './securityControls';
import { authSessionStorageKey } from './session';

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
    get values() {
      return values;
    },
  };
}

const runtimeConfig = {
  n8n: {
    attendanceWebhookUrl: 'https://example.local/webhook/preskalv-attendance',
    attendanceBasicAuthUsername: 'preskal_app',
    attendanceBasicAuthPassword: 'SecurePreskal2026',
    loginWebhookUrl: 'https://example.local/webhook/auth-login',
    loginBasicAuthUsername: 'preskal-web',
    loginBasicAuthPassword: 'super-secret-password',
  },
  supabase: {
    url: 'https://project-ref.supabase.co',
    publishableKey: 'sb_publishable_example',
  },
  turnstileSiteKey: '1x00000000000000000000AA',
} as const;

describe('login client', () => {
  it('logs in with the typed webhook contract and persists the session', async () => {
    const storage = createMemoryStorage();
    const fetchImpl = vi.fn(async () =>
      new Response(
        JSON.stringify({
          success: true,
          user: {
            id: '1',
            username: '123',
            full_name: 'Admin User',
            role: 'pegawai',
            nik_nip: '123',
            is_active: true,
            work_lat: null,
            work_lng: null,
            work_radius_meters: 250,
            work_location: 'Embung A',
            jabatan: 'Operator',
            status_pegawai: 'ASN',
          },
        }),
        { status: 200 },
      ),
    );

    const result = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: '123', password: 'secret' },
    );

    expect(result.kind).toBe('success');
    expect(result.kind === 'success' ? result.session.session.role : null).toBe('user');
    expect(storage.getItem(authSessionStorageKey)).toContain('"role":"user"');
    expect(fetchImpl).toHaveBeenCalledWith(
      runtimeConfig.n8n.loginWebhookUrl,
      expect.objectContaining({
        method: 'POST',
      }),
    );
  });

  it('keeps login compatible with the legacy Android webhook payload', async () => {
    const storage = createMemoryStorage();
    const fetchImpl = vi.fn(async () =>
      new Response(
        JSON.stringify({
          success: true,
          user: {
            username: '123',
            full_name: 'Pegawai Lama',
            role: 'pegawai',
            nik_nip: '123',
            work_lat: null,
            work_lng: null,
            work_radius_meters: 250,
          },
        }),
        { status: 200 },
      ),
    );

    const result = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: '123', password: 'secret' },
    );

    expect(result.kind).toBe('success');
    expect(result.kind === 'success' ? result.session.session.username : null).toBe('123');
    expect(result.kind === 'success' ? result.session.profile.jabatan : null).toBe('');
    expect(storage.getItem(authSessionStorageKey)).toContain('"username":"123"');
  });

  it('keeps login working when the webhook returns a non-scalar legacy user id', async () => {
    const storage = createMemoryStorage();
    const fetchImpl = vi.fn(async () =>
      new Response(
        JSON.stringify({
          success: true,
          user: {
            id: { legacy: 'admin' },
            username: 'admin',
            full_name: 'Administrator',
            role: 'admin',
            nik_nip: 'admin',
            work_lat: null,
            work_lng: null,
            work_radius_meters: 250,
          },
        }),
        { status: 200 },
      ),
    );

    const adminRpcFetch = vi.fn<typeof fetch>().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          username: 'admin',
          admin_session_token: 'admin-session-token',
          expires_at: '2026-05-08T12:00:00.000Z',
        }),
        { status: 200 },
      ),
    );

    const mergedFetch = vi
      .fn<typeof fetch>()
      .mockImplementationOnce(fetchImpl as typeof fetch)
      .mockImplementationOnce(adminRpcFetch as typeof fetch);

    const result = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage,
        fetchImpl: mergedFetch as typeof fetch,
      },
      { username: 'admin', password: 'secret' },
    );

    expect(result.kind).toBe('success');
    expect(storage.getItem(authSessionStorageKey)).toContain('"adminSessionToken":"admin-session-token"');
    expect(storage.getItem(authSessionStorageKey)).toContain('"username":"admin"');
  });

  it('stores admin session tokens instead of raw admin passwords', async () => {
    const storage = createMemoryStorage();
    const fetchImpl = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            user: {
              id: '1',
              username: 'admin001',
              full_name: 'Admin User',
              role: 'admin',
              nik_nip: 'admin001',
              is_active: true,
              work_lat: null,
              work_lng: null,
              work_radius_meters: 250,
              work_location: 'Embung A',
              jabatan: 'Admin',
              status_pegawai: 'ASN',
            },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            username: 'admin001',
            admin_session_token: 'admin-session-token',
            expires_at: '2026-05-08T12:00:00.000Z',
          }),
          { status: 200 },
        ),
      );

    const result = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: 'admin001', password: 'secret' },
    );

    expect(result.kind).toBe('success');
    expect(result.kind === 'success' ? result.session.session.role : null).toBe('admin');
    expect(storage.getItem(authSessionStorageKey)).toContain('"adminSessionToken":"admin-session-token"');
    expect(storage.getItem(authSessionStorageKey)).not.toContain('"password":"secret"');
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      `${runtimeConfig.supabase.url}/rest/v1/rpc/app_create_admin_session`,
      expect.objectContaining({
        method: 'POST',
      }),
    );
  });

  it('rejects invalid login without persisting a session', async () => {
    const storage = createMemoryStorage();
    const fetchImpl = vi.fn(async () =>
      new Response(JSON.stringify({ message: 'Username/password tidak valid.' }), {
        status: 401,
      }),
    );

    const result = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: '123', password: 'wrong-password' },
    );

    expect(result).toEqual({
      kind: 'invalid',
      message: 'Username/password tidak valid.',
      clearChallenge: true,
    });
    expect(storage.getItem(authSessionStorageKey)).toBeNull();
  });

  it('requires a turnstile token after the progressive challenge threshold and still reaches lockout', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-05-08T08:30:00.000Z'));

    const storage = createMemoryStorage();
    const fetchImpl = vi.fn(async () =>
      new Response(JSON.stringify({ message: 'Username/password tidak valid.' }), {
        status: 401,
      }),
    );

    for (let attempt = 1; attempt <= loginChallengeThreshold; attempt += 1) {
      const result = await loginWithWebhook(
        {
          config: runtimeConfig,
          storage,
          fetchImpl: fetchImpl as typeof fetch,
        },
        { username: 'admin001', password: 'wrong-password' },
      );

      expect(result.kind).toBe('invalid');
    }

    const challengeMissingResult = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: 'admin001', password: 'wrong-password' },
    );

    expect(challengeMissingResult).toEqual({
      kind: 'invalid',
      message: 'Setelah 3 percobaan gagal, verifikasi keamanan wajib diselesaikan sebelum mencoba login lagi.',
      clearChallenge: true,
    });

    const lockedResult = await loginWithWebhook(
      {
        config: runtimeConfig,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: 'admin001', password: 'wrong-password' },
    );

    expect(lockedResult.kind).toBe('locked');
    expect(fetchImpl).toHaveBeenCalledTimes(loginChallengeThreshold);

    vi.useRealTimers();
  });

  it('keeps local login working when turnstile is not configured', async () => {
    const storage = createMemoryStorage();
    const fetchImpl = vi.fn(async () =>
      new Response(JSON.stringify({ message: 'Username/password tidak valid.' }), {
        status: 401,
      }),
    );

    const configWithoutTurnstile = {
      ...runtimeConfig,
      turnstileSiteKey: undefined,
    };

    for (let attempt = 1; attempt <= loginChallengeThreshold; attempt += 1) {
      const result = await loginWithWebhook(
        {
          config: configWithoutTurnstile,
          storage,
          fetchImpl: fetchImpl as typeof fetch,
        },
        { username: 'user001', password: 'wrong-password' },
      );

      expect(result.kind).toBe('invalid');
    }

    expect(fetchImpl).toHaveBeenCalledTimes(loginChallengeThreshold);
  });

  it('locks repeated invalid logins and recovers after the cooldown window', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-05-08T08:00:00.000Z'));

    const storage = createMemoryStorage();
    const fetchImpl = vi.fn(async () =>
      new Response(JSON.stringify({ message: 'Username/password tidak valid.' }), {
        status: 401,
      }),
    );
    const configWithoutTurnstile = {
      ...runtimeConfig,
      turnstileSiteKey: undefined,
    };

    for (let attempt = 1; attempt < loginMaxFailedAttempts; attempt += 1) {
      const result = await loginWithWebhook(
        {
          config: configWithoutTurnstile,
          storage,
          fetchImpl: fetchImpl as typeof fetch,
        },
        { username: 'admin001', password: 'wrong-password' },
      );

      expect(result).toEqual({
        kind: 'invalid',
        message: 'Username/password tidak valid.',
        clearChallenge: true,
      });
    }

    const lockedResult = await loginWithWebhook(
      {
        config: configWithoutTurnstile,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: 'admin001', password: 'wrong-password' },
    );

    expect(lockedResult.kind).toBe('locked');
    expect(lockedResult.kind === 'locked' ? lockedResult.message : '').toContain('Login dikunci sementara');

    const blockedWhileLocked = await loginWithWebhook(
      {
        config: configWithoutTurnstile,
        storage,
        fetchImpl: fetchImpl as typeof fetch,
      },
      { username: 'admin001', password: 'wrong-password' },
    );

    expect(blockedWhileLocked.kind).toBe('locked');
    expect(fetchImpl).toHaveBeenCalledTimes(loginMaxFailedAttempts);

    vi.setSystemTime(new Date('2026-05-08T08:00:00.000Z').getTime() + loginLockoutWindowMs + 1000);

    const successFetch = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            success: true,
            user: {
              id: '1',
              username: 'admin001',
              full_name: 'Admin User',
              role: 'admin',
              nik_nip: 'admin001',
              is_active: true,
              work_lat: null,
              work_lng: null,
              work_radius_meters: 250,
              work_location: 'Embung A',
              jabatan: 'Admin',
              status_pegawai: 'ASN',
            },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            username: 'admin001',
            admin_session_token: 'admin-session-token',
            expires_at: '2026-05-08T12:00:00.000Z',
          }),
          { status: 200 },
        ),
      );

    const recoveredResult = await loginWithWebhook(
      {
        config: configWithoutTurnstile,
        storage,
        fetchImpl: successFetch as typeof fetch,
      },
      { username: 'admin001', password: 'secret' },
    );

    expect(recoveredResult.kind).toBe('success');
    expect(storage.getItem(authSessionStorageKey)).toContain('"adminSessionToken":"admin-session-token"');

    vi.useRealTimers();
  });

  it('clears any stored session on logout', () => {
    const storage = createMemoryStorage();
    storage.setItem(authSessionStorageKey, 'persisted');

    logoutStoredSession(storage);

    expect(storage.getItem(authSessionStorageKey)).toBeNull();
  });
});
